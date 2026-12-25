"""The world lane's one table of facts about itself: which countries, which measures, which public yardsticks.

Everything the site says about a country is derived from this file plus the numbers, never typed in per country:
  COUNTRIES  the 30 countries (22 the Trading Cockpit follows + 8 from the old Peers tabs)
  WDI / WGI  World Bank indicator codes, by our short key
  LIVE       TradingView economics series, by our short key
  METRICS    what each measure is called, its unit, which question it answers, and where its public yardstick sits
  QUESTIONS  the six questions every country page answers, in order
"""

# id, ISO3, ISO2 (TradingView), flag, name, short name, region, Cockpit market name (None = not in the Cockpit), currency
_C = [
    ("us", "USA", "US", "🇺🇸", "United States", "US", "Americas", "US", "US$"),
    ("cn", "CHN", "CN", "🇨🇳", "China", "China", "Asia-Pacific", "China", "CN¥"),
    ("de", "DEU", "DE", "🇩🇪", "Germany", "Germany", "Europe", "Germany", "€"),
    ("jp", "JPN", "JP", "🇯🇵", "Japan", "Japan", "Asia-Pacific", "Japan", "¥"),
    ("gb", "GBR", "GB", "🇬🇧", "United Kingdom", "UK", "Europe", "UK", "£"),
    ("in", "IND", "IN", "🇮🇳", "India", "India", "Asia-Pacific", "India", "₹"),
    ("fr", "FRA", "FR", "🇫🇷", "France", "France", "Europe", "France", "€"),
    ("it", "ITA", "IT", "🇮🇹", "Italy", "Italy", "Europe", "Italy", "€"),
    ("ru", "RUS", "RU", "🇷🇺", "Russia", "Russia", "Europe", None, "₽"),
    ("ca", "CAN", "CA", "🇨🇦", "Canada", "Canada", "Americas", "Canada", "C$"),
    ("br", "BRA", "BR", "🇧🇷", "Brazil", "Brazil", "Americas", None, "R$"),
    ("es", "ESP", "ES", "🇪🇸", "Spain", "Spain", "Europe", "Spain", "€"),
    ("kr", "KOR", "KR", "🇰🇷", "South Korea", "S. Korea", "Asia-Pacific", "Korea", "₩"),
    ("au", "AUS", "AU", "🇦🇺", "Australia", "Australia", "Asia-Pacific", "Australia", "A$"),
    ("id", "IDN", "ID", "🇮🇩", "Indonesia", "Indonesia", "Asia-Pacific", None, "Rp"),
    ("nl", "NLD", "NL", "🇳🇱", "Netherlands", "Netherlands", "Europe", "Netherlands", "€"),
    ("ch", "CHE", "CH", "🇨🇭", "Switzerland", "Switzerland", "Europe", "Switzerland", "CHF"),
    ("pl", "POL", "PL", "🇵🇱", "Poland", "Poland", "Europe", "Poland", "zł"),
    ("tw", "TWN", "TW", "🇹🇼", "Taiwan", "Taiwan", "Asia-Pacific", "Taiwan", "NT$"),
    ("ie", "IRL", "IE", "🇮🇪", "Ireland", "Ireland", "Europe", None, "€"),
    ("se", "SWE", "SE", "🇸🇪", "Sweden", "Sweden", "Europe", "Sweden", "SEK"),
    ("il", "ISR", "IL", "🇮🇱", "Israel", "Israel", "Middle East", None, "₪"),
    ("sg", "SGP", "SG", "🇸🇬", "Singapore", "Singapore", "Asia-Pacific", "Singapore", "S$"),
    ("ae", "ARE", "AE", "🇦🇪", "United Arab Emirates", "UAE", "Middle East", None, "AED"),
    ("no", "NOR", "NO", "🇳🇴", "Norway", "Norway", "Europe", "Norway", "NOK"),
    ("vn", "VNM", "VN", "🇻🇳", "Vietnam", "Vietnam", "Asia-Pacific", None, "₫"),
    ("dk", "DNK", "DK", "🇩🇰", "Denmark", "Denmark", "Europe", "Denmark", "DKK"),
    ("hk", "HKG", "HK", "🇭🇰", "Hong Kong", "Hong Kong", "Asia-Pacific", "Hong Kong", "HK$"),
    ("fi", "FIN", "FI", "🇫🇮", "Finland", "Finland", "Europe", "Finland", "€"),
    ("nz", "NZL", "NZ", "🇳🇿", "New Zealand", "New Zealand", "Asia-Pacific", None, "NZ$"),
]
COUNTRIES = [dict(zip(("id", "iso3", "iso2", "flag", "name", "short", "region", "cockpit", "ccy"), c)) for c in _C]
BY_ID = {c["id"]: c for c in COUNTRIES}
ISO3 = {c["iso3"]: c["id"] for c in COUNTRIES}
EURO = {"de", "fr", "it", "es", "nl", "ie", "fi"}          # their policy rate is the ECB's

