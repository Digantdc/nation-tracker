# China Lane E (`cn_communique`, extended) — social, infrastructure and money source log

One raw slug, written by `pipeline/cn/sources/cn_communique.py` and run with `SGNT_COUNTRY=cn`.
It is the same fetcher Lane A landed; this lane widened it from 13 headline figures to **118 fields**
so the People, Health, Education, Income, Housing, Transport, Port & Air, Resilience, Money and
Economy tabs can all be built from one primary NBS publication. The original 13 keys, their values
and their quotes are unchanged (checked field by field against the previous raw file).

## Register

| slug | publisher | URL | cadence | coverage | rows |
|---|---|---|---|---|---|
| `cn_communique` | National Bureau of Statistics of China (国家统计局) | index `https://www.stats.gov.cn/sj/tjgb/ndtjgb/`, one article per year under `/sj/zxfb/` | Annual, published end-February for the preceding year | 2018–2025 (8 editions; the listing reaches no further back) | 793 field-values across 118 fields × 8 years |

Written to `data/cn/raw/cn_communique.json` → `{_meta, data:{index_url, years_listed, years}}`; each
year holds `source_url`, `title`, `published`, `verified`, `checks`, `fields`, `not_found`.

**How a value is produced.** The article is de-tagged twice from the same bytes: `_plain` restores
the printed Chinese prose (the CMS wraps nearly every token in its own element, so stripping all
whitespace is what puts the sentence back together), and `_plain_cells` does the same but keeps the
numbered tables' cell boundaries (`❘` between cells, `。` at the end of each row) — without it a row
such as `60周岁及以上 | 31031 | 22.0` collapses to the unparseable `60周岁及以上3103122.0`. Every
field is then one regular expression anchored on the printed Chinese phrase. No derivation, no
arithmetic, no unit conversion: a figure the communiqué does not print is recorded in that year's
`not_found`, never computed from its parts.

**Every value carries its own audit trail.** `quote` is the exact published sentence (or, for a
table value, the table row with `❘` cell separators, plus `table` = the 表N heading and
`from` = "table row"). After extraction the fetcher re-finds every quote verbatim in the live page
and checks the stored number appears inside its own quote: **793/793 verified** on the 2026-09-18
run, 0 failures.

**Reconciliation** (brief rule 2), recorded per year in `_meta.notes` and in `years[yr].checks`:
male + female = 年末全国人口 exactly in all 7 years that print the table (2020 prints none);
60+ ≥ 65+ in all 7; coal share + clean-energy share lands at 81–82% of total energy in all 8
(the remainder being oil and other non-clean fuels), i.e. no share pair is impossible.

**Units are NBS units as printed — read `unit`, not the key name.** The parity schema fixes the key
names, and for nine fields NBS prints a different unit from the one the key implies. These fields
carry a `note` saying so:

| field | key implies | NBS actually prints |
|---|---|---|
| `port_cargo_10k_t` | 万吨 | 亿吨 |
| `freight_volume_10k_t` | 万吨 | 亿吨 |
| `passenger_volume_10k` | 万人 | 亿人次 |
| `civil_aviation_passengers_10k` | 万人 | 亿人次 |
| `energy_consumption_10k_tce` | 万吨标准煤 | 亿吨标准煤 |
| `internet_users_10k` | 万人 | 亿人 |
| `m2_100m` | 亿元 | 万亿元 |
| `social_financing_100m` | 亿元 | 万亿元 |
| `hospitals` | a count | 万个 (10,000 institutions) |

## Fields — key → printed Chinese phrase → years covered

