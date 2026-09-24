"""cn_lib -- shared conventions for the China lanes: province register (adcode / Chinese / English /
short key), name normalisation, and the source-record helper. Every lane joins provinces on `key`."""
import re

# adcode, official Chinese name, short Chinese, English, type
PROVINCES = [
    (110000, "北京市", "北京", "Beijing", "municipality"),
    (120000, "天津市", "天津", "Tianjin", "municipality"),
    (130000, "河北省", "河北", "Hebei", "province"),
    (140000, "山西省", "山西", "Shanxi", "province"),
    (150000, "内蒙古自治区", "内蒙古", "Inner Mongolia", "autonomous region"),
    (210000, "辽宁省", "辽宁", "Liaoning", "province"),
    (220000, "吉林省", "吉林", "Jilin", "province"),
    (230000, "黑龙江省", "黑龙江", "Heilongjiang", "province"),
    (310000, "上海市", "上海", "Shanghai", "municipality"),
    (320000, "江苏省", "江苏", "Jiangsu", "province"),
    (330000, "浙江省", "浙江", "Zhejiang", "province"),
    (340000, "安徽省", "安徽", "Anhui", "province"),
    (350000, "福建省", "福建", "Fujian", "province"),
    (360000, "江西省", "江西", "Jiangxi", "province"),
    (370000, "山东省", "山东", "Shandong", "province"),
    (410000, "河南省", "河南", "Henan", "province"),
    (420000, "湖北省", "湖北", "Hubei", "province"),
    (430000, "湖南省", "湖南", "Hunan", "province"),
    (440000, "广东省", "广东", "Guangdong", "province"),
    (450000, "广西壮族自治区", "广西", "Guangxi", "autonomous region"),
    (460000, "海南省", "海南", "Hainan", "province"),
    (500000, "重庆市", "重庆", "Chongqing", "municipality"),
    (510000, "四川省", "四川", "Sichuan", "province"),
    (520000, "贵州省", "贵州", "Guizhou", "province"),
    (530000, "云南省", "云南", "Yunnan", "province"),
    (540000, "西藏自治区", "西藏", "Tibet", "autonomous region"),
    (610000, "陕西省", "陕西", "Shaanxi", "province"),
    (620000, "甘肃省", "甘肃", "Gansu", "province"),
    (630000, "青海省", "青海", "Qinghai", "province"),
    (640000, "宁夏回族自治区", "宁夏", "Ningxia", "autonomous region"),
    (650000, "新疆维吾尔自治区", "新疆", "Xinjiang", "autonomous region"),
    (710000, "台湾省", "台湾", "Taiwan", "not covered by NBS statistics"),
    (810000, "香港特别行政区", "香港", "Hong Kong", "special administrative region"),
    (820000, "澳门特别行政区", "澳门", "Macao", "special administrative region"),
]
BY_SHORT = {p[2]: p for p in PROVINCES}
BY_ADCODE = {p[0]: p for p in PROVINCES}
BY_EN = {p[3].lower(): p for p in PROVINCES}
EN_ALIASES = {"nei mongol": "内蒙古", "inner mongolia": "内蒙古", "neimenggu": "内蒙古", "xizang": "西藏", "tibet": "西藏",
              "guangxi zhuang": "广西", "ningxia hui": "宁夏", "xinjiang uygur": "新疆", "xinjiang uyghur": "新疆",
              "hong kong": "香港", "hongkong": "香港", "macau": "澳门", "macao": "澳门"}
_SUFFIX = re.compile(r"(壮族自治区|回族自治区|维吾尔自治区|自治区|特别行政区|省|市)$")


def prov_key(name) -> str | None:
    """Any official spelling (中文 long/short, English, pinyin variants) -> short Chinese key, else None."""
    if name is None:
        return None
    s = str(name).strip().replace("　", "").replace(" ", "")
    if s in BY_SHORT:
        return s
    s2 = _SUFFIX.sub("", s)
    if s2 in BY_SHORT:
        return s2
    e = str(name).strip().lower().replace("  ", " ")
    e = re.sub(r"\s*(province|municipality|autonomous region|s\.a\.r\.|sar)$", "", e).strip()
    if e in EN_ALIASES:
        return EN_ALIASES[e]
    if e in BY_EN:
        return BY_EN[e][2]
    return None


def prov_en(key) -> str:
    p = BY_SHORT.get(key)
    return p[3] if p else str(key)


MAINLAND = [p[2] for p in PROVINCES if p[0] < 700000]          # the 31 units NBS reports on


def src(name, url, publisher, *, retrieved=None, method=None, note=None) -> dict:
    """Source record. method: 'html-table' | 'json-api' | 'transcribed-from-image' | 'text' ..."""
    d = {"name": name, "publisher": publisher, "url": url}
    if retrieved: d["retrieved"] = retrieved
    if method: d["method"] = method
    if note: d["note"] = note
    return d