# World Bank, World Development Indicators (CC BY 4.0), read through the Bank's Data360 service.
# short key -> (code, lowest plausible value, highest plausible value). A value outside the band is dropped, never shown.
WDI = {
    "gdppc": ("NY_GDP_PCAP_PP_CD", 500, 400000), "gdppc_usd": ("NY_GDP_PCAP_CD", 200, 300000),
    "growth_pc": ("NY_GDP_PCAP_KD_ZG", -30, 40), "growth_y": ("NY_GDP_MKTP_KD_ZG", -30, 40),
    "cpi_y": ("FP_CPI_TOTL_ZG", -10, 100), "gdp_usd": ("NY_GDP_MKTP_CD", 1e10, 1e14),
    "output_worker": ("SL_GDP_PCAP_EM_KD", 1000, 500000),
    "agri": ("NV_AGR_TOTL_ZS", 0, 60), "industry": ("NV_IND_TOTL_ZS", 0, 80), "manuf": ("NV_IND_MANF_ZS", 0, 60),
    "services": ("NV_SRV_TOTL_ZS", 5, 100), "cons": ("NE_CON_PRVT_ZS", 5, 100), "gov": ("NE_CON_GOVT_ZS", 2, 50),
    "invest": ("NE_GDI_TOTL_ZS", 5, 70), "exports": ("NE_EXP_GNFS_ZS", 2, 400), "imports": ("NE_IMP_GNFS_ZS", 2, 400),
    "trade": ("NE_TRD_GNFS_ZS", 5, 600), "ca_y": ("BN_CAB_XOKA_GD_ZS", -40, 50), "reserves": ("FI_RES_TOTL_MO", 0, 60),
    "fuel_x": ("TX_VAL_FUEL_ZS_UN", 0, 100), "fuel_m": ("TM_VAL_FUEL_ZS_UN", 0, 100),
    "goods_x": ("TX_VAL_MRCH_CD_WT", 1e8, 1e13), "goods_m": ("TM_VAL_MRCH_CD_WT", 1e8, 1e13),
    "interest": ("GC_XPN_INTP_RV_ZS", 0, 60), "revenue": ("GC_REV_XGRT_GD_ZS", 3, 70),
    "pop": ("SP_POP_TOTL", 1e6, 2e9), "young": ("SP_POP_0014_TO_ZS", 2, 60), "working": ("SP_POP_1564_TO_ZS", 40, 90),
    "age65": ("SP_POP_65UP_TO_ZS", 0.5, 45), "tfr": ("SP_DYN_TFRT_IN", 0.4, 8), "life": ("SP_DYN_LE00_IN", 40, 95),
    "migr": ("SM_POP_NETM", -1e7, 1e7), "gini": ("SI_POV_GINI", 15, 70), "health": ("SH_XPD_CHEX_GD_ZS", 0.5, 30),
    "edu": ("SE_XPD_TOTL_GD_ZS", 0.5, 15), "military": ("MS_MIL_XPND_GD_ZS", 0, 40), "rnd": ("GB_XPD_RSDV_GD_ZS", 0.02, 10),
    "hitech": ("TX_VAL_TECH_MF_ZS", 0, 100), "energy": ("EG_IMP_CONS_ZS", -900, 400), "power": ("EG_USE_ELEC_KH_PC", 100, 60000),
    "co2": ("EN_GHG_CO2_PC_CE_AR5", 0.1, 80),
}
# World Bank, Worldwide Governance Indicators: the published 0-100 score, higher = better governed.
WGI = {"law": "GOV_WGI_RL", "stable": "GOV_WGI_PV"}

