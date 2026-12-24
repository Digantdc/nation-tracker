"""Registry of the data.gov.sg datasets lane E2 uses (ids, agency, served size from docs/twin/OFFICIAL_LAYERS.md §2).
Order = fetch order (value first). `tier` follows OFFICIAL_LAYERS §3; `fmt` geojson|csv."""

DATASETS = [
    # tier A — rail (unblocks lanes P1 + S1)
    dict(slug="mrt_exits", id="d_b39d3a0871985372d7e1637193335da5", agency="LTA", name="LTA MRT Station Exit", tier="A", fmt="geojson", mb=0.2),
    # tier 1 — signage & street furniture
    dict(slug="traffic_signs", id="d_bbf0132c7290d6838f82003972d933d5", agency="LTA", name="LTA Traffic Sign", tier="1", fmt="geojson", mb=58),
    dict(slug="signal_aspects", id="d_44cc2bba6131f9057fb92f367eba69ed", agency="LTA", name="LTA Traffic Signal Aspect", tier="1", fmt="geojson", mb=16),
    dict(slug="lampposts", id="d_ca109de3e83efdd9a10bc5f3dda70a98", agency="LTA", name="LTA Lamp Post", tier="1", fmt="geojson", mb=41),
    # tier 3 — POIs
    dict(slug="spf", id="d_c69e6d27d72f765fabfbeea362299378", agency="SPF", name="Singapore Police Force Establishments", tier="3", fmt="geojson", mb=0.09),
    dict(slug="fire_stations", id="d_5d3d2c4f3556edb5d8c995f42e603b24", agency="SCDF", name="Fire Stations", tier="3", fmt="geojson", mb=0.01),
    dict(slug="scdf_hq", id="d_f17d44fa778b45f260162a4be8edfe89", agency="SCDF", name="SCDF HQs and Training Establishments", tier="3", fmt="geojson", mb=0.01),
    dict(slug="polyclinics", id="d_b22489c7dc4065b6e7e45f177fdb33be", agency="MOH", name="Vaccination Polyclinics", tier="3", fmt="geojson", mb=0.01),
    dict(slug="chas_clinics", id="d_548c33ea2d99e29ec63a7cc9edcccedc", agency="MOH", name="CHAS Clinics", tier="3", fmt="geojson", mb=1.6),
    dict(slug="moe_schools", id="d_688b934f82c1059ed0a6993d2a829089", agency="MOE", name="General information of schools", tier="3", fmt="csv", mb=0.13),
    dict(slug="preschools", id="d_61eefab99958fd70e6aab17320a71f1c", agency="ECDA", name="Pre-Schools Location", tier="3", fmt="geojson", mb=1.3),
    dict(slug="libraries", id="d_27b8dae65d9ca1539e14d09578b17cbf", agency="NLB", name="Libraries", tier="3", fmt="geojson", mb=0.04),
    dict(slug="community_clubs", id="d_9de02d3fb33d96da1855f4fbef549a0f", agency="PA", name="Community Club / PAssion WaVe Outlet", tier="3", fmt="geojson", mb=0.09),
    dict(slug="hawker_centres", id="d_4a086da0a5553be1d89383cd90d07ecd", agency="NEA", name="Hawker Centres", tier="3", fmt="geojson", mb=0.14),
    dict(slug="sportsg", id="d_9b87bab59d036a60fad2a91530e10773", agency="SportSG", name="SportSG Sport Facilities", tier="3", fmt="geojson", mb=0.02),
    dict(slug="dus_sport", id="d_7ff555dfb7104533494b23a60188a044", agency="SportSG", name="DUS Sport Facilities", tier="3", fmt="geojson", mb=0.29),
    dict(slug="historic_sites", id="d_31e16b12809e66673e90d8b04fdee1b2", agency="NHB", name="Historic Sites", tier="3", fmt="geojson", mb=0.11),
    dict(slug="monuments", id="d_4b1c160040f9c9309be12b2fed5e6395", agency="URA", name="MP2025 Monument Building and Site Layer", tier="3", fmt="geojson", mb=0.44),
    dict(slug="conservation_areas", id="d_71dde3cffb001759a26674bbde7d888b", agency="URA", name="MP2025 SDCP Conservation Area", tier="3", fmt="geojson", mb=1.0),
    dict(slug="unesco", id="d_7a36470accc937bd7752ba6f829b74c1", agency="URA", name="MP2025 SDCP UNESCO Heritage Site", tier="3", fmt="geojson", mb=0.07),
    dict(slug="attractions", id="d_0f2f47515425404e6c9d2a040dd87354", agency="STB", name="Tourist Attractions", tier="3", fmt="geojson", mb=0.14),
    dict(slug="hotels", id="d_654e22f14e5bb817423f0e0c9ac4f632", agency="Hotels Licensing Board", name="Hotels (licensed)", tier="3", fmt="geojson", mb=0.22),
    dict(slug="social_service_offices", id="d_22cfe2aed0bf20a679ab59bcaf0f8248", agency="MSF", name="Social Service Offices", tier="3", fmt="geojson", mb=0.05),
    dict(slug="nea_offices", id="d_5ff6c8be30ee24f83975ffae670c6246", agency="NEA", name="NEA Offices", tier="3", fmt="geojson", mb=0.05),
    dict(slug="cpf_centres", id="d_fa1eb7f19d247f7fe660ac446a6ce6ec", agency="CPF Board", name="CPF Service Centres", tier="3", fmt="geojson", mb=0.05),
    dict(slug="hdb_branches", id="d_3535361f967e8005dc44b4ce4d2c5276", agency="HDB", name="HDB Branches", tier="3", fmt="geojson", mb=0.05),
    # tier 4 — transport
    dict(slug="bus_stops", id="d_3f172c6feb3f4f92a2f47d93eed2908a", agency="LTA", name="LTA Bus Stop", tier="4", fmt="geojson", mb=1.8),
    dict(slug="cycling_paths", id="d_8f468b25193f64be8a16fa7d8f60f553", agency="LTA", name="Cycling Path Network", tier="4", fmt="geojson", mb=4.8),
    dict(slug="hdb_carparks", id="d_23f946fa557947f93a8043bbef41dd09", agency="HDB", name="HDB Carpark Information", tier="4", fmt="csv", mb=0.3),
    # tier 5 — nature
    dict(slug="nparks_parks", id="d_77d7ec97be83d44f61b85454f844382f", agency="NParks", name="NParks Parks and Nature Reserves", tier="5", fmt="geojson", mb=1.35),
    dict(slug="mp2025_parks", id="d_3fad8acbb848e6a3aad053cc438815da", agency="URA", name="MP2025 SDCP Park layer", tier="5", fmt="geojson", mb=10.7),
    dict(slug="mp2025_nature_reserves", id="d_2adb77a24a0bf1a51f026ba6633e2480", agency="URA", name="MP2025 Nature Reserve and National Park Boundary", tier="5", fmt="geojson", mb=0.23),
    dict(slug="heritage_trees", id="d_644ff187b6d14d6316f47284a4a6c81f", agency="NParks", name="Heritage Trees", tier="5", fmt="geojson", mb=0.15),
    dict(slug="tree_conservation", id="d_52b9eabe398353bd6acd9aee15b13f72", agency="NParks", name="Tree Conservation Area", tier="5", fmt="geojson", mb=0.15),
    dict(slug="park_connectors", id="d_3e902a9be74243ad68998e66b7dd4970", agency="URA", name="MP2019 SDCP Park Connector Line", tier="5", fmt="geojson", mb=3.7),
    # tier 6 — water
    dict(slug="sla_national_map_polygon", id="d_29f066d67df3eae91df8a42f443863c8", agency="SLA", name="SLA National Map Polygon", tier="6", fmt="geojson", mb=9.1),
    dict(slug="mp2025_waterbody", id="d_7e2ac2f82f751cea2402c1e3e775f702", agency="URA", name="MP2025 SDCP Waterbody", tier="6", fmt="geojson", mb=6.0),
    # tier 1b — markings (only if time allows)
    dict(slug="word_markings", id="d_dfd0b6e8d5e82643d8278690e576a523", agency="LTA", name="LTA Word Marking", tier="1b", fmt="geojson", mb=10),
    dict(slug="arrow_markings", id="d_2771fb949ceea676dd3eecade3830c5b", agency="LTA", name="LTA Arrow Marking", tier="1b", fmt="geojson", mb=41),
]
BY_SLUG = {d["slug"]: d for d in DATASETS}


def src(slug: str) -> str:
    d = BY_SLUG[slug]
    return f"{d['agency']} via data.gov.sg ({d['id']})"
