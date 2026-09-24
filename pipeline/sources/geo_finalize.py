"""Lane C (geo_*): assemble data/raw/geo_manifest.json from every write_geo() call
this session recorded in data/raw/_geo_manifest_parts.json. Run this LAST, after
every other geo_*.py fetcher. Also sanity-prints what's actually on disk in
data/geo/ so a mismatch (a fetcher that silently failed) is obvious.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, GEO                     # noqa: E402
from geo_util import manifest                         # noqa: E402


def main():
    entries = manifest()
    on_disk = sorted(f for f in os.listdir(GEO) if f.endswith(".geojson"))
    recorded = sorted(e["file"] for e in entries)

    save_raw("geo_manifest", entries,
            sources=[{"name": e["publisher"], "url": e["source_url"]} for e in entries])

    print(f"\n  {len(entries)} files recorded in manifest, {len(on_disk)} .geojson files on disk")
    missing_from_disk = set(recorded) - set(on_disk)
    missing_from_manifest = set(on_disk) - set(recorded)
    if missing_from_disk:
        print(f"  WARNING recorded but not on disk: {sorted(missing_from_disk)}")
    if missing_from_manifest:
        print(f"  WARNING on disk but not recorded: {sorted(missing_from_manifest)}")

    total_kb = sum(e["size_kb"] for e in entries)
    print(f"  total size: {total_kb/1024:.1f} MB")
    for e in entries:
        print(f"    {e['file']:32s} {e['features']:>7d} features  {e['size_kb']:>9.1f} KB  {e['crs']}")


if __name__ == "__main__":
    main()
