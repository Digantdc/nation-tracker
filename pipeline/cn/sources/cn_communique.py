"""China lane A -- NBS annual Statistical Communique on National Economic and Social Development
(中华人民共和国国民经济和社会发展统计公报), the primary official release of China's headline
national numbers.

Index: https://www.stats.gov.cn/sj/tjgb/ndtjgb/  (yearly bulletin listing; each entry links to the
article page on stats.gov.cn). Pages are plain HTML (served UTF-8 in the current CMS; a GB18030
fallback is kept because older stats.gov.cn pages are GB2312/GB18030).

Every figure is pulled by an anchored regular expression over the de-tagged page text and is stored
with `quote` -- the exact sentence it came from -- so any number can be audited back to the
communique wording without re-fetching. Nothing is inferred: if a communique does not print a
figure (e.g. the 2020 edition deferred population to the 7th census and gave urbanisation only as
"超过60%"), the field is recorded as not found, with the qualitative sentence kept where one exists.

Numbers keep NBS units: 万人 (10k persons), 亿元 (100m yuan), 元 (yuan), % and ‰.

Coverage: the 13 headline fields this lane started with, plus the People / Health / Education /
Income / Housing / Transport / Port & Air / Resilience / Money / Economy blocks the parity tabs
need -- 118 fields in all. Some of them are printed only inside the communique's numbered tables
(表1 population by sex and age, 表8/9 real estate, 表10 trade, 表16 deposits and loans, 表3/4
product output), so the page is rendered twice: `_plain` for prose and `_plain_cells`, which keeps
the table cell boundaries. Field keys follow the tracker's parity schema; where NBS prints a
different unit from the one the key name suggests (港口货物吞吐量 in 亿吨, M2 in 万亿元,
旅客运输总量 in 亿人次 ...) the PRINTED unit is stored and the field carries a `note` -- nothing is
converted and nothing is derived. Fields the communiques never print (Gini, life expectancy, the
70-city house price index, 农民工总量, network length stocks, provincial detail) stay in each
year's `not_found` and are listed in docs/cn/SOURCES_SOCIAL.md § NOT AVAILABLE.
"""
import sys, os, re, html

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt                             # noqa: E402
from cn_lib import src                                                             # noqa: E402

INDEX = "https://www.stats.gov.cn/sj/tjgb/ndtjgb/"
HOST = "https://www.stats.gov.cn"
HDRS = {"Referer": INDEX, "Accept": "text/html,application/xhtml+xml"}
# The brief asks for 2024, 2023 and -- if the listing reaches -- 2020. The listing currently reaches
# 2018, and the same regexes work on every edition, so every listed year is extracted; these three
# are the ones whose absence would be a lane failure.
YEARS_REQUIRED = ["2024", "2023", "2020"]
# Checked every run so the "no pre-2018 communique is reachable" claim stays a measurement, not a memory.
OLDER_PROBES = ["https://www.stats.gov.cn/sj/tjgb/",
                "https://www.stats.gov.cn/sj/zxfb/",
                "https://www.stats.gov.cn/tjsj/tjgb/ndtjgb/"]

NUM = r"(\d[\d,]*(?:\.\d+)?)"
UP = r"(增长|上涨|提高|增加)"
DN = r"(下降|回落|减少|降低)"
# Many headline numbers are published only inside the communique's numbered tables (表1 population
# by sex/age, 表8/9 real estate, 表10 trade, 表16 deposits & loans ...). `_plain` collapses those
# tables into one unreadable digit string, so a second rendering of the same page keeps the cell
# boundaries: T between cells, 。 at the end of each row. Outside tables the two texts are identical,
# so a prose pattern behaves the same in either; table patterns are anchored on ROW + ... + T.
T = "❘"          # cell separator inserted at </td>
ROW = "(?<=。)"   # start of a table row (the preceding </tr> became 。)


def _signed(direction: str, value: float) -> float:
    return -value if direction in ("下降", "回落", "减少", "降低") else value