**Headline block (the 13 fields Lane A landed — unchanged)**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `pop_yearend_10k` | 年末全国人口 | 万人 | 2018–2019, 2021–2025 |
| `urban_share_pct` | 常住人口城镇化率 | % | 2018–2025 |
| `births_10k` | 全年出生人口 | 万人 | 2018–2019, 2021–2025 |
| `deaths_10k` | 死亡人口 | 万人 | 2018–2019, 2021–2025 |
| `nat_growth_permille` | 人口自然增长率 | ‰ | 2018–2019, 2021–2025 |
| `gdp_100m` | 国内生产总值 | 亿元 | 2018–2025 |
| `gdp_growth_pct` | 国内生产总值比上年增长 | % | 2018–2025 |
| `gdp_pc_yuan` | 人均国内生产总值 | 元 | 2018–2025 |
| `budget_rev_100m` | 全国一般公共预算收入 | 亿元 | 2018–2025 |
| `budget_exp_100m` | 全国一般公共预算支出 | 亿元 | 2019–2025 |
| `cpi_change_pct` | 居民消费价格比上年涨跌 | % | 2018–2025 |
| `urban_unemp_pct` | 城镇调查失业率 | % | 2018–2025 |
| `disp_income_pc_yuan` | 全国居民人均可支配收入 | 元 | 2018–2025 |

**People**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `pop_male_10k` | 男性人口 | 万人 | 2018–2019, 2021–2025 |
| `pop_female_10k` | 女性人口 | 万人 | 2018–2019, 2021–2025 |
| `sex_ratio` | 总人口性别比 | 女=100 | **none** |
| `pop_60plus_10k` | 60周岁及以上人口 | 万人 | 2018–2019, 2021–2025 |
| `pop_60plus_pct` | 60周岁及以上人口比重 | % | 2018–2019, 2021–2025 |
| `pop_65plus_10k` | 65周岁及以上人口 | 万人 | 2018–2019, 2021–2025 |
| `pop_65plus_pct` | 65周岁及以上人口比重 | % | 2018–2019, 2021–2025 |
| `pop_working_16_59_10k` | 16-59岁人口 | 万人 | 2018–2019, 2021–2025 |
| `migrant_workers_10k` | 农民工总量 | 万人 | **none** |
| `urban_new_jobs_10k` | 城镇新增就业 | 万人 | 2018–2025 |
| `employed_persons_10k` | 年末全国就业人员 | 万人 | 2018–2019, 2021–2025 |
| `urban_employed_10k` | 城镇就业人员 | 万人 | 2018–2019, 2021–2025 |

**Income**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `disp_income_urban_yuan` | 城镇居民人均可支配收入 | 元 | 2018–2025 |
| `disp_income_rural_yuan` | 农村居民人均可支配收入 | 元 | 2018–2025 |
| `disp_income_median_yuan` | 全国居民人均可支配收入中位数 | 元 | 2018–2025 |
| `disp_income_real_growth_pct` | 居民人均可支配收入实际增长 | % | 2018–2025 |
| `consumption_pc_yuan` | 居民人均消费支出 | 元 | 2018–2025 |
| `engel_pct` | 居民恩格尔系数 | % | 2018–2025 |
| `pension_participants_10k` | 参加基本养老保险人数 | 万人 | 2025 |
| `pension_urban_employee_10k` | 参加城镇职工基本养老保险人数 | 万人 | 2018–2025 |
| `pension_rural_resident_10k` | 参加城乡居民基本养老保险人数 | 万人 | 2018–2025 |
| `medical_insurance_participants_10k` | 参加基本医疗保险人数 | 万人 | 2018–2025 |
| `unemployment_insurance_participants_10k` | 参加失业保险人数 | 万人 | 2018–2025 |
| `minimum_living_allowance_urban_10k` | 享受城市最低生活保障人数 | 万人 | 2018–2025 |
| `minimum_living_allowance_rural_10k` | 享受农村最低生活保障人数 | 万人 | 2018–2025 |