# TradingView economics series. short key -> (suffix, low, high): the same series and sanity bands as the
# Trading Cockpit's Macro tab, so both sites print the same number.
LIVE = {
    "gdp": ("GDP", 1e10, 1e14), "growth": ("GDPYY", -25, 25), "cpi": ("IRYY", -5, 60), "policy": ("INTR", -2, 60),
    "unemp": ("UR", 0, 40), "debt": ("GDG", 0, 400), "budget": ("GBP", -25, 25), "ca": ("CAG", -30, 40),
    "hh_debt": ("HDG", 0, 250),
}
COCKPIT_KEY = {"gdp": "gdp_usd", "growth": "gdp_yy", "cpi": "cpi_yy", "policy": "policy", "unemp": "unemp",
               "debt": "govt_debt_gdp", "budget": "budget_gdp", "ca": "ca_gdp", "hh_debt": "hh_debt_gdp",
               "y10": "c_10Y", "y2": "c_02Y"}

EU_RULE = {"name": "EU treaty limits (Council of the EU)", "url": "https://www.consilium.europa.eu/en/policies/excessive-deficit-procedure/"}
EU_MIP = {"name": "EU imbalance scoreboard (Eurostat)", "url": "https://ec.europa.eu/eurostat/web/macroeconomic-imbalances-procedure/information-data"}
EU_FERT = {"name": "Eurostat, fertility statistics", "url": "https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Fertility_statistics"}
WHO_AGE = {"name": "WHO Western Pacific, ageing", "url": "https://www.who.int/westernpacific/newsroom/commentaries/detail/preparing-for-population-ageing-in-the-western-pacific-region"}
EU_RND = {"name": "Eurostat, R&D expenditure", "url": "https://ec.europa.eu/eurostat/statistics-explained/index.php?title=R%26D_expenditure"}
NATO = {"name": "NATO, The Hague Summit Declaration (2025)", "url": "https://www.nato.int/cps/en/natohq/official_texts_236705.htm"}
ECB_2 = {"name": "ECB monetary policy strategy", "url": "https://www.ecb.europa.eu/mopo/strategy/html/index.en.html"}

# The six questions, in page order. `lead` is the measure that answers it; `chart` is what the country page draws.
QUESTIONS = [
    {"k": "income", "q": "Are people getting richer?", "s": "Income", "lead": "gdppc", "more": ["catchup", "growth", "output_worker"],
     "pic": ["gdppc", "catchup"], "home": "catchup"},
    {"k": "money", "q": "Is money cheap or dear?", "s": "Money", "lead": "cpi", "more": ["policy", "y10", "real10"],
     "pic": ["cpi", "y10"], "home": "cpi"},
    {"k": "state", "q": "Can the state pay its way?", "s": "State", "lead": "debt", "more": ["budget", "drift", "interest"],
     "pic": ["debt", "budget"], "home": "budget"},
    {"k": "world", "q": "Does it earn its way in the world?", "s": "Trade", "lead": "ca", "more": ["trade", "fuelnet", "reserves"],
     "pic": ["fuelnet", "ca"], "home": "ca"},
    {"k": "people", "q": "Will there be enough workers?", "s": "People", "lead": "tfr", "more": ["age65", "support", "migr1000"],
     "pic": ["age65", "tfr"], "home": "tfr"},
    {"k": "staying", "q": "What keeps it going?", "s": "Staying power", "lead": "rnd", "more": ["law", "energy", "hitech"],
     "pic": ["law", "rnd"], "home": "energy"},
]

