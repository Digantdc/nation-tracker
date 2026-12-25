# Lane W (world): the 30-country pages, source by source

The list of record is `pipeline/world/spec.py`; this page was written from it. `<CC>` is the two-letter country code. The euro
members' policy rate is the European Central Bank's (`ECONOMICS:EUINTR`).

- **World Bank, World Development Indicators (WDI)** and **Worldwide Governance Indicators (WGI)**: CC BY 4.0, read through the Bank's
  Data360 service by `pipeline/world/sources/wdi.py`. Yearly.
- **TradingView economics and yields**: read by `pipeline/world/sources/live.py`, several reads at a time, keeping the newest-dated answer.
  The 10-year yields of the 22 markets the Trading Cockpit follows come from its nightly file, which has bad prints removed.
- **Taiwan** is not in WDI. Its figures are the island's own, read by hand, each with its page, in `pipeline/world/curated_tw.json`.
- A value outside the plausible band in `spec.py` is dropped, never shown. A measure that misleads for one country (`MUTED`) shows its
  number with the reason and carries no verdict.
- The last column is the line drawn on the page, with the body that publishes it. "3 months" of reserves is a rule of thumb.

| Measure | Question it helps answer | Series | Public line |
|---|---|---|---|
| Size of the economy (GDP) | Are people getting richer? | TradingView `ECONOMICS:<CC>GDP` | – |
| Population | Will there be enough workers? | World Bank WDI `SP_POP_TOTL` | – |
| GDP per head, price-adjusted | Are people getting richer? | World Bank WDI `NY_GDP_PCAP_PP_CD` | – |
| GDP per head at market rates | Are people getting richer? | World Bank WDI `NY_GDP_PCAP_CD` | – |
| Growth in GDP per head, 10-year average | Are people getting richer? | from `NY_GDP_PCAP_KD_ZG` (compound average of the last ten yearly rates) | – |
| Economic growth now, on a year ago | Are people getting richer? | TradingView `ECONOMICS:<CC>GDPYY` | – |
| Output per worker, price-adjusted | Are people getting richer? | World Bank WDI `SL_GDP_PCAP_EM_KD` | – |
| Inflation now | Is money cheap or dear? | TradingView `ECONOMICS:<CC>IRYY` | 2% target · [ECB monetary policy strategy](https://www.ecb.europa.eu/mopo/strategy/html/index.en.html) |
| Central-bank rate | Is money cheap or dear? | TradingView `ECONOMICS:<CC>INTR` | – |
| 10-year government yield | Is money cheap or dear? | TradingView `TVC:<CC>10Y` | – |
| 10-year yield after inflation | Is money cheap or dear? | from `TVC:<CC>10Y`, `<CC>IRYY` (10-year yield − inflation) | zero |
| Unemployment | Are people getting richer? | TradingView `ECONOMICS:<CC>UR` | EU alert 10% · [EU imbalance scoreboard (Eurostat)](https://ec.europa.eu/eurostat/web/macroeconomic-imbalances-procedure/information-data) |
| Government debt, share of GDP | Can the state pay its way? | TradingView `ECONOMICS:<CC>GDG` | EU limit 60% · [EU treaty limits (Council of the EU)](https://www.consilium.europa.eu/en/policies/excessive-deficit-procedure/) |
| Budget balance, share of GDP | Can the state pay its way? | TradingView `ECONOMICS:<CC>GBP` | EU limit −3% · [EU treaty limits (Council of the EU)](https://www.consilium.europa.eu/en/policies/excessive-deficit-procedure/) |
| Where debt is heading, points of GDP a year | Can the state pay its way? | from `<CC>GBP`, `<CC>GDG`, `<CC>GDPYY`, `<CC>IRYY` (budget gap − debt × g ÷ (1 + g), where g = growth + inflation) | steady |
| Nominal growth less the 10-year yield | Can the state pay its way? | from `<CC>GDPYY`, `<CC>IRYY`, `TVC:<CC>10Y` (growth + inflation − 10-year yield) | tipping point |
| Interest, share of government revenue | Can the state pay its way? | World Bank WDI `GC_XPN_INTP_RV_ZS` | – |
| Current account, share of GDP | Does it earn its way in the world? | TradingView `ECONOMICS:<CC>CAG` | EU alert −4%; EU alert +6% · [EU imbalance scoreboard (Eurostat)](https://ec.europa.eu/eurostat/web/macroeconomic-imbalances-procedure/information-data) |
| Exports plus imports, share of GDP | Does it earn its way in the world? | World Bank WDI `NE_TRD_GNFS_ZS` | – |
| Fuel exports less imports, share of GDP | Does it earn its way in the world? | from fuel shares and goods trade, listed below (fuel sold abroad − fuel bought abroad, ÷ GDP) | balance |
| Foreign reserves, months of imports | Does it earn its way in the world? | World Bank WDI `FI_RES_TOTL_MO` | 3 months |
| Births per woman | Will there be enough workers? | World Bank WDI `SP_DYN_TFRT_IN` | 2.1 keeps size · [Eurostat, fertility statistics](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Fertility_statistics) |
| People aged 65 and over | Will there be enough workers? | World Bank WDI `SP_POP_65UP_TO_ZS` | aged 14%; super-aged 20% · [WHO Western Pacific, ageing](https://www.who.int/westernpacific/newsroom/commentaries/detail/preparing-for-population-ageing-in-the-western-pacific-region) |
| Working-age people for each person 65+ | Will there be enough workers? | from `SP_POP_1564_TO_ZS`, `SP_POP_65UP_TO_ZS` (people aged 15–64 ÷ people aged 65 and over) | – |
| Net migration per 1,000 people, 10-year average | Will there be enough workers? | from `SM_POP_NETM`, `SP_POP_TOTL` (averaged over ten years, because one refugee year would swamp it) | zero |
| Life expectancy at birth | Will there be enough workers? | World Bank WDI `SP_DYN_LE00_IN` | – |
| Income inequality (Gini, 0–100) | Will there be enough workers? | World Bank WDI `SI_POV_GINI` | – |
| Research spending, share of GDP | What keeps it going? | World Bank WDI `GB_XPD_RSDV_GD_ZS` | EU aim 3% · [Eurostat, R&D expenditure](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=R%26D_expenditure) |
| High-tech share of factory exports | What keeps it going? | World Bank WDI `TX_VAL_TECH_MF_ZS` | – |
| Energy bought abroad, share of use | What keeps it going? | World Bank WDI `EG_IMP_CONS_ZS` | self-sufficient |
| Rule of law, score out of 100 | What keeps it going? | World Bank WGI `GOV_WGI_RL` | – |
| Political stability, score out of 100 | What keeps it going? | World Bank WGI `GOV_WGI_PV` | – |
| Manufacturing, share of GDP | Does it earn its way in the world? | World Bank WDI `NV_IND_MANF_ZS` | – |
| Military spending, share of GDP | What keeps it going? | World Bank WDI `MS_MIL_XPND_GD_ZS` | NATO aim 3.5% · [NATO, The Hague Summit Declaration (2025)](https://www.nato.int/cps/en/natohq/official_texts_236705.htm) |
| Household debt, share of GDP | Is money cheap or dear? | TradingView `ECONOMICS:<CC>HDG` | – |

Behind the "how it earns its living" bars, the shock test and the worked-out measures: `NY_GDP_PCAP_KD_ZG`, `NY_GDP_MKTP_KD_ZG`, `FP_CPI_TOTL_ZG`, `NY_GDP_MKTP_CD`, `NV_AGR_TOTL_ZS`, `NV_IND_TOTL_ZS`, `NV_SRV_TOTL_ZS`, `NE_CON_PRVT_ZS`, `NE_CON_GOVT_ZS`, `NE_GDI_TOTL_ZS`, `NE_EXP_GNFS_ZS`, `NE_IMP_GNFS_ZS`, `BN_CAB_XOKA_GD_ZS`, `TX_VAL_FUEL_ZS_UN`, `TM_VAL_FUEL_ZS_UN`, `TX_VAL_MRCH_CD_WT`, `TM_VAL_MRCH_CD_WT`, `GC_REV_XGRT_GD_ZS`, `SP_POP_0014_TO_ZS`, `SP_POP_1564_TO_ZS`, `SM_POP_NETM`, `SH_XPD_CHEX_GD_ZS`, `SE_XPD_TOTL_GD_ZS`, `EG_USE_ELEC_KH_PC`, `EN_GHG_CO2_PC_CE_AR5`.

## Read and not used
- **IMF World Economic Outlook, bulk data**: left out because of its terms on storing and republishing the dataset.