**Education**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `kindergarten_enrolment_10k` | 学前教育在园幼儿 | 万人 | 2018–2025 |
| `primary_enrolment_10k` | 小学在校生 | 万人 | 2018–2025 |
| `junior_secondary_enrolment_10k` | 初中在校生 | 万人 | 2018–2025 |
| `senior_secondary_enrolment_10k` | 普通高中在校生 | 万人 | 2018–2025 |
| `higher_education_enrolment_10k` | 普通、职业本专科在校生 | 万人 | 2018–2025 |
| `postgraduate_enrolment_10k` | 在学研究生 | 万人 | 2018–2025 |
| `higher_ed_gross_enrolment_pct` | 高等教育毛入学率 | % | **none** |
| `senior_secondary_gross_enrolment_pct` | 高中阶段毛入学率 | % | 2018–2025 |
| `rd_expenditure_100m` | 研究与试验发展（R&D）经费支出 | 亿元 | 2018–2025 |
| `rd_pct_gdp` | 研发经费与国内生产总值之比 | % | 2018–2025 |
| `patents_granted_10k` | 授予专利权 | 万件 | 2018–2022 |
| `invention_patents_granted_10k` | 发明专利授权 | 万件 | 2018–2025 |

**Health**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `health_institutions_10k` | 医疗卫生机构 | 万个 | 2018–2025 |
| `hospitals` | 医院 | 万个 | 2018–2025 |
| `hospital_beds_10k` | 医疗卫生机构床位 | 万张 | 2018–2025 |
| `health_personnel_10k` | 卫生技术人员 | 万人 | 2018–2025 |
| `doctors_10k` | 执业医师和执业助理医师 | 万人 | 2018–2025 |
| `nurses_10k` | 注册护士 | 万人 | 2018–2025 |

**Housing / investment**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `real_estate_investment_100m` | 房地产开发投资 | 亿元 | 2018–2025 |
| `housing_sales_area_10k_sqm` | 商品房销售面积 / 新建商品房销售面积 | 万平方米 | 2018–2025 |
| `housing_sales_value_100m` | 商品房销售额 | 亿元 | **none** |
| `housing_starts_area_10k_sqm` | 房屋新开工面积 | 万平方米 | 2018–2025 |
| `fai_100m` | 固定资产投资（不含农户） | 亿元 | 2018–2025 |
| `fai_growth_pct` | 固定资产投资（不含农户）比上年增长 | % | 2018–2025 |
| `infrastructure_investment_growth_pct` | 基础设施投资增长 | % | 2018–2025 |

**Transport**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `railway_km` | 铁路营业里程 | 公里 | **none** |
| `high_speed_rail_km` | 高速铁路营业里程 | 公里 | **none** |
| `highway_km` | 公路里程 | 公里 | **none** |
| `expressway_km` | 高速公路里程 | 公里 | **none** |
| `urban_rail_km` | 城市轨道交通运营里程 | 公里 | **none** |
| `civil_vehicles_10k` | 民用汽车保有量 | 万辆 | 2018–2025 |
| `private_cars_10k` | 私人汽车保有量 | 万辆 | 2018–2025 |
| `nev_stock_10k` | 新能源汽车保有量 | 万辆 | 2024–2025 |
| `nev_output_10k` | 新能源汽车产量 | 万辆 | 2018, 2020–2025 |
| `passenger_volume_10k` | 旅客运输总量 | 亿人次 | 2018–2025 |
| `freight_volume_10k_t` | 货物运输总量 | 亿吨 | 2018–2025 |
| `civil_aviation_passengers_10k` | 民航旅客运输量 | 亿人次 | 2018–2025 |
| `port_cargo_10k_t` | 港口货物吞吐量 | 亿吨 | 2018–2025 |
| `port_containers_10k_teu` | 港口集装箱吞吐量 | 万标准箱 | 2018–2025 |
| `express_parcels_100m` | 快递业务量 | 亿件 | 2018–2025 |
| `railway_new_km` | 新建铁路投产里程 | 公里 | 2018–2025 |
| `hsr_new_km` | 新增高速铁路 | 公里 | 2018–2025 |
| `expressway_new_km` | 新改建高速公路里程 | 公里 | 2018–2025 |
| `airports_new` | 新增民用运输机场 | 个 | 2018–2025 |
| `port_berth_new_capacity_10k_t_yr` | 港口万吨级码头泊位新增通过能力 | 万吨/年 | 2018–2025 |

