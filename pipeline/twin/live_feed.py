#!/usr/bin/env python3
"""live_feed.py — the Singapore twin's live-feed daemon (lane L1). One long-running process, one thread per source,
writing CONTRACT §3.9 files under data/twin/live/ atomically (tmp + rename) plus live/status.json.

Sources and cadences (docs/twin/SOURCES_TWIN.md §3 — read it before changing anything here):
  taxis      60 s   data.gov.sg v1 taxi-availability (keyless, Singapore Open Data Licence v1.0)
  cameras    60 s   data.gov.sg v1 traffic-images (8 cameras; JPEG URLs are shown by the page, never mirrored here)
  flights    10 s   adsb.fi open data v3 (1 req/s limit → 10× headroom; personal, non-commercial);
                    fallback adsb.lol v2 at most once per 200 s while adsb.fi fails (500 req/day/IP, ODbL)
  weather   300 s   NEA v2 rainfall · wind-speed · wind-direction · air-temperature · relative-humidity, 2 s apart
                    (anonymous budget 6 calls / 10 s per IP)
  forecast2h 1800 s NEA v1 2-hour forecast (v2 answered 429 on every try on 2026-12-23)
  psi       3600 s  NEA v2 psi + twenty-four-hr-forecast, 2 s apart
  lta       120 s   LTA DataMall TrafficIncidents + TrainServiceAlerts; v4/TrafficSpeedBands every 300 s (its own
                    publish cadence, paged 500) — ONLY when LTA_ACCOUNT_KEY is in <repo>/.env or <repo>/../.env,
                    otherwise status "needs key". The key never reaches the log or any data file.

Every request carries a User-Agent. Errors back off exponentially (per source, capped). SIGTERM/SIGINT stop it
cleanly. Log: logs/twin_live.log (rotates at 5 MB). Pid lock: data/twin/live/.pid.
Run via pipeline/twin/live_feed.sh start|stop|status|restart (see pipeline/twin/LIVE.md); `--once` polls every source
one time and exits (handy for tests); `--fg` also logs to stderr.
"""
from __future__ import annotations

import gzip
import json
import logging
import logging.handlers
import os
import re
import signal
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / "data" / "twin" / "live"
LOGF = ROOT / "logs" / "twin_live.log"
PIDF = LIVE / ".pid"
CALLSIGNS = Path(__file__).resolve().parent / "callsigns.json"

UA = "sg-nation-tracker-twin/0.1 (localhost dev; live_feed.py)"
SGT = timezone(timedelta(hours=8))

URL_TAXI = "https://api.data.gov.sg/v1/transport/taxi-availability"
URL_CAMS = "https://api.data.gov.sg/v1/transport/traffic-images"
URL_ADSBFI = "https://opendata.adsb.fi/api/v3/lat/1.36/lon/103.99/dist/150"
URL_ADSBLOL = "https://api.adsb.lol/v2/point/1.36/103.99/150"
NEA_V2 = "https://api-open.data.gov.sg/v2/real-time/api/"
URL_2HR_V1 = "https://api.data.gov.sg/v1/environment/2-hour-weather-forecast"
LTA_BASE = "https://datamall2.mytransport.sg/ltaodataservice/"

ATTR_DGS = ("Contains information from data.gov.sg (taxi availability, traffic images, NEA weather) made available "
            "under the Singapore Open Data Licence v1.0")
ATTR_FI = "Flights: adsb.fi open data (personal, non-commercial)"
ATTR_LOL = "Flights: adsb.lol (ODbL)"

def _ssl_context() -> ssl.SSLContext:
    """python.org builds on macOS ship without a CA bundle → prefer certifi (bundled with requests) when importable."""
    cafile = os.environ.get("SSL_CERT_FILE")
    if not cafile:
        try:
            import certifi  # type: ignore
            cafile = certifi.where()
        except Exception:
            cafile = None
    try:
        return ssl.create_default_context(cafile=cafile)
    except Exception:
        return ssl.create_default_context()


SSL_CTX = _ssl_context()

FT = 0.3048            # ft → m
KT = 0.514444          # kt → m/s
FPM = 0.00508          # ft/min → m/s

log = logging.getLogger("twin_live")
stop = threading.Event()