# key -> (label_en, label_zh, unit, [ (regex, extractor, note) ... ])
#   extractor: "num" plain number | "signed" (direction group 1, number group 2) | "none" (quote only)
FIELDS = [
    ("pop_yearend_10k", "Year-end national population", "年末全国人口", "万人", [
        (rf"年末全国人口(?:\[\d+\])?{NUM}万人", "num", None),
        (rf"年末(?:全国|中国)?大陆总人口(?:\[\d+\])?{NUM}万人", "num",
         "older wording: '年末全国大陆总人口' (mainland total, excludes HK/Macao/Taiwan and foreign residents)"),
    ]),
    ("urban_share_pct", "Urbanisation rate (permanent residents)", "常住人口城镇化率", "%", [
        (rf"年末(?:全国)?常住人口城镇化率为{NUM}%", "num", None),
        (rf"（常住人口城镇化率）为{NUM}%", "num", "older wording: printed inside the population sentence"),
        (rf"年末(?:全国)?常住人口城镇化率(?:超过|达到)?{NUM}%", "none",
         "published only as a threshold ('超过X%'), not a point estimate -- value left null"),
    ]),
    ("births_10k", "Births during the year", "全年出生人口", "万人", [
        (rf"全年出生人口{NUM}万人", "num", None),
    ]),
    ("deaths_10k", "Deaths during the year", "死亡人口", "万人", [
        (rf"死亡人口{NUM}万人", "num", None),
    ]),
    ("nat_growth_permille", "Natural population growth rate", "人口自然增长率", "‰", [
        (r"自然增长率为(-?\d+(?:\.\d+)?)‰", "num", None),
    ]),
    ("gdp_100m", "Gross domestic product", "国内生产总值", "亿元", [
        (rf"全年国内生产总值(?:\[\d+\])?{NUM}亿元", "num", None),
    ]),
    ("gdp_growth_pct", "GDP growth over previous year (real)", "国内生产总值比上年增长", "%", [
        (rf"全年国内生产总值(?:\[\d+\])?\d[\d,]*(?:\.\d+)?亿元，比上年(?:{UP}|{DN}){NUM}%",
         "signed_gdp", None),
    ]),
    ("gdp_pc_yuan", "GDP per capita", "人均国内生产总值", "元", [
        (rf"(?:全年|预计全年)人均国内生产总值{NUM}元", "num", None),
        (rf"(?<![区值、])人均国内生产总值{NUM}元", "num", "printed without a 全年 prefix (older wording)"),
    ]),
    ("budget_rev_100m", "General public budget revenue", "全国一般公共预算收入", "亿元", [
        (rf"全国一般公共预算收入{NUM}亿元", "num", None),
    ]),
    ("budget_exp_100m", "General public budget expenditure", "全国一般公共预算支出", "亿元", [
        (rf"全国一般公共预算支出{NUM}亿元", "num", None),
    ]),
    ("cpi_change_pct", "Consumer price index, change over previous year", "居民消费价格比上年涨跌", "%", [
        (rf"全年居民消费价格比上年(?:{UP}|{DN}){NUM}%", "signed2", None),
        (r"全年居民消费价格与上年持平", "zero", "printed as '与上年持平' (unchanged from the previous year)"),
    ]),
    ("urban_unemp_pct", "Urban surveyed unemployment rate", "城镇调查失业率", "%", [
        (rf"全年全国城镇调查失业率平均值为{NUM}%", "num", "annual average"),
        (rf"年末全国城镇调查失业率为{NUM}%", "num", "year-end (no annual average printed)"),
    ]),
    ("disp_income_pc_yuan", "Per-capita disposable income, national residents", "全国居民人均可支配收入", "元", [
        (rf"全年全国居民人均可支配收入{NUM}元", "num", None),
        (rf"全年全国居民人均可支配收入中位数(?:\[\d+\])?{NUM}元", "num", "median (mean not printed)"),
    ]),

    # ------------------------------------------------------------------ People
    ("pop_male_10k", "Male population, year-end", "男性人口", "万人", [
        (rf"{ROW}(?:其中：)?男性{T}{NUM}{T}", "num", "表1 年末人口数及其构成"),
    ]),
    ("pop_female_10k", "Female population, year-end", "女性人口", "万人", [
        (rf"{ROW}女性{T}{NUM}{T}", "num", "表1 年末人口数及其构成"),
    ]),
    ("sex_ratio", "Sex ratio (females = 100)", "总人口性别比", "女=100", [
        (rf"总人口性别比(?:为)?{NUM}", "num", None),
    ]),
    ("pop_60plus_10k", "Population aged 60 and over", "60周岁及以上人口", "万人", [
        (rf"{ROW}60周岁及以上{T}{NUM}{T}", "num", "表1 年末人口数及其构成"),
    ]),
    ("pop_60plus_pct", "Share of population aged 60 and over", "60周岁及以上人口比重", "%", [
        (rf"{ROW}60周岁及以上{T}\d[\d,]*{T}{NUM}", "num", "表1 年末人口数及其构成"),
    ]),
    ("pop_65plus_10k", "Population aged 65 and over", "65周岁及以上人口", "万人", [
        (rf"{ROW}其中：65周岁及以上{T}{NUM}{T}", "num", "表1 年末人口数及其构成"),
    ]),
    ("pop_65plus_pct", "Share of population aged 65 and over", "65周岁及以上人口比重", "%", [
        (rf"{ROW}其中：65周岁及以上{T}\d[\d,]*{T}{NUM}", "num", "表1 年末人口数及其构成"),
    ]),
    ("pop_working_16_59_10k", "Population aged 16-59", "16-59岁人口", "万人", [
        (rf"{ROW}16-59岁（含不满60周岁）{T}{NUM}{T}", "num", "表1 年末人口数及其构成"),
    ]),
    ("migrant_workers_10k", "Migrant workers, total", "农民工总量", "万人", [
        (rf"农民工总量(?:为)?{NUM}万人", "num", None),
    ]),
    ("urban_new_jobs_10k", "New urban jobs created during the year", "城镇新增就业", "万人", [
        (rf"全年(?:全国)?城镇新增就业(?:人数)?(?:\[\d+\])?{NUM}万人", "num", None),
    ]),
    ("employed_persons_10k", "Employed persons, year-end", "年末全国就业人员", "万人", [
        (rf"年末全国就业人员{NUM}万人", "num", None),
        (rf"全国就业人员{NUM}万人", "num", "printed without a 年末 prefix"),
    ]),
    ("urban_employed_10k", "Urban employed persons, year-end", "城镇就业人员", "万人", [
        (rf"其中城镇就业人员{NUM}万人", "num", None),
    ]),

    # ------------------------------------------------------------------ Income
    ("disp_income_urban_yuan", "Per-capita disposable income, urban residents", "城镇居民人均可支配收入", "元", [
        (rf"城镇居民人均可支配收入{NUM}元", "num", None),
    ]),
    ("disp_income_rural_yuan", "Per-capita disposable income, rural residents", "农村居民人均可支配收入", "元", [
        (rf"(?<!贫困地区)(?<!\])(?<![区县镇])农村居民人均可支配收入{NUM}元", "num",
         "the 贫困地区[n]/脱贫县 rural-income sentences are excluded by the lookbehinds"),
    ]),
    ("disp_income_median_yuan", "Median per-capita disposable income", "全国居民人均可支配收入中位数", "元", [
        (rf"全国居民人均可支配收入中位数(?:\[\d+\])?{NUM}元", "num", None),
    ]),
    ("disp_income_real_growth_pct", "Per-capita disposable income, real growth", "居民人均可支配收入实际增长", "%", [
        (rf"全年全国居民人均可支配收入\d[\d,]*元，比上年(?:{UP}|{DN})\d[\d,]*(?:\.\d+)?%，"
         rf"扣除价格因素，实际(?:{UP}|{DN}){NUM}%", "signed_last", None),
    ]),
    ("consumption_pc_yuan", "Per-capita consumption expenditure", "居民人均消费支出", "元", [
        (rf"全年全国居民人均消费支出{NUM}元", "num", None),
    ]),
    ("engel_pct", "Engel coefficient, national residents", "居民恩格尔系数", "%", [
        (rf"全国居民恩格尔系数为{NUM}%", "num", None),
    ]),
    ("pension_participants_10k", "Basic pension insurance participants, all schemes", "参加基本养老保险人数", "万人", [
        (rf"年末全国参加基本养老保险人数{NUM}万人", "num", None),
    ]),
    ("pension_urban_employee_10k", "Urban-employee basic pension insurance participants",
     "参加城镇职工基本养老保险人数", "万人", [
        (rf"参加城镇职工基本养老保险人数{NUM}万人", "num", None),
    ]),
    ("pension_rural_resident_10k", "Urban-rural resident basic pension insurance participants",
     "参加城乡居民基本养老保险人数", "万人", [
        (rf"参加城乡居民基本养老保险人数{NUM}万人", "num", None),
    ]),
    ("medical_insurance_participants_10k", "Basic medical insurance participants", "参加基本医疗保险人数", "万人", [
        (rf"参加基本医疗保险人数(?:\[\d+\])?{NUM}万人", "num", None),
    ]),
    ("unemployment_insurance_participants_10k", "Unemployment insurance participants", "参加失业保险人数", "万人", [
        (rf"参加失业保险人数{NUM}万人", "num", None),
    ]),
    ("minimum_living_allowance_urban_10k", "Urban minimum-living-allowance recipients",
     "享受城市最低生活保障人数", "万人", [
        (rf"共有{NUM}万人享受城市(?:居民)?最低生活保障", "num", None),
    ]),
    ("minimum_living_allowance_rural_10k", "Rural minimum-living-allowance recipients",
     "享受农村最低生活保障人数", "万人", [
        (rf"，{NUM}万人享受农村(?:居民)?最低生活保障", "num", None),
    ]),

    # --------------------------------------------------------------- Education
    ("kindergarten_enrolment_10k", "Pre-school children enrolled", "学前教育在园幼儿", "万人", [
        (rf"学前教育在园幼儿{NUM}万人", "num", None),
    ]),
    ("primary_enrolment_10k", "Primary school pupils enrolled", "小学在校生", "万人", [
        (rf"(?:普通)?小学招生\d[\d,]*(?:\.\d+)?万人，在校生{NUM}万人", "num", None),
    ]),
    ("junior_secondary_enrolment_10k", "Junior secondary students enrolled", "初中在校生", "万人", [
        (rf"初中招生\d[\d,]*(?:\.\d+)?万人，在校生{NUM}万人", "num", None),
    ]),
    ("senior_secondary_enrolment_10k", "Senior secondary students enrolled", "普通高中在校生", "万人", [
        (rf"普通高中招生\d[\d,]*(?:\.\d+)?万人，在校生{NUM}万人", "num", None),
    ]),
    ("higher_education_enrolment_10k", "Undergraduate and junior-college students enrolled",
     "普通、职业本专科在校生", "万人", [
        (rf"(?:普通、职业|普通)本专科(?:\[\d+\])?招生\d[\d,]*(?:\.\d+)?万人，在校生{NUM}万人", "num", None),
    ]),
    ("postgraduate_enrolment_10k", "Postgraduate students enrolled", "在学研究生", "万人", [
        (rf"在学研究生{NUM}万人", "num", None),
    ]),
    ("higher_ed_gross_enrolment_pct", "Gross enrolment ratio, higher education", "高等教育毛入学率", "%", [
        (rf"高等教育毛入学率(?:为)?{NUM}%", "num", None),
    ]),
    ("senior_secondary_gross_enrolment_pct", "Gross enrolment ratio, senior secondary stage",
     "高中阶段毛入学率", "%", [
        (rf"高中阶段毛入学率为{NUM}%", "num", None),
    ]),
    ("rd_expenditure_100m", "R&D expenditure", "研究与试验发展（R&D）经费支出", "亿元", [
        (rf"研究与试验发展（R&D）经费支出{NUM}亿元", "num", None),
    ]),
    ("rd_pct_gdp", "R&D expenditure as a share of GDP", "研发经费与国内生产总值之比", "%", [
        (rf"与国内生产总值之比为{NUM}%", "num", None),
    ]),
    ("patents_granted_10k", "Patents granted, all types", "授予专利权", "万件", [
        (rf"(?:全年)?授予专利权{NUM}万件", "num", None),
        (rf"{ROW}专利授权数{T}{NUM}{T}", "num", "表16/17 专利授权和有效专利情况"),
    ]),
    ("invention_patents_granted_10k", "Invention patents granted", "发明专利授权", "万件", [
        (rf"授予发明专利权{NUM}万件", "num", None),
        (rf"{ROW}(?:其中：)?发明专利授权{T}{NUM}{T}", "num", "表16/17 专利授权和有效专利情况"),
    ]),

    # ------------------------------------------------------------------ Health
    ("health_institutions_10k", "Health-care institutions, year-end", "医疗卫生机构", "万个", [
        (rf"年末全国共有医疗卫生机构{NUM}万个", "num", None),
    ]),
    ("hospitals", "Hospitals, year-end", "医院", "万个", [
        (rf"医疗卫生机构\d+(?:\.\d+)?万个，其中医院{NUM}万个", "num",
         "printed in 万个 (10,000 institutions), not as a raw count"),
    ]),
    ("hospital_beds_10k", "Beds in health-care institutions", "医疗卫生机构床位", "万张", [
        (rf"医疗卫生机构床位{NUM}万张", "num", None),
    ]),
    ("health_personnel_10k", "Health technical personnel", "卫生技术人员", "万人", [
        (rf"卫生技术人员{NUM}万人", "num", None),
    ]),
    ("doctors_10k", "Licensed doctors and assistant doctors", "执业医师和执业助理医师", "万人", [
        (rf"执业医师和执业助理医师{NUM}万人", "num", None),
    ]),
    ("nurses_10k", "Registered nurses", "注册护士", "万人", [
        (rf"注册护士{NUM}万人", "num", None),
    ]),

    # ----------------------------------------------------- Housing / investment
    ("real_estate_investment_100m", "Real-estate development investment", "房地产开发投资", "亿元", [
        (rf"{ROW}(?:房地产开发)?投资额?{T}亿元{T}{NUM}{T}", "num",
         "表8/9 房地产开发和销售主要指标 (2018-2019 print the row as '投资额')"),
    ]),
    ("housing_sales_area_10k_sqm", "Floor space of commercial housing sold",
     "商品房销售面积 / 新建商品房销售面积", "万平方米", [
        (rf"{ROW}(?:新建)?商品房销售面积{T}万平方米{T}{NUM}{T}", "num",
         "表8/9; renamed 新建商品房销售面积 from the 2023 edition"),
    ]),
    ("housing_sales_value_100m", "Value of commercial housing sold", "商品房销售额", "亿元", [
        (rf"{ROW}(?:新建)?商品房销售额{T}亿元{T}{NUM}{T}", "num", None),
        (rf"(?:新建)?商品房销售额{NUM}亿元", "num", None),
    ]),
    ("housing_starts_area_10k_sqm", "Floor space of buildings started", "房屋新开工面积", "万平方米", [
        (rf"{ROW}房屋新开工面积{T}万平方米{T}{NUM}{T}", "num", "表8/9 房地产开发和销售主要指标"),
    ]),
    ("fai_100m", "Fixed-asset investment (excluding rural households)", "固定资产投资（不含农户）", "亿元", [
        (rf"固定资产投资（不含农户）(?:\[\d+\])?{NUM}亿元", "num", None),
    ]),
    ("fai_growth_pct", "Fixed-asset investment growth (excluding rural households)",
     "固定资产投资（不含农户）比上年增长", "%", [
        (rf"固定资产投资（不含农户）(?:\[\d+\])?\d[\d,]*亿元，(?:比上年)?(?:{UP}|{DN}){NUM}%", "signed_last", None),
    ]),
    ("infrastructure_investment_growth_pct", "Infrastructure investment growth", "基础设施投资增长", "%", [
        (rf"基础设施投资(?:\[\d+\])?(?:比上年)?(?:{UP}|{DN}){NUM}%", "signed_last", None),
    ]),

    # --------------------------------------------------------------- Transport
    ("railway_km", "Railways in operation, year-end", "铁路营业里程", "公里", [
        (rf"铁路营业(?:总)?里程(?:达到)?{NUM}万公里", "num", None),
    ]),
    ("high_speed_rail_km", "High-speed railways in operation, year-end", "高速铁路营业里程", "公里", [
        (rf"高速铁路(?:营业)?里程(?:达到)?{NUM}万公里", "num", None),
    ]),
    ("highway_km", "Highways, year-end", "公路里程", "公里", [
        (rf"(?<![速改])公路里程(?:达到)?{NUM}万公里", "num", None),
    ]),
    ("expressway_km", "Expressways, year-end", "高速公路里程", "公里", [
        (rf"高速公路里程(?:达到)?{NUM}万公里", "num", None),
    ]),
    ("urban_rail_km", "Urban rail transit in operation", "城市轨道交通运营里程", "公里", [
        (rf"城市轨道交通运营里程(?:达到)?{NUM}(?:万)?公里", "num", None),
    ]),
    ("civil_vehicles_10k", "Civil motor vehicles owned, year-end", "民用汽车保有量", "万辆", [
        (rf"民用汽车保有量{NUM}万辆", "num", None),
    ]),
    ("private_cars_10k", "Private cars owned, year-end", "私人汽车保有量", "万辆", [
        (rf"私人汽车保有量{NUM}万辆", "num", None),
    ]),
    ("nev_stock_10k", "New-energy vehicles owned, year-end", "新能源汽车保有量", "万辆", [
        (rf"新能源汽车保有量{NUM}万辆", "num", None),
    ]),
    ("nev_output_10k", "New-energy vehicle output", "新能源汽车产量", "万辆", [
        (rf"新能源汽车产量{NUM}万辆", "num", None),
        (rf"{ROW}新能源汽车{T}万辆{T}{NUM}{T}", "num", "表3 规模以上工业主要产品产量"),
    ]),
    ("passenger_volume_10k", "Passengers carried, all modes", "旅客运输总量", "亿人次", [
        (rf"{ROW}旅客运输总量{T}亿人次{T}{NUM}{T}", "num",
         "表5/6; NBS prints 亿人次 (100m trips), not 万人 -- key name kept for the parity schema"),
    ]),
    ("freight_volume_10k_t", "Freight carried, all modes", "货物运输总量", "亿吨", [
        (rf"{ROW}货物运输总量{T}亿吨{T}{NUM}{T}", "num",
         "表4/5; NBS prints 亿吨 (100m tonnes), not 万吨 -- key name kept for the parity schema"),
    ]),
    ("civil_aviation_passengers_10k", "Civil aviation passengers carried", "民航旅客运输量", "亿人次", [
        (rf"{ROW}民航{T}亿人次{T}{NUM}{T}", "num",
         "表5/6 各种运输方式完成旅客运输量; printed in 亿人次"),
    ]),
    ("port_cargo_10k_t", "Port cargo throughput", "港口货物吞吐量", "亿吨", [
        (rf"港口(?:\[\d+\])?完成货物吞吐量{NUM}亿吨", "num",
         "printed in 亿吨 (100m tonnes), not 万吨 -- key name kept for the parity schema"),
    ]),
    ("port_containers_10k_teu", "Port container throughput", "港口集装箱吞吐量", "万标准箱", [
        (rf"港口集装箱吞吐量{NUM}万标准箱", "num", None),
    ]),
    ("express_parcels_100m", "Express delivery parcels handled", "快递业务量", "亿件", [
        (rf"快递业务量{NUM}亿件", "num", None),
    ]),
    ("railway_new_km", "Railway length put into operation during the year", "新建铁路投产里程", "公里", [
        (rf"{ROW}新建铁路投产里程{T}公里{T}{NUM}", "num", "表7/8 固定资产投资新增主要生产与运营能力"),
    ]),
    ("hsr_new_km", "High-speed railway put into operation during the year", "新增高速铁路", "公里", [
        (rf"{ROW}其中：高速铁路(?:\[\d+\])?{T}公里{T}{NUM}", "num", "表7/8 新增生产与运营能力"),
    ]),
    ("expressway_new_km", "Expressway built or rebuilt during the year", "新改建高速公路里程", "公里", [
        (rf"{ROW}新改建高速公路里程{T}公里{T}{NUM}", "num", "表7/8 新增生产与运营能力"),
        (rf"{ROW}其中：高速公路{T}公里{T}{NUM}", "num",
         "2018-2019 print it as a sub-row of 新改建公路里程"),
    ]),
    ("airports_new", "Civil transport airports added during the year", "新增民用运输机场", "个", [
        (rf"{ROW}新增民用运输机场{T}个{T}{NUM}", "num", "表7/8 新增生产与运营能力"),
    ]),
    ("port_berth_new_capacity_10k_t_yr", "Port berth capacity added during the year",
     "港口万吨级码头泊位新增通过能力", "万吨/年", [
        (rf"{ROW}港口万吨级(?:及以上)?码头泊位新增通过能力{T}万吨/年{T}{NUM}", "num", "表7/8 新增生产与运营能力"),
    ]),

    # -------------------------------------------------- Energy and resilience
    ("energy_consumption_10k_tce", "Total energy consumption", "能源消费总量", "亿吨标准煤", [
        (rf"全年能源消费总量(?:\[\d+\])?{NUM}亿吨标准煤", "num",
         "printed in 亿吨标准煤 (100m tonnes of standard coal) -- key name kept for the parity schema"),
    ]),
    ("energy_intensity_change_pct", "Energy consumption per 10,000 yuan of GDP, change",
     "万元国内生产总值能耗", "%", [
        (rf"全国万元国内生产总值能耗(?:\[\d+\])?比上年(?:{UP}|{DN}|(上升)){NUM}%", "signed_last",
         "from the 2023 edition the indicator excludes feedstock use and non-fossil energy "
         "(扣除原料用能和非化石能源消费量后) -- not comparable with 2018-2022"),
    ]),
    ("co2_intensity_change_pct", "CO2 emissions per 10,000 yuan of GDP, change",
     "万元国内生产总值二氧化碳排放", "%", [
        (rf"全国万元国内生产总值二氧化碳排放(?:\[\d+\])?(?:比上年)?(?:{UP}|{DN}|(上升)){NUM}%", "signed_last", None),
        (r"全国万元国内生产总值二氧化碳排放(?:\[\d+\])?与上年持平", "zero",
         "printed as '与上年持平' (unchanged from the previous year)"),
    ]),
    ("coal_share_pct", "Coal share of total energy consumption", "煤炭消费量占能源消费总量比重", "%", [
        (rf"煤炭消费量占能源消费总量(?:的|比重为){NUM}%", "num", None),
    ]),
    ("clean_energy_share_pct", "Clean-energy share of total energy consumption",
     "清洁能源消费量占能源消费总量比重", "%", [
        (rf"清洁能源消费量占能源消费总量(?:的|比重为){NUM}%", "num",
         "coverage widened from 2021: 太阳能发电 added to 天然气、水电、核电、风电"),
    ]),
    ("electricity_generation_100m_kwh", "Electricity generated", "发电量", "亿千瓦时", [
        (rf"{ROW}发电量{T}亿千瓦(?:小)?时{T}{NUM}{T}", "num",
         "表3/4 主要(能源)产品产量; the unit is printed 亿千瓦小时 up to 2020, 亿千瓦时 from 2021"),
    ]),
    ("electricity_consumption_100m_kwh", "Electricity consumed, whole society", "全社会用电量", "亿千瓦时", [
        (rf"全社会用电量{NUM}亿千瓦(?:小)?时", "num", None),
    ]),
    ("wind_capacity_10k_kw", "Grid-connected wind power capacity, year-end", "风电装机容量", "万千瓦", [
        (rf"(?:并网)?风电装机容量{NUM}万千瓦", "num", None),
    ]),
    ("solar_capacity_10k_kw", "Grid-connected solar power capacity, year-end", "太阳能发电装机容量", "万千瓦", [
        (rf"(?:并网)?太阳能发电装机容量{NUM}万千瓦", "num", None),
    ]),
    ("grain_output_10k_t", "Grain output", "粮食产量", "万吨", [
        (rf"全年粮食产量{NUM}万吨", "num", None),
    ]),
    ("crude_oil_output_10k_t", "Crude oil output", "原油产量", "万吨", [
        (rf"{ROW}原油{T}万吨{T}{NUM}{T}-?\d[\d,]*(?:\.\d+)?(?={T}。)", "num",
         "表3/4 主要(能源)产品产量; the output row ENDS after the growth column, which is what "
         "separates it from the 表11/12 import row of the same name"),
    ]),
    ("crude_oil_imports_10k_t", "Crude oil imports, quantity", "原油进口量", "万吨", [
        (rf"{ROW}原油{T}万吨{T}{NUM}{T}-?\d[\d,]*(?:\.\d+)?{T}\d", "num",
         "表11/12 主要商品进口数量、金额; the import row CONTINUES with value columns after the "
         "growth column, which is what separates it from the 表3/4 output row of the same name"),
    ]),
    ("natural_gas_output_100m_m3", "Natural gas output", "天然气产量", "亿立方米", [
        (rf"{ROW}天然气{T}亿立方米{T}{NUM}{T}", "num", "表3/4 主要(能源)产品产量"),
    ]),
    ("water_consumption_100m_m3", "Total water consumption", "总用水量", "亿立方米", [
        (rf"总用水量{NUM}亿立方米", "num", None),
    ]),

    # ------------------------------------------------------- Economy and money
    ("gni_100m", "Gross national income", "国民总收入", "亿元", [
        (rf"国民总收入(?:\[\d+\])?{NUM}亿元", "num", None),
    ]),
    ("retail_sales_100m", "Total retail sales of consumer goods", "社会消费品零售总额", "亿元", [
        (rf"全年社会消费品零售总额(?:\[\d+\])?{NUM}亿元", "num", None),
    ]),
    ("exports_100m", "Goods exports", "货物出口额", "亿元", [
        (rf"{ROW}货物出口额{T}{NUM}{T}", "num", "表9/10 货物进出口总额及其增长速度"),
    ]),
    ("imports_100m", "Goods imports", "货物进口额", "亿元", [
        (rf"{ROW}货物进口额{T}{NUM}{T}", "num", "表9/10 货物进出口总额及其增长速度"),
    ]),
    ("trade_surplus_100m", "Trade surplus in goods", "贸易顺差", "亿元", [
        (rf"(?:货物)?贸易顺差{NUM}亿元", "num", None),
    ]),
    ("fdi_actual_100m", "Foreign direct investment actually used", "实际使用外资", "亿元", [
        (rf"实际使用外(?:商直接投资|资)(?:金额|额)?{NUM}亿元", "num", None),
    ]),
    ("fdi_actual_100m_usd", "Foreign direct investment actually used, US dollars", "实际使用外资（美元）", "亿美元", [
        (rf"实际使用外(?:商直接投资|资)(?:金额|额)?\d[\d,]*亿元，(?:{UP}|{DN})\d[\d,]*(?:\.\d+)?%，"
         rf"折{NUM}亿美元", "num_last", None),
    ]),
    ("m2_100m", "Broad money supply (M2), year-end balance", "广义货币供应量（M2）余额", "万亿元", [
        (rf"年末广义货币供应量（M2）余额{NUM}万亿元", "num",
         "printed in 万亿元 (trillion yuan) -- key name kept for the parity schema"),
    ]),
    ("rmb_loans_100m", "Loans outstanding, all financial institutions (domestic + foreign currency)",
     "各项贷款余额", "亿元", [
        (rf"{ROW}各项贷款{T}{NUM}{T}", "num",
         "表15/16 全部金融机构本外币存贷款余额; this is the 本外币 (all-currency) balance -- the only "
         "亿元 loan balance the communique prints. The RMB-only figure it gives "
         "(对实体经济发放的人民币贷款余额) is a social-financing aggregate in 万亿元"),
    ]),
    ("rmb_deposits_100m", "Deposits outstanding, all financial institutions (domestic + foreign currency)",
     "各项存款余额", "亿元", [
        (rf"{ROW}各项存款{T}{NUM}{T}", "num", "表15/16 全部金融机构本外币存贷款余额; 本外币 (all-currency)"),
    ]),
    ("social_financing_100m", "Aggregate financing to the real economy, year-end STOCK",
     "社会融资规模存量", "万亿元", [
        (rf"年末社会融资规模存量(?:\[\d+\])?{NUM}万亿元", "num",
         "STOCK (存量), not the flow; printed in 万亿元. The annual flow (增量) is landed separately "
         "as social_financing_increment_100m"),
    ]),
    ("social_financing_increment_100m", "Aggregate financing to the real economy, annual FLOW",
     "社会融资规模增量", "万亿元", [
        (rf"全年社会融资规模增量(?:\[\d+\])?{NUM}万亿元", "num", None),
    ]),
    ("fx_reserves_100m_usd", "Official foreign exchange reserves, year-end", "国家外汇储备", "亿美元", [
        (rf"年末国家外汇储备{NUM}亿美元", "num", None),
    ]),
    ("rmb_per_usd", "RMB exchange rate against the US dollar, year-end", "人民币对美元汇率", "元/美元", [
        (rf"年末人民币对美元汇率为{NUM}元", "num", None),
    ]),
    ("tax_revenue_100m", "Tax revenue", "税收收入", "亿元", [
        (rf"税收收入{NUM}亿元", "num", None),
    ]),
    ("government_fund_revenue_100m", "Government fund budget revenue", "全国政府性基金预算收入", "亿元", [
        (rf"全国政府性基金(?:预算)?收入{NUM}亿元", "num", None),
    ]),
    ("land_sale_revenue_100m", "State land-use-right transfer revenue", "国有土地使用权出让收入", "亿元", [
        (rf"国有土地使用权出让收入{NUM}亿元", "num", None),
    ]),
    ("internet_users_10k", "Internet users, year-end", "互联网上网人数", "亿人", [
        (rf"互联网上网人数{NUM}亿人", "num",
         "printed in 亿人 (100m persons) -- key name kept for the parity schema"),
    ]),
    ("mobile_phone_users_10k", "Mobile telephone subscribers, year-end", "移动电话用户", "万户", [
        (rf"(?:其中)?移动电话用户{NUM}万户", "num", None),
    ]),
    ("five_g_base_stations_10k", "5G base stations, year-end", "5G基站", "万个", [
        (rf"5G基站{NUM}万个", "num", None),
    ]),
    ("tourism_domestic_trips_100m", "Domestic tourist trips", "国内出游人次", "亿人次", [
        (rf"全年国内(?:游客|出游)(?:人次)?{NUM}亿人次", "num", None),
    ]),
]