**Energy and resilience**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `energy_consumption_10k_tce` | 能源消费总量 | 亿吨标准煤 | 2018–2025 |
| `energy_intensity_change_pct` | 万元国内生产总值能耗 | % | 2018–2025 |
| `co2_intensity_change_pct` | 万元国内生产总值二氧化碳排放 | % | 2018–2025 |
| `coal_share_pct` | 煤炭消费量占能源消费总量比重 | % | 2018–2025 |
| `clean_energy_share_pct` | 清洁能源消费量占能源消费总量比重 | % | 2018–2025 |
| `electricity_generation_100m_kwh` | 发电量 | 亿千瓦时 | 2018–2025 |
| `electricity_consumption_100m_kwh` | 全社会用电量 | 亿千瓦时 | **none** |
| `wind_capacity_10k_kw` | 风电装机容量 | 万千瓦 | 2018–2025 |
| `solar_capacity_10k_kw` | 太阳能发电装机容量 | 万千瓦 | 2018–2025 |
| `grain_output_10k_t` | 粮食产量 | 万吨 | 2018–2025 |
| `crude_oil_output_10k_t` | 原油产量 | 万吨 | 2018–2025 |
| `crude_oil_imports_10k_t` | 原油进口量 | 万吨 | 2018–2025 |
| `natural_gas_output_100m_m3` | 天然气产量 | 亿立方米 | 2018–2025 |
| `water_consumption_100m_m3` | 总用水量 | 亿立方米 | 2018–2019, 2021–2024 |

**Economy and money**

| field | 中文 (printed phrase) | unit as printed | years covered |
|---|---|---|---|
| `gni_100m` | 国民总收入 | 亿元 | 2018–2025 |
| `retail_sales_100m` | 社会消费品零售总额 | 亿元 | 2018–2025 |
| `exports_100m` | 货物出口额 | 亿元 | 2018–2025 |
| `imports_100m` | 货物进口额 | 亿元 | 2018–2025 |
| `trade_surplus_100m` | 贸易顺差 | 亿元 | **none** |
| `fdi_actual_100m` | 实际使用外资 | 亿元 | 2018–2025 |
| `fdi_actual_100m_usd` | 实际使用外资（美元） | 亿美元 | 2018–2024 |
| `m2_100m` | 广义货币供应量（M2）余额 | 万亿元 | 2018–2025 |
| `rmb_loans_100m` | 各项贷款余额 | 亿元 | 2018–2025 |
| `rmb_deposits_100m` | 各项存款余额 | 亿元 | 2018–2025 |
| `social_financing_100m` | 社会融资规模存量 | 万亿元 | 2018–2025 |
| `social_financing_increment_100m` | 社会融资规模增量 | 万亿元 | 2018–2025 |
| `fx_reserves_100m_usd` | 国家外汇储备 | 亿美元 | 2018–2025 |
| `rmb_per_usd` | 人民币对美元汇率 | 元/美元 | **none** |
| `tax_revenue_100m` | 税收收入 | 亿元 | 2018–2025 |
| `government_fund_revenue_100m` | 全国政府性基金预算收入 | 亿元 | **none** |
| `land_sale_revenue_100m` | 国有土地使用权出让收入 | 亿元 | **none** |
| `internet_users_10k` | 互联网上网人数 | 亿人 | 2020–2025 |
| `mobile_phone_users_10k` | 移动电话用户 | 万户 | 2018–2025 |
| `five_g_base_stations_10k` | 5G基站 | 万个 | 2021–2025 |
| `tourism_domestic_trips_100m` | 国内出游人次 | 亿人次 | 2018–2025 |

### Resolved ambiguities