# One row per measure shown. u = unit suffix · d = decimals · up = which way is good (1 up, -1 down, 0 neither)
# marks = public yardsticks drawn as ticks · why = plain words, short enough for two lines on a card · how = the sum behind a
# number worked out here (shown in the guide and under "What these mean") · src = where it comes from
M = dict
METRICS = {
    "gdp": M(s="Economy", l="Size of the economy (GDP)", u="tn", pre="$", d=2, up=0, q="income", src="tv", why="Total output in US dollars at market rates."),
    "pop": M(s="People", l="Population", u="m", d=1, up=0, q="people", src="wdi"),
    "gdppc": M(s="GDP / head", l="GDP per head, price-adjusted", u="k", pre="$", d=0, up=1, q="income", src="wdi",
               why="Output per person in international dollars, so a haircut costs the same everywhere. The fairest single gauge of living standards."),
    "gdppc_usd": M(s="GDP / head, US$", l="GDP per head at market rates", u="k", pre="$", d=0, up=1, q="income", src="wdi",
                   why="Output per person at today's exchange rates: what it buys abroad, not at home."),
    "catchup": M(s="10-yr gain", l="Growth in GDP per head, 10-year average", u="%", d=1, sign=1, up=1, q="income", src="wdi",
                 why="Real growth per person. Poorer and faster than the US is catching up; richer and slower is slipping.", how="compound average of the last ten yearly rates"),
    "growth": M(s="Growth", l="Economic growth now, on a year ago", u="%", d=1, sign=1, up=1, q="income", src="tv", why="Latest quarter's real GDP against the same quarter a year earlier."),
    "output_worker": M(s="Output / worker", l="Output per worker, price-adjusted", u="k", pre="$", d=0, up=1, q="income", src="wdi",
                       why="What one worker produces in a year. Lasting pay rises come from here."),
    "cpi": M(s="Inflation", l="Inflation now", u="%", d=1, up=-1, q="money", src="tv", marks=[{"v": 2, "t": "2% target"}], ref=ECB_2,
             why="How fast prices rise. Most big central banks aim for 2%; India, Brazil, Russia and Vietnam accept more."),
    "policy": M(s="Policy rate", l="Central-bank rate", u="%", d=2, up=0, q="money", src="tv", why="The rate the central bank sets; short loans follow it."),
    "y10": M(s="10Y yield", l="10-year government yield", u="%", d=2, up=0, q="money", src="tv", why="What the state pays to borrow for ten years; every other loan is priced off it."),
    "real10": M(s="Real 10Y", l="10-year yield after inflation", u="%", d=1, sign=1, up=0, q="money", src="tv", marks=[{"v": 0, "t": "zero"}],
                why="Below zero, lenders lose buying power and debts melt; well above it, money is dear.", how="10-year yield − inflation"),
    "unemp": M(s="Jobless", l="Unemployment", u="%", d=1, up=-1, q="income", src="tv", marks=[{"v": 10, "t": "EU alert 10%"}], ref=EU_MIP,
               why="People looking for work who cannot find it, share of the workforce."),
    "debt": M(s="Govt debt", l="Government debt, share of GDP", u="%", d=0, up=-1, q="state", src="tv", marks=[{"v": 60, "t": "EU limit 60%"}], ref=EU_RULE,
              why="What the state owes against one year of national output."),
    "budget": M(s="Budget", l="Budget balance, share of GDP", u="%", d=1, sign=1, up=1, q="state", src="tv", marks=[{"v": -3, "t": "EU limit −3%"}], ref=EU_RULE,
                why="Below zero, the state spends more than it takes in and must borrow the gap."),
    "drift": M(s="Debt drift", l="Where debt is heading, points of GDP a year", u=" pt", d=1, sign=1, up=-1, q="state", src="calc", marks=[{"v": 0, "t": "steady"}],
               why="Budget gap less what growth and inflation wear away. Above zero, debt outruns the economy.", how="budget gap − debt × g ÷ (1 + g), where g = growth + inflation"),
    "room": M(s="Growth − yield", l="Nominal growth less the 10-year yield", u=" pt", d=1, sign=1, up=1, q="state", src="calc", marks=[{"v": 0, "t": "tipping point"}],
              why="While the economy grows faster than the state's borrowing cost, old debt shrinks on its own. Below zero it snowballs.",
              how="growth + inflation − 10-year yield"),
    "interest": M(s="Interest bill", l="Interest, share of government revenue", u="%", d=0, up=-1, q="state", src="wdi", why="How much of each tax dollar goes on old debt (central government)."),
    "ca": M(s="Current acct", l="Current account, share of GDP", u="%", d=1, sign=1, up=1, q="world", src="tv", marks=[{"v": -4, "t": "EU alert −4%"}, {"v": 6, "t": "EU alert +6%"}], ref=EU_MIP,
            why="What the country earns from the world less what it pays. Below zero it lives on foreign money."),
    "trade": M(s="Trade", l="Exports plus imports, share of GDP", u="%", d=0, up=0, q="world", src="wdi", why="How exposed the economy is to other people's demand and tariffs."),
    "fuelnet": M(s="Net fuel trade", l="Fuel exports less imports, share of GDP", u="%", d=1, sign=1, up=1, q="world", src="calc", marks=[{"v": 0, "t": "balance"}],
                 why="Above zero, dear oil and gas is a pay rise for the country; below zero, it is a tax.", how="fuel sold abroad − fuel bought abroad, ÷ GDP"),
    "reserves": M(s="Reserves", l="Foreign reserves, months of imports", u=" mo", d=1, up=1, q="world", src="wdi", marks=[{"v": 3, "t": "3 months"}],
                  why="A rule of thumb asks for three months. Countries whose own money is widely held (US, euro area, UK) need far less."),
    "tfr": M(s="Births / woman", l="Births per woman", u="", d=2, up=1, q="people", src="wdi", marks=[{"v": 2.1, "t": "2.1 keeps size"}], ref=EU_FERT,
             why="About 2.1 keeps a population level without migration."),
    "age65": M(s="Aged 65+", l="People aged 65 and over", u="%", d=0, up=-1, q="people", src="wdi", marks=[{"v": 14, "t": "aged 14%"}, {"v": 20, "t": "super-aged 20%"}], ref=WHO_AGE,
               why="Above 14% a society is called aged; above 20%, super-aged."),
    "support": M(s="Workers / 65+", l="Working-age people for each person 65+", u="", d=1, up=1, q="people", src="calc", why="How many people of working age stand behind each pensioner.", how="people aged 15–64 ÷ people aged 65 and over"),
    "migr1000": M(s="Net migration", l="Net migration per 1,000 people, 10-year average", u="", d=1, sign=1, up=0, q="people", src="wdi", marks=[{"v": 0, "t": "zero"}], why="Arrivals less departures: the only quick fix for missing births.",
                  how="averaged over ten years, because one refugee year would swamp it"),
    "life": M(s="Life span", l="Life expectancy at birth", u=" yr", d=1, up=1, q="people", src="wdi", why="How long a baby born today would live at today's death rates."),
    "gini": M(s="Inequality", l="Income inequality (Gini, 0–100)", u="", d=0, up=-1, q="people", src="wdi", why="0 means everyone earns the same; 100 means one person earns it all."),
    "rnd": M(s="R&D", l="Research spending, share of GDP", u="%", d=1, up=1, q="staying", src="wdi", marks=[{"v": 3, "t": "EU aim 3%"}], ref=EU_RND, why="Tomorrow's products are paid for here."),
    "hitech": M(s="High-tech exports", l="High-tech share of factory exports", u="%", d=0, up=1, q="staying", src="wdi",
                why="Goods that take heavy research: aircraft, computers, medicines, instruments."),
    "energy": M(s="Energy imports", l="Energy bought abroad, share of use", u="%", d=0, up=-1, q="staying", src="wdi", marks=[{"v": 0, "t": "self-sufficient"}],
                why="Below zero the country sells more energy than it uses. Near 100% every barrel and cargo is somebody else's decision."),
    "law": M(s="Rule of law", l="Rule of law, score out of 100", u="", d=0, up=1, q="staying", src="wgi", why="The World Bank's reading of contracts, courts, police and property rights."),
    "stable": M(s="Stability", l="Political stability, score out of 100", u="", d=0, up=1, q="staying", src="wgi", why="The World Bank's reading of how unlikely unrest and violence are."),
    "manuf": M(s="Factories", l="Manufacturing, share of GDP", u="%", d=0, up=0, q="world", src="wdi", why="What factories add to national output."),
    "military": M(s="Defence", l="Military spending, share of GDP", u="%", d=1, up=0, q="staying", src="wdi", marks=[{"v": 3.5, "t": "NATO aim 3.5%"}], ref=NATO,
                  why="What the country spends on its armed forces. NATO members agreed in 2025 to reach at least 3.5% by 2035 for core defence."),
    "hh_debt": M(s="Household debt", l="Household debt, share of GDP", u="%", d=0, up=-1, q="money", src="tv", why="What families owe against one year of national output."),
}