def _decode(b: bytes) -> str:
    try:
        return b.decode("utf8")
    except UnicodeDecodeError:
        return b.decode("gb18030", errors="replace")      # older stats.gov.cn pages


def _plain(b: bytes) -> str:
    """De-tag a stats.gov.cn article and collapse to space-free text.

    The CMS wraps nearly every token in its own element, so the de-tagged string is riddled with
    spaces that are not in the published sentence ('全年 国内生产总值 [2] 1349084 亿元'). Chinese
    prose has no word spaces, so stripping all whitespace restores the printed sentence exactly --
    which is what makes `quote` auditable.
    """
    s = _decode(b)
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\s+", "", s)


def _plain_cells(b: bytes) -> str:
    """Same de-tagging as `_plain`, but the numbered tables keep their structure.

    `</td>` becomes T and `</tr>` becomes 。, so '60周岁及以上|31031|22.0。' stays readable instead of
    collapsing to the unparseable '60周岁及以上3103122.0'. Nothing outside a table is touched, so this
    text is character-identical to `_plain` over the prose; prose patterns behave the same in either.
    """
    s = _decode(b)
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"</t[dh]>", T, s, flags=re.I)
    s = re.sub(r"</tr>", "。", s, flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\s+", "", s)


def _title(b: bytes) -> str:
    m = re.search(r"<title>(.*?)</title>", _decode(b), flags=re.S | re.I)
    return html.unescape(m.group(1)).strip() if m else ""


def _sentence(text: str, start: int, end: int, limit: int = 260) -> str:
    """The published sentence containing [start:end): back to the previous 。 / ： , forward to 。"""
    lo = max((text.rfind(c, 0, start) for c in "。：；、"[:2]), default=-1)
    lo = max(text.rfind("。", 0, start), text.rfind("：", 0, start))
    hi = text.find("。", end)
    q = text[(lo + 1 if lo >= 0 else max(0, start - limit)): (hi + 1 if hi >= 0 else min(len(text), end + limit))]
    return q[-limit:] if len(q) > limit else q


def _table_header(text: str, start: int) -> str | None:
    """The '表N<year>年...' heading row that the row at `start` belongs to (for the audit trail)."""
    heads = [m for m in re.finditer(r"表\d\d?\d{4}年", text[:start])]
    if not heads:
        return None
    lo = heads[-1].start()
    hi = text.find(T, lo)
    return text[lo: hi if 0 <= hi - lo <= 120 else lo + 90]


def _extract(txt: str, tbl: str = "") -> tuple[dict, list]:
    """Extract every field.

    The cell-separated rendering is searched first: it is character-identical to the prose text
    outside tables, so a prose pattern matches the same sentence either way -- but because table
    rows end in 。 there, a prose sentence that happens to follow a table gets its real boundaries
    instead of a quote that swallows the whole table. `txt` stays as the fallback so a pattern that
    spans a table boundary still behaves exactly as it did before.
    """
    got, missing = {}, []
    for key, label_en, label_zh, unit, pats in FIELDS:
        hit = None
        for rx, mode, note in pats:
            m, text = None, txt
            for text in (tbl, txt):
                if not text:
                    continue
                m = re.search(rx, text)
                if m:
                    break
            if not m:
                continue
            groups = [g for g in m.groups() if g is not None]
            if mode == "zero":
                val = 0.0
            elif mode == "none":
                val = None
            elif mode in ("signed_gdp", "signed2"):
                val = _signed(groups[0], float(groups[1].replace(",", "")))
            elif mode == "signed_last":
                val = _signed(groups[-2], float(groups[-1].replace(",", "")))
            elif mode == "num_last":
                val = float(groups[-1].replace(",", ""))
            else:
                val = float(groups[0].replace(",", ""))
            hit = {"label": label_en, "label_zh": label_zh, "unit": unit, "value": val,
                   "quote": _sentence(text, m.start(), m.end())}
            if T in hit["quote"]:                       # the value came out of a numbered table
                head = _table_header(text, m.start())
                if head:
                    hit["table"] = head
                hit["from"] = "table row (cells separated by ❘)"
            if note:
                hit["note"] = note
            break
        if hit is None:
            missing.append(key)
        else:
            got[key] = hit
    return got, missing


def _reconcile(got: dict) -> list:
    """Internal consistency checks on the numbers a single communique prints (brief rule 2)."""
    out = []

    def v(k):
        f = got.get(k)
        return f["value"] if f and f["value"] is not None else None

    m, w, tot = v("pop_male_10k"), v("pop_female_10k"), v("pop_yearend_10k")
    if None not in (m, w, tot):
        out.append(f"male+female={m + w:g} vs 年末全国人口={tot:g} -> "
                   f"{'MATCH' if abs(m + w - tot) < 1 else 'MISMATCH'}")
    a60, a65 = v("pop_60plus_10k"), v("pop_65plus_10k")
    if None not in (a60, a65):
        out.append(f"60+={a60:g} >= 65+={a65:g} -> {'OK' if a60 >= a65 else 'MISMATCH'}")
    coal, clean = v("coal_share_pct"), v("clean_energy_share_pct")
    if None not in (coal, clean):
        out.append(f"coal {coal:g}% + clean {clean:g}% = {coal + clean:g}% of total energy "
                   f"(the remainder is oil and other non-clean fuels) -> "
                   f"{'OK' if 0 < coal + clean < 100 else 'MISMATCH'}")
    return out


def _verify(got: dict, txt: str, tbl: str) -> list:
    """Re-find every quote in the page text and check the stored number is inside its own quote.

    This is what makes each value auditable: `quote` must be a contiguous substring of the published
    page (so it was never assembled from fragments), and the digits of `value` must appear in it.
    """
    bad = []
    for key, f in got.items():
        q = f["quote"]
        if q not in txt and q not in tbl:
            bad.append(f"{key}: quote not found verbatim in the page")
            continue
        v = f["value"]
        if v is None or v == 0:      # "与上年持平" -- the quote prints no digit
            continue
        digits = ("%f" % abs(v)).rstrip("0").rstrip(".")     # never scientific notation
        if digits and digits not in q.replace(",", ""):
            bad.append(f"{key}: value {v} not re-findable in its own quote")
    return bad


def main():
    print(f"  cn_communique: index {INDEX}")
    notes, years, listing = [], {}, {}
    try:
        idx = _decode(fetch(INDEX, headers=HDRS))
    except Exception as e:                                                     # noqa: BLE001
        msg = (f"NBS annual communique index {INDEX} unreachable ({str(e)[:120]}); "
               "no communique year could be landed. Recorded in docs/cn/SOURCES_MACRO.md NOT AVAILABLE.")
        print("  " + msg)
        save_raw("cn_communique", {"index_url": INDEX, "years_listed": {}, "years": {}},
                 sources=[src("NBS annual Statistical Communique index", INDEX,
                              "National Bureau of Statistics of China", retrieved=now_sgt())],
                 notes=[msg])
        ckpt_mark("cn_communique", ok=False, rows=0, note="index unreachable")
        return

    for href, yr in re.findall(r'href="([^"]+)"[^>]*>\s*(\d{4})\s*年', idx):
        url = href if href.startswith("http") else HOST + href
        listing.setdefault(yr, url)
    print(f"  cn_communique: index lists {len(listing)} years: {', '.join(sorted(listing, reverse=True))}")
    if not listing:
        notes.append(f"Index {INDEX} fetched but no yearly links matched the listing pattern.")

    for yr in sorted(listing, reverse=True):
        url = listing[yr]
        try:
            b = fetch(url, headers=HDRS)
        except Exception as e:                                                 # noqa: BLE001
            notes.append(f"{yr}: article {url} unreachable ({str(e)[:90]}) -- year skipped.")
            print(f"    {yr}  FETCH FAILED")
            continue
        txt, tbl = _plain(b), _plain_cells(b)
        got, missing = _extract(txt, tbl)
        bad = _verify(got, txt, tbl)
        checks = _reconcile(got)
        pub = re.search(r"/t(\d{4})(\d{2})(\d{2})_", url)
        years[yr] = {"source_url": url, "title": _title(b),
                     "published": "-".join(pub.groups()) if pub else None,
                     "chars": len(txt), "verified": len(got) - len(bad), "checks": checks,
                     "fields": got, "not_found": missing}
        print(f"    {yr}  found {len(got):3d}/{len(FIELDS)}  not found {len(missing):3d}"
              f"  verified {len(got) - len(bad)}/{len(got)}  checks: {'; '.join(checks) or 'n/a'}")
        notes.append(f"{yr}: reconciliation -> {'; '.join(checks) if checks else 'nothing to check'}.")
        if bad:
            years[yr]["verify_failures"] = bad
            notes.append(f"{yr}: VERIFICATION FAILED -> {'; '.join(bad)}.")
        if missing:
            notes.append(f"{yr}: not printed in that communique -> {', '.join(missing)}.")

    # 2013-2017: the listing above reaches 2018 only. Probe the documented alternatives once per run
    # and record the outcome rather than guessing at article ids.
    older = []
    for u in OLDER_PROBES:
        try:
            ob = fetch(u, headers=HDRS, retries=1, timeout=25, verbose=False)
            hits = sorted(set(re.findall(r"(\d{4})年国民经济和社会发展统计公报", _decode(ob))))
            pre = [h for h in hits if h < "2018"]
            older.append(f"{u} -> HTTP ok ({len(ob)} bytes), pre-2018 communiques linked: "
                         f"{', '.join(pre) if pre else 'none'}")
        except Exception as e:                                                 # noqa: BLE001
            older.append(f"{u} -> unreachable ({str(e)[:70]})")
    notes.append("Pre-2018 communiques (2013-2017) are NOT AVAILABLE from this network: the NBS "
                 "listing " + INDEX + " reaches 2018 and carries no pagination, and the legacy "
                 "/tjsj/ paths are gone. Probes this run: " + " | ".join(older))

    for yr in YEARS_REQUIRED:
        if yr not in years:
            notes.append(f"REQUIRED YEAR MISSING: {yr} not landed.")
    notes.insert(0, "Every value is regex-extracted from the published communique text and carries "
                    "`quote`, the exact sentence it came from (whitespace inserted by the CMS's "
                    "per-token markup is stripped, which restores the printed Chinese sentence).")
    notes.insert(1, "Units are NBS units as printed: 万人 = 10,000 persons, 亿元 = 100 million yuan, "
                    "元 = yuan, % and ‰ as printed. No unit conversion, no derivation.")
    notes.insert(2, "Where the parity-schema key name implies a different unit from the one NBS "
                    "prints (port_cargo_10k_t is printed 亿吨, m2_100m 万亿元, social_financing_100m "
                    "万亿元, passenger_volume_10k 亿人次, freight_volume_10k_t 亿吨, "
                    "civil_aviation_passengers_10k 亿人次, energy_consumption_10k_tce 亿吨标准煤, "
                    "internet_users_10k 亿人, hospitals 万个), the PRINTED unit is what the `unit` "
                    "field carries and the field also carries a `note`. Read `unit`, not the key.")
    notes.insert(3, "Values that come out of a numbered table carry `from` and `table` (the 表N "
                    "heading) and their `quote` is the table ROW, cells separated by ❘.")
    notes.append("2020 edition: population, births, deaths and the natural growth rate were not "
                 "printed (deferred to the 7th National Population Census, taken 1 Nov 2020), and "
                 "urbanisation was given only as '年末常住人口城镇化率超过60%' -- kept as a quote "
                 "with a null value rather than read as 60.0%.")

    rows = sum(len(y["fields"]) for y in years.values())
    save_raw("cn_communique", {"index_url": INDEX, "years_listed": listing, "years": years},
             sources=[src("NBS annual Statistical Communique index (年度统计公报)", INDEX,
                          "National Bureau of Statistics of China", retrieved=now_sgt(), method="html")]
                     + [src(f"{yr} 年国民经济和社会发展统计公报", years[yr]["source_url"],
                            "National Bureau of Statistics of China", retrieved=now_sgt(),
                            method="text", note="regex extraction; each field keeps its source sentence")
                        for yr in sorted(years, reverse=True)],
             notes=notes)
    print(f"  cn_communique: {len(years)} years, {rows} field-values "
          f"(required {', '.join(YEARS_REQUIRED)}: "
          f"{', '.join(y + ('=ok' if y in years else '=MISSING') for y in YEARS_REQUIRED)})")
    ckpt_mark("cn_communique", ok=all(y in years for y in YEARS_REQUIRED), rows=rows,
              note=f"{len(years)} years")


if __name__ == "__main__":
    main()