- **Pension participants.** 2018–2024 print the two schemes separately (城镇职工 and 城乡居民) and
  never their sum; 2025 is the first edition to print the all-scheme total. `pension_participants_10k`
  therefore holds the printed total (2025 only) and the two schemes are landed in full as
  `pension_urban_employee_10k` and `pension_rural_resident_10k` (2018–2025). Adding the two would be
  a derivation, so it is not done.
- **Rural disposable income.** Three different rural income sentences appear in the same section
  (全国 / 贫困地区 / 脱贫县). `disp_income_rural_yuan` excludes the 贫困地区[n] and 脱贫县 variants by
  lookbehind; without it 2018–2020 silently picked up the poverty-area figure (10,371 元 instead of
  14,617 元 for 2018).
- **Crude oil.** 原油 appears twice per edition with the same unit — as output (表3/表4) and as an
  import quantity (表11/表12). They are separated structurally: the output row *ends* after the growth
  column, the import row *continues* into value columns.
- **Loans and deposits.** The only 亿元 balances the communiqué prints are 各项贷款 / 各项存款 from
  表15/16, which are **本外币** (domestic + foreign currency), not RMB-only. Those are what
  `rmb_loans_100m` / `rmb_deposits_100m` hold, and each says so in its `note`. The RMB-only figure the
  text gives (对实体经济发放的人民币贷款余额) is a social-financing aggregate printed in 万亿元.
- **Social financing.** Both the year-end **stock** (存量) and the annual **flow** (增量) are printed.
  `social_financing_100m` is the **stock**; the flow is landed separately as
  `social_financing_increment_100m`.
- **Patents.** 2018–2022 print a total 专利授权数; from 2023 the communiqué prints only the three
  types separately (发明 / 实用新型 / 外观设计). `patents_granted_10k` therefore stops at 2022 rather
  than being summed; `invention_patents_granted_10k` runs 2018–2025.
- **Energy intensity.** From the 2023 edition 万元国内生产总值能耗 is measured *after* excluding
  feedstock use and non-fossil energy (扣除原料用能和非化石能源消费量后). The break is recorded in the
  field's `note`; 2018–2022 and 2023–2025 are not a comparable series.
- **Clean-energy share.** The basket widened in 2021 (太阳能发电 added to 天然气、水电、核电、风电).
  Recorded in the field's `note`; the series is not restated.
- **Housing sales area.** Renamed 商品房销售面积 → 新建商品房销售面积 in the 2023 edition. Both spellings
  feed `housing_sales_area_10k_sqm`.
- **Real-estate investment.** The 2018 and 2019 tables label the row 投资额, later editions
  房地产开发投资. Both feed `real_estate_investment_100m`.
- **Sign convention.** Change fields (`energy_intensity_change_pct`, `co2_intensity_change_pct`,
  `fai_growth_pct`, `infrastructure_investment_growth_pct`, `disp_income_real_growth_pct`) store the
  signed change: 下降/回落/减少/降低 → negative, 增长/上升/上涨/提高 → positive, 与上年持平 → 0.0 with
  the quote kept.

### Fields added beyond the parity list

Landed because the requested key is not printed and the tab would otherwise have nothing, or because
the figure sits in the same sentence as one that was requested. All are printed NBS figures:
`employed_persons_10k`, `urban_employed_10k`, `pension_urban_employee_10k`,
`pension_rural_resident_10k`, `senior_secondary_gross_enrolment_pct`,
`social_financing_increment_100m`, `gni_100m`, and the five "capacity added this year" transport
fields `railway_new_km`, `hsr_new_km`, `expressway_new_km`, `airports_new`,
`port_berth_new_capacity_10k_t_yr` (表7/8 固定资产投资新增主要生产与运营能力).

## NOT AVAILABLE