# Where a plain reading of a number would mislead, the page says why, next to the number, and the measure is left out of
# that country's pressure points. Every entry needs a public source.
CAVEATS = {
    ("sg", "debt"): {"t": "Borrowed to invest, not to spend: by law almost all of this debt cannot pay for spending, and the money raised is invested.",
                     "src": "Ministry of Finance", "url": "https://www.mof.gov.sg/policies/reserves/our-assets-and-liabilities/"},
    ("ie", "gdppc"): {"t": "Flattered by profits that foreign companies book in Ireland; the statistics office publishes modified GNI for this reason.",
                      "src": "Central Statistics Office", "url": "https://www.cso.ie/en/interactivezone/statisticsexplained/nationalaccountsexplained/modifiedgni/"},
    ("sg", "energy"): {"t": "Over 100% because ships and planes refuel here: the fuel counts as imported but not as used.", "src": "World Bank", "url": "https://data.worldbank.org/indicator/EG.IMP.CONS.ZS"},
    ("hk", "energy"): {"t": "Over 100% because ships and planes refuel here: the fuel counts as imported but not as used.", "src": "World Bank", "url": "https://data.worldbank.org/indicator/EG.IMP.CONS.ZS"},
    ("tw", "catchup"): {"t": "Whole-economy growth, because no per-head series is on file; the population is shrinking slightly, so the per-head figure would be a touch higher.",
                        "src": "TradingView economics series", "url": "https://www.tradingview.com/symbols/ECONOMICS-TWGDPYY/"},
    ("cn", "debt"): {"t": "A wide count that adds borrowing by local-government companies. Bonds on the state's own books come to about {cn_debt}% of GDP.",
                     "src": "China's balance sheet on this site", "url": "#cn/balance"},
    ("cn", "budget"): {"t": "A wider count than the headline deficit the legislature votes, which was about {cn_deficit}% of GDP.", "src": "China's fiscal accounts on this site", "url": "#cn/pnl"},
    ("tw", "gdppc"): {"t": "IMF forecast for 2026 as reported by the press; the World Bank does not cover Taiwan, so this is not on the same footing as the others.",
                      "src": "Liberty Times, 7 Dec 2026", "url": "https://ec.ltn.com.tw/article/breakingnews/5665240"},
}
# Measures a caveat takes out of the strengths / pressure lists (the number itself still shows, with its note).
# A product of two series that are counted on different bases for this country, so it is not shown at all.
DROP = {("ae", "fuelnet"): "the fuel share leaves out re-exports and the export total includes them"}
# order of the "crossed a line" list: what moves markets first
MOVE_ORDER = ["room", "budget", "debt", "ca", "cpi", "growth", "tfr", "age65"]
MUTED = {("sg", "debt"), ("sg", "drift"), ("ie", "gdppc"), ("tw", "gdppc")}