# ---------------------------------------------------------------- helpers
def now_iso() -> str:
    return datetime.now(SGT).isoformat(timespec="seconds")


def atomic_write_json(path: Path, obj) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return len(data)


class HttpError(Exception):
    def __init__(self, code: int, body: bytes, url: str):
        super().__init__(f"HTTP {code} {url.split('?')[0]} {body[:160]!r}")
        self.code, self.body = code, body


class RateLimited(Exception):
    def __init__(self, wait_s: float, msg: str = "rate limited"):
        super().__init__(msg)
        self.wait_s = wait_s


def http_get(url: str, headers: dict | None = None, timeout: float = 25) -> bytes:
    h = {"User-Agent": UA, "Accept": "application/json", "Accept-Encoding": "gzip"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
            data = r.read()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                data = gzip.decompress(data)
            return data
    except urllib.error.HTTPError as e:
        body = b""
        try:
            body = e.read()[:400]
        except Exception:
            pass
        if e.code == 429:
            wait = 30.0
            ra = e.headers.get("Retry-After") if e.headers else None
            if ra and ra.strip().isdigit():
                wait = max(wait, float(ra.strip()))
            raise RateLimited(wait, f"HTTP 429 {url.split('?')[0]}")
        raise HttpError(e.code, body, url)


def get_json(url: str, headers: dict | None = None, timeout: float = 25):
    return json.loads(http_get(url, headers, timeout).decode("utf-8"))


def load_env() -> dict:
    """KEY=VALUE lines from <repo>/.env then <repo>/../.env (first wins). Values never logged."""
    out: dict = {}
    for p in (ROOT / ".env", ROOT.parent / ".env"):
        try:
            for line in p.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip().removeprefix("export ").strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in out:
                    out[k] = v
        except FileNotFoundError:
            continue
        except Exception as e:  # unreadable .env must not kill the daemon
            log.warning("could not read %s: %s", p.name, e)
    return out


def rnd(v, nd=5):
    try:
        return round(float(v), nd)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- status registry
_status_lock = threading.Lock()
STATUS: dict = {}
STARTED = now_iso()


def set_status(name: str, **kw):
    with _status_lock:
        cur = STATUS.setdefault(name, {"ok": False, "t": None, "n": 0, "err": None, "every_s": None, "fails": 0})
        cur.update(kw)
        snapshot = {"t": now_iso(), "pid": os.getpid(), "started": STARTED,
                    "attribution": [ATTR_DGS, ATTR_FI], "sources": json.loads(json.dumps(STATUS))}
        if any(s.get("src") == "adsb.lol" for s in STATUS.values()):
            snapshot["attribution"].append(ATTR_LOL)
        try:
            atomic_write_json(LIVE / "status.json", snapshot)
        except Exception as e:
            log.error("status.json write failed: %s", e)


# ---------------------------------------------------------------- source base class
class Source(threading.Thread):
    name_: str = "source"
    every_s: int = 60
    max_backoff_s: int = 600

    def __init__(self):
        super().__init__(name=self.name_, daemon=True)
        self.fails = 0
        set_status(self.name_, every_s=self.every_s)

    def poll(self) -> tuple[int, dict]:
        """Fetch + write. Return (n, extra status fields)."""
        raise NotImplementedError

    def run(self):
        while not stop.is_set():
            t0 = time.monotonic()
            delay = self.every_s
            try:
                n, extra = self.poll()
                self.fails = 0
                set_status(self.name_, ok=True, t=now_iso(), n=n, err=None, fails=0, **extra)
                log.info("%s ok n=%s %.1fs", self.name_, n, time.monotonic() - t0)
            except RateLimited as e:
                self.fails += 1
                delay = max(e.wait_s, 10)
                set_status(self.name_, ok=False, err=str(e)[:200], fails=self.fails)
                log.warning("%s rate limited → wait %ss", self.name_, delay)
            except Exception as e:  # noqa: BLE001 — a source must never kill the daemon
                self.fails += 1
                delay = min(self.every_s * (2 ** min(self.fails, 8)), self.max_backoff_s)
                set_status(self.name_, ok=False, err=f"{type(e).__name__}: {e}"[:200], fails=self.fails)
                log.warning("%s failed (%d): %s → retry in %ss", self.name_, self.fails, e, delay)
            stop.wait(max(1.0, delay - (time.monotonic() - t0)))


# ---------------------------------------------------------------- taxis
class Taxis(Source):
    name_, every_s, max_backoff_s = "taxis", 60, 600

    def poll(self):
        d = get_json(URL_TAXI)
        feat = (d.get("features") or [{}])[0]
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        props = feat.get("properties") or {}
        pts = [[rnd(c[0]), rnd(c[1])] for c in coords if isinstance(c, (list, tuple)) and len(c) >= 2]
        n = int(props.get("taxi_count") or len(pts))
        atomic_write_json(LIVE / "taxis.json", {"t": now_iso(), "feed_t": props.get("timestamp"), "n": n, "pts": pts,
                                                "src": "LTA via data.gov.sg", "attribution": ATTR_DGS})
        return n, {"feed_t": props.get("timestamp")}


# ---------------------------------------------------------------- traffic cameras
class Cameras(Source):
    name_, every_s, max_backoff_s = "cameras", 60, 600

    def poll(self):
        d = get_json(URL_CAMS)
        item = (d.get("items") or [{}])[0]
        cams = []
        for c in item.get("cameras") or []:
            loc = c.get("location") or {}
            meta = c.get("image_metadata") or {}
            cams.append({"id": str(c.get("camera_id")), "lon": rnd(loc.get("longitude"), 6), "lat": rnd(loc.get("latitude"), 6),
                         "img": c.get("image"), "ts": c.get("timestamp"), "w": meta.get("width"), "h": meta.get("height"),
                         "md5": meta.get("md5")})
        atomic_write_json(LIVE / "cameras.json", {"t": now_iso(), "feed_t": item.get("timestamp"), "n": len(cams), "cams": cams,
                                                  "src": "LTA via data.gov.sg", "attribution": ATTR_DGS})
        return len(cams), {"feed_t": item.get("timestamp")}


# ---------------------------------------------------------------- flights (ADS-B)
def load_callsigns() -> dict:
    try:
        return json.loads(CALLSIGNS.read_text()).get("prefixes") or {}
    except Exception as e:
        log.warning("callsigns.json unreadable: %s", e)
        return {}


_CALL_RE = re.compile(r"^([A-Z]{3})[0-9]")


class Flights(Source):
    name_, every_s, max_backoff_s = "flights", 10, 120
    LOL_MIN_GAP_S = 200
    TRAIL_LEN = 20
    TRAIL_TTL_S = 600

    def __init__(self):
        super().__init__()
        self.airlines = load_callsigns()
        self.trails: dict[str, list] = {}
        self.last_seen: dict[str, float] = {}
        self.last_lol = 0.0
        self.fi_fail_streak = 0

    def normalise(self, raw: dict, src: str, now_epoch: float) -> list[dict]:
        out = []
        for a in raw.get("ac") or []:
            lat, lon = a.get("lat"), a.get("lon")
            if lat is None or lon is None:
                continue
            ab = a.get("alt_baro")
            ground = 1 if ab == "ground" else 0
            if ground:
                alt_m = 0
            elif isinstance(ab, (int, float)):
                alt_m = round(ab * FT)
            elif isinstance(a.get("alt_geom"), (int, float)):
                alt_m = round(a["alt_geom"] * FT)
            else:
                alt_m = None
            gs = a.get("gs")
            gs_ms = round(gs * KT, 1) if isinstance(gs, (int, float)) else None
            trk = a.get("track")
            if not isinstance(trk, (int, float)):
                trk = a.get("true_heading") if isinstance(a.get("true_heading"), (int, float)) else a.get("mag_heading")
            trk = round(trk, 1) if isinstance(trk, (int, float)) else None
            vr = a.get("baro_rate") if isinstance(a.get("baro_rate"), (int, float)) else a.get("geom_rate")
            vr_ms = round(vr * FPM, 2) if isinstance(vr, (int, float)) else None
            call = (a.get("flight") or "").strip() or None
            airline = None
            if call:
                m = _CALL_RE.match(call)
                if m:
                    airline = self.airlines.get(m.group(1))
            seen_pos = a.get("seen_pos") if isinstance(a.get("seen_pos"), (int, float)) else a.get("seen")
            seen_s = round(seen_pos, 1) if isinstance(seen_pos, (int, float)) else None
            hexid = str(a.get("hex") or "").lower()
            if not hexid:
                continue
            fix_t = int(now_epoch - (seen_s or 0))
            ac = {"hex": hexid, "call": call, "airline": airline, "lon": rnd(lon, 6), "lat": rnd(lat, 6), "alt_m": alt_m,
                  "gs_ms": gs_ms, "trk": trk, "vr_ms": vr_ms, "type": a.get("t"), "desc": a.get("desc"), "reg": a.get("r"),
                  "op": a.get("ownOp"), "squawk": a.get("squawk"), "cat": a.get("category"), "from": None, "to": None,
                  "ground": ground, "seen_s": seen_s, "pos_t": fix_t, "msg": a.get("type")}
            # trail: last TRAIL_LEN distinct positions per hex as [lon, lat, alt_m, epoch_s]
            tr = self.trails.setdefault(hexid, [])
            if not tr or abs(tr[-1][0] - ac["lon"]) > 2e-5 or abs(tr[-1][1] - ac["lat"]) > 2e-5:
                tr.append([ac["lon"], ac["lat"], alt_m if alt_m is not None else 0, fix_t])
                del tr[:-self.TRAIL_LEN]
            self.last_seen[hexid] = now_epoch
            ac["trail"] = list(tr)
            out.append(ac)
        # purge trails of aircraft gone for TRAIL_TTL_S
        for h in [h for h, t in self.last_seen.items() if now_epoch - t > self.TRAIL_TTL_S]:
            self.trails.pop(h, None)
            self.last_seen.pop(h, None)
        return out

    def poll(self):
        now_epoch = time.time()
        src, raw = "adsb.fi", None
        try:
            raw = get_json(URL_ADSBFI, timeout=15)
            self.fi_fail_streak = 0
        except Exception as e:
            self.fi_fail_streak += 1
            if now_epoch - self.last_lol >= self.LOL_MIN_GAP_S:
                self.last_lol = now_epoch
                log.warning("adsb.fi failed (%s) → adsb.lol fallback", e)
                raw = get_json(URL_ADSBLOL, timeout=15)
                src = "adsb.lol"
            else:
                raise
        ac = self.normalise(raw, src, now_epoch)
        airborne = sum(1 for a in ac if not a["ground"])
        doc = {"t": now_iso(), "src": src, "n": len(ac), "airborne": airborne, "ground": len(ac) - airborne,
               "attribution": ATTR_LOL if src == "adsb.lol" else ATTR_FI, "feed_now": raw.get("now"), "ac": ac}
        atomic_write_json(LIVE / "flights.json", doc)
        return len(ac), {"src": src, "airborne": airborne, "ground": len(ac) - airborne, "fi_fail_streak": self.fi_fail_streak}


# ---------------------------------------------------------------- NEA weather (v2 readings)
def _nea_v2(name: str):
    d = get_json(NEA_V2 + name)
    if d.get("code") not in (0, None):
        msg = d.get("errorMsg") or ""
        if "try again" in msg.lower() or d.get("code") == 24:
            raise RateLimited(30, f"NEA {name}: {msg}")
        raise RuntimeError(f"NEA {name}: code {d.get('code')} {msg}")
    return d.get("data") or {}


def _stations_and_values(data: dict):
    st = {}
    for s in data.get("stations") or []:
        loc = s.get("location") or {}
        st[s.get("id")] = {"id": s.get("id"), "name": s.get("name"), "lon": rnd(loc.get("longitude")), "lat": rnd(loc.get("latitude"))}
    rd = (data.get("readings") or [{}])[0]
    vals = {r.get("stationId"): r.get("value") for r in rd.get("data") or []}
    return st, vals, rd.get("timestamp")


class Weather(Source):
    name_, every_s, max_backoff_s = "weather", 300, 1800
    GAP_S = 2.0

    def poll(self):
        parts = {}
        errors = []
        for i, key in enumerate(("rainfall", "wind-speed", "wind-direction", "air-temperature", "relative-humidity")):
            if i:
                stop.wait(self.GAP_S)
            try:
                parts[key] = _stations_and_values(_nea_v2(key))
            except RateLimited:
                raise
            except Exception as e:
                errors.append(f"{key}: {e}")
                log.warning("weather %s failed: %s", key, e)
        if not parts:
            raise RuntimeError("; ".join(errors) or "no NEA data")

        def rows(key, field, nd=1):
            if key not in parts:
                return [], None
            st, vals, ts = parts[key]
            out = []
            for sid, v in vals.items():
                s = st.get(sid)
                if s and isinstance(v, (int, float)):
                    out.append({**s, field: round(v, nd)})
            return out, ts

        rain, t_rain = rows("rainfall", "mm", 2)
        temp, t_temp = rows("air-temperature", "c")
        rh, t_rh = rows("relative-humidity", "pct")
        ws, t_ws = rows("wind-speed", "kt")
        wd, _ = rows("wind-direction", "deg", 0)
        wind = []
        by_id = {w["id"]: w for w in wd}
        for w in ws:
            d = by_id.get(w["id"])
            if d is not None:
                wind.append({**w, "deg": d["deg"]})
        doc = {"t": now_iso(), "readings_t": {"rain": t_rain, "wind": t_ws, "temp": t_temp, "rh": t_rh},
               "rain": rain, "wind": wind, "temp": temp, "rh": rh, "rain_unit": "mm per 5 min", "wind_unit": "knots, direction from",
               "src": "NEA via data.gov.sg", "attribution": ATTR_DGS, "errors": errors or None}
        atomic_write_json(LIVE / "weather.json", doc)
        if errors:
            set_status(self.name_, err="; ".join(errors)[:200])
        return len(rain), {"wind": len(wind), "temp": len(temp), "rh": len(rh), "feed_t": t_rain}


# ---------------------------------------------------------------- forecast.json: 2-hr (v1) + PSI + 24-hr (v2), merged
_forecast_lock = threading.Lock()
FORECAST: dict = {"two_hr": None, "psi": None, "day": None}


def write_forecast():
    with _forecast_lock:
        doc = {"t": now_iso(), **FORECAST, "src": "NEA via data.gov.sg", "attribution": ATTR_DGS}
        atomic_write_json(LIVE / "forecast.json", doc)


class Forecast2h(Source):
    name_, every_s, max_backoff_s = "forecast2h", 1800, 3600

    def poll(self):
        d = get_json(URL_2HR_V1)
        areas = {a.get("name"): a.get("label_location") or {} for a in d.get("area_metadata") or []}
        item = (d.get("items") or [{}])[0]
        vp = item.get("valid_period") or {}
        rows = []
        for f in item.get("forecasts") or []:
            loc = areas.get(f.get("area")) or {}
            rows.append({"n": f.get("area"), "lon": rnd(loc.get("longitude")), "lat": rnd(loc.get("latitude")), "f": f.get("forecast")})
        FORECAST["two_hr"] = {"t": item.get("update_timestamp") or item.get("timestamp"), "valid": [vp.get("start"), vp.get("end")], "areas": rows}
        write_forecast()
        return len(rows), {"feed_t": item.get("timestamp")}


PSI_BANDS = [(50, "Good"), (100, "Moderate"), (200, "Unhealthy"), (300, "Very unhealthy"), (10 ** 9, "Hazardous")]


def psi_band(v):
    for hi, name in PSI_BANDS:
        if v <= hi:
            return name
    return None


class Psi(Source):
    name_, every_s, max_backoff_s = "psi", 3600, 7200

    def poll(self):
        d = _nea_v2("psi")
        regions = {}
        for r in d.get("regionMetadata") or []:
            loc = r.get("labelLocation") or {}
            regions[r.get("name")] = {"lon": rnd(loc.get("longitude")), "lat": rnd(loc.get("latitude"))}
        item = (d.get("items") or [{}])[0]
        rd = item.get("readings") or {}
        for name, reg in regions.items():
            psi = (rd.get("psi_twenty_four_hourly") or {}).get(name)
            reg["psi"] = psi
            reg["band"] = psi_band(psi) if isinstance(psi, (int, float)) else None
            reg["pm25"] = (rd.get("pm25_twenty_four_hourly") or {}).get(name)
            reg["pm10"] = (rd.get("pm10_twenty_four_hourly") or {}).get(name)
            reg["o3"] = (rd.get("o3_eight_hour_max") or {}).get(name)
        FORECAST["psi"] = {"t": item.get("timestamp"), "updated": item.get("updatedTimestamp"), "regions": regions}
        n = len(regions)
        stop.wait(2.0)
        try:
            d24 = _nea_v2("twenty-four-hr-forecast")
            rec = (d24.get("records") or [{}])[0]
            gen = rec.get("general") or {}
            FORECAST["day"] = {"t": rec.get("updatedTimestamp") or rec.get("timestamp"), "date": rec.get("date"),
                               "forecast": (gen.get("forecast") or {}).get("text") if isinstance(gen.get("forecast"), dict) else gen.get("forecast"),
                               "temperature": gen.get("temperature"), "rh": gen.get("relativeHumidity"), "wind": gen.get("wind"),
                               "valid": gen.get("validPeriod"), "periods": rec.get("periods")}
        except RateLimited:
            raise
        except Exception as e:
            log.warning("24-hr forecast failed: %s", e)
            set_status(self.name_, err=f"24-hr: {e}"[:200])
        write_forecast()
        return n, {"feed_t": item.get("updatedTimestamp") or item.get("timestamp")}


# ---------------------------------------------------------------- LTA DataMall (key required)
class Lta(Source):
    name_, every_s, max_backoff_s = "lta", 120, 900
    BANDS_EVERY_S = 300
    MAX_PAGES = 200

    def __init__(self):
        super().__init__()
        self.bands_t = 0.0
        self.bands: list = []
        self.last_needs_key_write = 0.0

    def _get(self, key: str, path: str):
        return get_json(LTA_BASE + path, headers={"AccountKey": key, "accept": "application/json"}, timeout=30)

    def poll(self):
        key = load_env().get("LTA_ACCOUNT_KEY")
        if not key:
            if time.time() - self.last_needs_key_write > 600:
                self.last_needs_key_write = time.time()
                atomic_write_json(LIVE / "lta.json", {"t": now_iso(), "needs_key": True, "speedbands": [], "incidents": [],
                                                      "train_alerts": None, "erp": [], "src": "LTA DataMall",
                                                      "note": "Set LTA_ACCOUNT_KEY in .env (free account) — see state/SG_TWIN_STATE.md"})
            set_status(self.name_, ok=False, err="needs key", n=0, needs_key=True)
            log.info("lta: needs key (LTA_ACCOUNT_KEY not set)")
            raise _Skip()
        incidents = []
        for v in (self._get(key, "TrafficIncidents").get("value") or []):
            incidents.append({"type": v.get("Type"), "lon": rnd(v.get("Longitude"), 6), "lat": rnd(v.get("Latitude"), 6), "msg": v.get("Message")})
        stop.wait(0.5)
        ta = self._get(key, "TrainServiceAlerts").get("value") or {}
        train_alerts = {"status": ta.get("Status"), "affected": ta.get("AffectedSegments") or [], "message": ta.get("Message") or []}
        now = time.time()
        if now - self.bands_t >= self.BANDS_EVERY_S:
            bands = []
            for page in range(self.MAX_PAGES):
                stop.wait(0.3)
                rows = self._get(key, f"v4/TrafficSpeedBands?$skip={page * 500}").get("value") or []
                for v in rows:
                    try:
                        bands.append({"id": v.get("LinkID"), "a": [float(v["StartLon"]), float(v["StartLat"])], "b": [float(v["EndLon"]), float(v["EndLat"])],
                                      "band": int(v.get("SpeedBand") or 0), "road": v.get("RoadName"), "cat": v.get("RoadCategory"),
                                      "min": v.get("MinimumSpeed"), "max": v.get("MaximumSpeed")})
                    except (KeyError, TypeError, ValueError):
                        continue
                if len(rows) < 500:
                    break
            self.bands, self.bands_t = bands, now
        atomic_write_json(LIVE / "lta.json", {"t": now_iso(), "needs_key": False, "speedbands": self.bands, "bands_t": datetime.fromtimestamp(self.bands_t, SGT).isoformat(timespec="seconds") if self.bands_t else None,
                                              "incidents": incidents, "train_alerts": train_alerts, "erp": [], "src": "LTA DataMall",
                                              "attribution": "LTA DataMall (Singapore Open Data Licence v1.0)"})
        return len(incidents), {"speedbands": len(self.bands), "train_status": train_alerts.get("status"), "needs_key": False}

    def run(self):  # same loop as Source.run, but a _Skip (no key) is not a failure
        while not stop.is_set():
            t0 = time.monotonic()
            delay = self.every_s
            try:
                n, extra = self.poll()
                self.fails = 0
                set_status(self.name_, ok=True, t=now_iso(), n=n, err=None, fails=0, **extra)
                log.info("%s ok incidents=%s %.1fs", self.name_, n, time.monotonic() - t0)
            except _Skip:
                pass
            except RateLimited as e:
                self.fails += 1
                delay = max(e.wait_s, 10)
                set_status(self.name_, ok=False, err=str(e)[:200], fails=self.fails)
            except Exception as e:  # noqa: BLE001
                self.fails += 1
                delay = min(self.every_s * (2 ** min(self.fails, 6)), self.max_backoff_s)
                set_status(self.name_, ok=False, err=f"{type(e).__name__}: {e}"[:200], fails=self.fails)
                log.warning("%s failed (%d): %s → retry in %ss", self.name_, self.fails, e, delay)
            stop.wait(max(1.0, delay - (time.monotonic() - t0)))


class _Skip(Exception):
    pass


# ---------------------------------------------------------------- process plumbing
def setup_logging(fg: bool):
    LOGF.parent.mkdir(parents=True, exist_ok=True)
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s")
    h = logging.handlers.RotatingFileHandler(LOGF, maxBytes=5 * 1024 * 1024, backupCount=2)
    h.setFormatter(fmt)
    log.addHandler(h)
    if fg:
        s = logging.StreamHandler(sys.stderr)
        s.setFormatter(fmt)
        log.addHandler(s)


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def acquire_pid_lock() -> bool:
    LIVE.mkdir(parents=True, exist_ok=True)
    if PIDF.exists():
        try:
            other = int(PIDF.read_text().strip() or 0)
        except ValueError:
            other = 0
        if other and other != os.getpid() and pid_alive(other):
            print(f"live_feed.py already running (pid {other}); use live_feed.sh stop first", file=sys.stderr)
            return False
    PIDF.write_text(str(os.getpid()))
    return True


def release_pid_lock():
    try:
        if PIDF.exists() and PIDF.read_text().strip() == str(os.getpid()):
            PIDF.unlink()
    except Exception:
        pass


def main(argv: list[str]) -> int:
    once = "--once" in argv
    fg = "--fg" in argv or once
    setup_logging(fg)
    if not acquire_pid_lock():
        return 1
    sources = [Taxis(), Cameras(), Flights(), Weather(), Forecast2h(), Psi(), Lta()]
    log.info("live_feed.py start pid=%d once=%s sources=%s", os.getpid(), once, [s.name_ for s in sources])

    def on_signal(signum, _frame):
        log.info("signal %s → stopping", signum)
        stop.set()

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    try:
        if once:
            for s in sources:
                try:
                    n, extra = s.poll()
                    set_status(s.name_, ok=True, t=now_iso(), n=n, err=None, **extra)
                    print(f"{s.name_:10s} ok   n={n} {extra}")
                except _Skip:
                    print(f"{s.name_:10s} skip needs key")
                except Exception as e:  # noqa: BLE001
                    set_status(s.name_, ok=False, err=str(e)[:200])
                    print(f"{s.name_:10s} FAIL {e}")
            return 0
        for s in sources:
            s.start()
            stop.wait(0.7)  # stagger thread starts so first calls do not burst one host
        while not stop.is_set():
            stop.wait(5.0)
            if all(not s.is_alive() for s in sources):
                log.error("all source threads died")
                break
        for s in sources:
            s.join(timeout=5)
        log.info("live_feed.py stopped")
        return 0
    finally:
        release_pid_lock()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