**Pre-2018 editions (2013–2017) cannot be reached from this network.** The NBS listing
`https://www.stats.gov.cn/sj/tjgb/ndtjgb/` shows eight entries (2018–2025) and its paginator is
empty (`PageCount = ""`), so there is no page 2; `/sj/tjgb/` is a 414-byte redirect shell;
`/sj/zxfb/` is a rolling latest-releases feed whose `index_1.html` returns the same bytes and links
no communiqué; the legacy `/tjsj/tjgb/ndtjgb/` and `/tjsj/zxfb/<yyyymm>/t<date>_<id>.html` paths
(the pre-2023 CMS) now return HTTP errors; the on-site search page is JavaScript-driven and returns
no communiqué links to a plain fetch. `data.stats.gov.cn` is 403 WAF-blocked from this network
(see `docs/cn/CN_BRIEF.md`). The fetcher re-probes the three listing URLs on every run and records
the outcome in `_meta.notes`, so this stays a measurement rather than a memory. Article ids were
**not** guessed at by scanning neighbouring numbers.

**Concepts the annual communiqués never print, in any of the eight editions:**

- **Gini coefficient** — NBS publishes it in the Household Survey Yearbook / press conferences, not
  in the communiqué. No income-distribution measure of any kind appears; the closest is
  `disp_income_median_yuan` against the mean.
- **Life expectancy** — published only at census and five-yearly health-plan milestones, never as an
  annual communiqué figure. (`cn_macro` carries the World Bank's republished series.)
- **70-city house price index** — a separate monthly NBS release (商品住宅销售价格变动情况); the
  communiqué prints no house price at all, and no `housing_sales_value_100m` (商品房销售额) either,
  only sales *area*.
- **Any provincial breakdown** — the communiqué is national only (and by its own footnote excludes
  Hong Kong, Macao and Taiwan). Province data comes from `cn_provinces`.
- **Sex ratio (总人口性别比)** — the population table prints male and female counts and shares but
  never the ratio. It is a division, so it is left as a gap rather than derived.
- **农民工总量 (migrant worker total)** — published in the separate 农民工监测调查报告, never in the
  communiqué.
- **Transport network stocks** — 铁路营业里程, 高铁里程, 公路里程, 高速公路里程,
  城市轨道交通运营里程. The communiqué prints only what was **added** in the year (表7/8), which is
  landed under the `*_new_*` keys above. The stocks belong to the MOT 交通运输行业发展统计公报.
- **高等教育毛入学率** — only 高中阶段毛入学率 and 九年义务教育巩固率 are printed (both landed).
- **全社会用电量** (electricity consumed) — only generation (发电量) and installed capacity are
  printed. A China Electricity Council / NEA release carries consumption.
- **贸易顺差** — exports and imports are printed, the balance is not; it is a subtraction, so it is
  left as a gap.
- **人民币对美元汇率** — no exchange rate appears in any edition (SAFE / PBoC publish it).
- **政府性基金预算收入 and 国有土地使用权出让收入** — the communiqué prints only the general public
  budget (revenue, expenditure, tax revenue). The fund budget and land-transfer revenue are MOF
  releases.
- **互联网上网人数 for 2018–2019** — the internet-user count first appears in the 2020 edition
  (CNNIC publishes the earlier years).
- **5G基站 for 2018–2020** — first printed in the 2021 edition.
- **The whole 2020 population block** — 2020 deferred population, births, deaths, the natural growth
  rate and the entire 表1 age/sex table to the 7th National Population Census (1 Nov 2020), and gave
  urbanisation only as 年末常住人口城镇化率超过60%, which is kept as a quote with a **null** value
  rather than read as 60.0%. 2020 lands 87 fields against 99–102 for the other years, and that gap is
  the reason, not an extraction failure.
- **总用水量 for 2020 and 2025**, **新能源汽车产量 for 2019**, **实际使用外资 in USD for 2025**,
  **一般公共预算支出 for 2018** — each simply absent from that one edition.

Nothing on this list was filled from a secondary source. Wikipedia, Baidu Baike, Ethnologue and news
sites were not used.
