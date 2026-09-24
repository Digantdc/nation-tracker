"""cn_ethnic_2020 -- China's 56 ethnic groups from the 2020 (7th) national census tabulation.

Publisher: National Bureau of Statistics of China, 《中国人口普查年鉴-2020》
  https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/zk/indexch.htm  (nav left.htm; every table is a JPG)

The 2020 tabulation is published ONLY as images, so every figure below was read off the image by
eye -- `method: "transcribed-from-image"` -- and then reconciled against arithmetic the source
itself prints. Nothing here was patched: a failing check would be kept and flagged `suspect`.

  A0201.jpg  2-1  全国各民族人口及比重              59 rows x (total / male / female / share %)
  A0104.jpg  1-4  各地区分性别、民族的人口          32 regions x 59 groups (subtotal column),
                  plus male/female for 合计 / 汉族 / 蒙古族 / 回族
  A0503.jpg  5-3  各地区家庭户中民族混合户户数      32 regions x 4 household types
  + 第七次全国人口普查公报（第二号） 四、民族人口   (text, cross-check on a different base)

How A0104 (15295 x 1455 px) was transcribed: the column grid was measured programmatically -- a
72 px region-name column, then 59 blocks of exactly 258 px, each holding 小计 / 男 / 女 right-aligned
at offsets 83 / 169 / 255. Four composite tiles were built by pasting the region-name column next to
the 小计 sub-columns of 15 groups at a time, so every tile stayed under 1,422 px wide and legible.
Column identity was pinned by the 全国 row, which must equal the A0201 national figure group by group.
The result is a fully double-entry-checked 32 x 59 grid: every row sums to its printed 合计 and every
column sums to the printed national total.
"""
import sys, os, re

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import save_raw, ckpt_mark, today, raw_data                                    # noqa: E402
from cn_lib import prov_key, prov_en, src                                                  # noqa: E402
from cn_ethnic_2010 import (ETHNIC_EN, HH_EN, communique, GB_BASE, COMMUNIQUE, PUB)         # noqa: E402

BASE = "https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/zk/html/"
PUBLICATION = "China Population Census Yearbook 2020 《中国人口普查年鉴-2020》"
IMG = {"A0201": BASE + "A0201.jpg", "A0104": BASE + "A0104.jpg", "A0503": BASE + "A0503.jpg"}
METHOD = "transcribed-from-image"

# A0104 column order, left to right, verified against the A0201 national row group by group.
A0104_GROUPS = "合计 汉族 蒙古族 回族 藏族 维吾尔族 苗族 彝族 壮族 布依族 朝鲜族 满族 侗族 瑶族 白族 土家族 哈尼族 哈萨克族 傣族 黎族 傈僳族 佤族 畲族 高山族 拉祜族 水族 东乡族 纳西族 景颇族 柯尔克孜族 土族 达斡尔族 仫佬族 羌族 布朗族 撒拉族 毛南族 仡佬族 锡伯族 阿昌族 普米族 塔吉克族 怒族 乌孜别克族 俄罗斯族 鄂温克族 德昂族 保安族 裕固族 京族 塔塔尔族 独龙族 鄂伦春族 赫哲族 门巴族 珞巴族 基诺族 未定族称人口 入籍".split()

# 2-1 全国各民族人口及比重 -- name, total, male, female, share % ("" where the source prints nothing)
TSV_A0201 = """\
总计	1409778724	721416394	688362330	100.00
汉族	1284446389	657368603	627077786	91.11
蒙古族	6290204	3141714	3148490	0.45
回族	11377914	5753371	5624543	0.81
藏族	7060731	3518532	3542199	0.50
维吾尔族	11774538	5928453	5846085	0.84
苗族	11067929	5744282	5323647	0.79
彝族	9830327	4991137	4839190	0.70
壮族	19568546	10125270	9443276	1.39
布依族	3576752	1833800	1742952	0.25
朝鲜族	1702479	830107	872372	0.12
满族	10423303	5352343	5070960	0.74
侗族	3495993	1843875	1652118	0.25
瑶族	3309341	1722586	1586755	0.23
白族	2091543	1054892	1036651	0.15
土家族	9587732	4968899	4618833	0.68
哈尼族	1733166	892508	840658	0.12
哈萨克族	1562518	781750	780768	0.11
傣族	1329985	659012	670973	0.09
黎族	1602104	830734	771370	0.11
傈僳族	762996	382280	380716	0.05
佤族	430977	216741	214236	0.03
畲族	746385	403516	342869	0.05
高山族	3479	1835	1644	
拉祜族	499167	251596	247571	0.04
水族	495928	260442	235486	0.04
东乡族	774947	391337	383610	0.05
纳西族	323767	160471	163296	0.02
景颇族	160471	78234	82237	0.01
柯尔克孜族	204402	103112	101290	0.01
土族	281928	144133	137795	0.02
达斡尔族	132299	64247	68052	0.01
仫佬族	277233	142063	135170	0.02
羌族	312981	157600	155381	0.02
布朗族	127345	64603	62742	0.01
撒拉族	165159	83238	81921	0.01
毛南族	124092	64842	59250	0.01
仡佬族	677521	359222	318299	0.05
锡伯族	191911	98506	93405	0.01
阿昌族	43775	21840	21935	
普米族	45012	22372	22640	
塔吉克族	50896	25679	25217	
怒族	36575	18412	18163	
乌孜别克族	12742	6744	5998	
俄罗斯族	16136	7615	8521	
鄂温克族	34617	16597	18020	
德昂族	22354	11114	11240	
保安族	24434	12329	12105	
裕固族	14706	7343	7363	
京族	33112	17160	15952	
塔塔尔族	3544	1863	1681	
独龙族	7310	3562	3748	
鄂伦春族	9168	4326	4842	
赫哲族	5373	2558	2815	
门巴族	11143	5548	5595	
珞巴族	4237	2052	2185	
基诺族	26025	13005	13020	
未定族称人口	836488	439083	397405	0.06
入籍	16595	7306	9289	
"""

# 1-4 各地区分性别、民族的人口 -- region, then the 小计 column of each of the 59 groups above
TSV_A0104 = """\n
全国	1409778724	1284446389	6290204	11377914	7060731	11774538	11067929	9830327	19568546	3576752	1702479	10423303	3495993	3309341	2091543	9587732	1733166	1562518	1329985	1602104	762996	430977	746385	3479	499167	495928	774947	323767	160471	204402	281928	132299	277233	312981	127345	165159	124092	677521	191911	43775	45012	50896	36575	12742	16136	34617	22354	24434	14706	33112	3544	7310	9168	5373	11143	4237	26025	836488	16595
北京	21893095	20845166	123340	274112	8698	8678	18054	9997	21288	4572	32984	469995	6325	4757	5143	29580	1226	2393	1235	1472	528	836	1992	169	910	507	1504	805	220	249	736	3519	720	1041	126	391	247	1802	4277	44	87	52	37	87	584	727	17	47	153	46	38	15	247	295	41	9	39	861	75
天津	13866009	13422528	41736	166920	4661	6495	12975	7826	15350	4401	16257	128430	3357	2181	1983	12554	1009	1002	729	1106	498	670	736	27	844	481	862	198	319	153	403	1365	339	365	90	706	176	1173	872	65	29	27	24	31	135	343	26	16	24	26	3	7	57	40	9	5	12	3313	40
河北	74610235	71389092	226047	567106	3831	2871	26976	12113	25552	12432	16184	2269227	8568	3807	3317	18728	1352	233	972	1787	2684	737	989	257	729	1799	1114	380	222	60	423	2104	593	459	149	517	360	1977	1348	28	33	16	120	9	198	452	20	36	29	51	7	10	185	98	17	5	16	1498	311
山西	34915616	34793761	9434	60803	1644	1500	7507	5534	2728	1111	1041	17269	1033	486	941	4845	389	145	280	599	323	409	334	6	258	104	318	76	191	17	235	203	58	413	35	332	21	342	238	16	15	3	19	1	7	69	8	10	9	4	3	1	15	8	5	2	5	409	44
内蒙古	24049155	18935537	4247815	214918	4541	941	9406	4618	3124	4006	18216	469734	4351	608	895	6112	455	165	255	1384	691	590	365	109	529	826	1026	76	52	159	600	73523	103	197	19	211	92	526	3387	11	13	2	12	7	4633	27958	12	38	64	22	10	3	4219	39	2	1	11	1840	96
辽宁	42591407	36169617	677760	216379	4104	6604	14378	4447	7536	6794	229158	5085984	7606	1557	2029	10080	480	1041	395	2444	704	252	429	231	118	1377	820	158	109	238	293	3240	263	218	32	251	167	1160	127561	33	26	31	44	11	263	688	6	13	19	28	20	28	296	196	22	9	17	3131	512
吉林	24073453	21985839	169449	104595	2121	3733	5788	2072	3518	2553	940165	831418	2817	649	901	4232	215	903	391	1145	234	123	261	94	49	484	380	54	477	82	151	1207	118	71	21	242	67	469	4238	20	9	18	13	6	104	230	12	12	7	23	7	4	161	266	26	3	29	1114	63
黑龙江	31850088	30728612	112210	75464	2880	3132	3852	2286	3890	1576	270123	583807	1303	742	1013	3709	156	636	175	616	156	61	197	56	29	190	163	82	30	1186	113	33670	132	83	18	82	43	543	6259	11	4	21	8	6	334	2560	4	15	33	30	19	4	3236	3805	13	5	2	540	163
上海	24870895	24471085	21097	84925	5749	10039	38916	21952	27531	9914	25404	43197	11870	6309	7299	41807	8573	1695	3445	3192	1619	2888	4476	89	1234	1215	1078	532	598	196	603	879	1140	821	315	1361	349	3138	1181	232	65	48	44	50	286	126	70	32	44	49	13	11	81	50	25	6	46	1775	131
江苏	84748016	84126802	21800	140119	12573	10500	87900	47316	31498	40073	17129	35520	24413	6415	9905	63406	7143	1385	4706	3032	3084	2456	3179	92	2454	17576	2209	522	913	382	1209	592	1521	1646	559	578	536	6160	916	577	104	30	129	23	182	125	47	81	43	59	8	20	70	34	64	18	33	7867	283
浙江	64567588	62349874	20069	84882	6376	9087	569407	155681	122792	313023	12525	32159	146773	19541	27985	318881	13315	808	7910	17703	3932	5425	182507	109	3989	35575	2905	826	1825	146	3092	634	7339	1661	963	1083	3005	37476	541	350	128	30	168	38	107	126	244	109	21	213	15	22	61	97	25	14	60	42606	1330
安徽	61027171	60594623	5809	297740	3694	4026	24975	15844	12337	8052	1840	12067	6119	2390	2156	14981	2233	288	1432	1636	1242	1332	2141	66	1213	1327	1559	122	377	52	327	145	379	329	179	231	153	1355	228	112	38	6	48	3	44	25	65	57	9	26	6	29	17	9	7	5	13	1498	155
福建	41540086	40418616	9154	128591	3600	5502	168928	53930	53350	48893	2963	14034	31784	10782	9612	142673	7074	437	7622	5332	1926	2913	374663	417	1796	4838	3106	269	1453	350	1883	189	1891	575	581	331	701	8109	263	379	158	19	99	11	50	30	181	188	14	144	6	10	17	24	27	5	25	9131	437
江西	45188635	44969369	5244	15923	4462	4637	25489	9335	15977	7519	679	6785	7353	5335	1888	16527	1439	229	887	2217	533	454	74072	29	379	1128	1281	172	186	123	438	103	518	218	76	570	225	1599	129	33	19	7	9	7	15	18	11	90	12	172	6	7	13	4	16	2	13	2523	2131
山东	101527453	100622494	37654	552215	4352	8931	29730	26888	12074	9627	62737	79806	8722	2349	5305	16532	4620	743	4049	1635	3914	8993	964	62	3522	1412	1276	425	1524	162	543	2115	442	491	713	2283	215	2193	1074	225	99	56	166	6	185	414	131	40	55	65	6	27	180	84	14	10	34	2608	262
河南	99365519	98210038	68220	948553	3057	5546	12797	7352	10758	4308	2109	58745	3291	2121	2189	12996	934	349	872	1191	608	1206	603	201	1311	330	515	179	383	57	426	217	258	274	153	561	96	894	375	69	14	22	23	4	84	56	26	12	20	40	1	8	43	12	13	5	15	755	224
湖北	57752557	54981458	13588	76423	7065	12452	214062	11382	24633	7982	2614	15133	62725	5410	8384	2285834	1073	1151	1012	3289	519	632	3748	118	303	1237	330	383	176	182	1950	162	772	612	91	550	229	2063	241	46	57	24	51	18	31	38	19	26	32	91	5	36	18	15	28	16	16	1591	431
湖南	66444864	59759648	5622	82786	6228	11076	2027034	9797	45495	9578	2362	9449	865518	749872	118638	2713005	1848	360	1542	3169	509	845	3800	87	678	1318	1350	182	283	51	4212	99	1369	274	234	205	349	2531	171	63	18	7	25	7	27	28	30	68	23	49	13	20	12	8	25	8	29	2523	307
广东	126012510	121260372	34319	88346	11347	9905	612699	141942	2017275	229366	30666	66722	241790	514447	36675	430936	34250	1022	16329	32382	7199	11743	42080	188	5710	23025	4638	942	2862	495	5768	1038	29190	1599	1767	2312	13150	28142	1607	1106	434	100	411	39	277	215	455	192	70	545	13	73	59	119	23	12	95	13002	1025
广西	50126804	31318824	6734	35347	1611	1193	578122	17162	15721956	31303	3277	18361	362580	1683038	2787	19105	1445	58	1356	6491	469	533	1724	300	370	16933	166	196	136	11	470	251	180185	226	173	41	73199	6252	294	55	36	10	28	5	35	86	17	11	17	29326	10	10	31	22	8	6	17	3762	633
海南	10081232	8498241	4488	17089	654	881	87733	4155	61000	6800	1490	9825	5398	10000	982	8273	774	93	486	1355074	191	234	846	121	371	453	159	86	40	16	302	215	411	169	175	50	157	801	190	18	21	3	5	3	71	42	8	1	10	84	6	2	15	27	2	1	4	2411	75
重庆	32054159	29883369	6297	10032	5625	4913	512933	15901	10616	9558	1394	6396	7757	2408	3233	1546988	2072	775	1393	1458	673	689	550	32	684	690	130	396	150	267	3497	104	802	1149	382	139	145	7660	138	44	51	9	38	12	26	22	35	5	16	20	2	16	6	11	24	10	45	2069	303
四川	83674866	77986638	42993	111280	1604629	6117	182569	3191470	23631	16829	3293	24450	9211	5007	13321	87912	4109	737	9924	2740	23477	1890	1242	159	1269	1224	1216	10630	521	103	1191	322	910	294664	349	454	220	3972	624	123	287	12	163	11	124	60	68	81	61	48	25	59	27	19	87	22	92	1968	232
贵州	38562148	24511882	49780	204962	2901	877	4506912	959302	67845	2710606	931	26817	1650871	46759	214802	1696664	2539	42	2097	144558	961	883	41794	249	607	371367	1442	473	788	18	7085	72	46066	2089	268	126	29766	550322	265	76	71	10	69	9	39	6	40	9	4	1506	11	105	28	8	6	113	65	698234	5951
云南	47209277	31573245	25239	737548	147935	976	1253291	5071002	1209837	68140	2014	19628	8341	218825	1603728	23811	1632981	228	1259419	4652	705203	383569	1437	113	469301	9795	443	304198	146395	53	4061	447	1269	813	119769	598	270	4933	235	39984	43061	15	34314	6	53	43	20776	18	24	418	11	6735	23	39	13	11	25268	23822	901
西藏	3648100	443370	818	25487	3137901	182	1307	3238	468	406	43	722	322	128	2287	2019	149	14	126	40	318	39	30		30	42	3904	997	23	1	2732	7	21	603	12	768	3	125	16	7	63		483	1		1	9	134	15	1		40			10510	3912	1	4204	21
陕西	39528999	39306255	10453	140202	9200	4722	5837	4512	5429	1902	2335	16486	1921	1176	1316	7537	343	817	309	618	156	202	462	13	101	170	1115	129	66	166	844	184	150	428	31	937	57	687	461	18	6	57	12	13	92	48	2	26	82	11	9	1	23	19	32	7	11	431	370
甘肃	25019831	22363438	11946	1342385	519927	3073	3913	2973	2720	1163	528	14291	1192	559	968	7403	218	4249	165	431	144	94	243	33	59	176	652119	84	32	119	33691	118	68	246	19	15807	40	362	308	9	9	16	3	13	62	19	4	20794	13053	6	3	2	6	7	34	10		449	28
青海	5923957	2993534	102447	946273	1509608	312	1129	1137	1028	285	363	7915	281	199	550	11891	64	609	77	89	44	27	107	11	23	65	14459	36	9	7	200362	27	23	187	6	128779	1	64	131	4	5	1		1	35	8	2	1425	205	1		1	2	1	12	2	1	82	10
宁夏	7202654	4612964	9499	2523581	1481	1380	11090	1411	1583	2480	518	28016	587	384	352	3215	124	275	74	226	46	23	129	8	20	80	1324	47	16	37	461	101	50	107	3	138	30	165	238	3	24	6	4	3	29	18		27	93	2	2	2	9	7	5	1	3	145	8
新疆	25852345	10920098	169143	1102928	18276	11624257	12220	7752	5727	1500	1137	20915	1814	1100	959	25496	564	1539636	321	396	411	229	285	33	277	184	72036	112	95	199264	3827	5447	133	953	37	4525	23	526	34105	14	28	50238	6	12301	8024	36	9	821	445	6	3266	2	11	10	8	2	8	326	43
"""

# 1-4, male/female sub-columns for the four leftmost blocks:
# region, then (total, male, female) for 合计 / 汉族 / 蒙古族 / 回族
TSV_A0104_SEX = """\n
全国	1409778724	721416394	688362330	1284446389	657368603	627077786	6290204	3141714	3148490	11377914	5753371	5624543
北京	21893095	11195390	10697705	20845166	10678298	10166868	123340	60036	63304	274112	134701	139411
天津	13866009	7144949	6721060	13422528	6922626	6499902	41736	21204	20532	166920	82799	84121
河北	74610235	37679003	36931232	71389092	36031624	35357468	226047	115516	110531	567106	285361	281745
山西	34915616	17805148	17110468	34793761	17743845	17049916	9434	4891	4543	60803	30673	30130
内蒙古	24049155	12275274	11773881	18935537	9727865	9207672	4247815	2110163	2137652	214918	108676	106242
辽宁	42591407	21263529	21327878	36169617	18007012	18162605	677760	338989	338771	216379	107576	108803
吉林	24073453	12018319	12055134	21985839	10982522	11003317	169449	81081	88368	104595	51410	53185
黑龙江	31850088	15952468	15897620	30728612	15372449	15356163	112210	55563	56647	75464	37675	37789
上海	24870895	12875211	11995684	24471085	12671742	11799343	21097	10297	10800	84925	42842	42083
江苏	84748016	43031586	41716430	84126802	42720406	41406396	21800	10999	10801	140119	71878	68241
浙江	64567588	33680008	30887580	62349874	32459845	29890029	20069	10645	9424	84882	46777	38105
安徽	61027171	31103394	29923777	60594623	30895103	29699520	5809	2911	2898	297740	152843	144897
福建	41540086	21466757	20073329	40418616	20842446	19576170	9154	4934	4220	128591	74461	54130
江西	45188635	23318533	21870102	44969369	23202205	21767164	5244	2673	2571	15923	8801	7122
山东	101527453	51432931	50094522	100622494	50981231	49641263	37654	19360	18294	552215	279413	272802
河南	99365519	49832349	49533170	98210038	49250126	48959912	68220	40264	27956	948553	475552	473001
湖北	57752557	29694718	28057839	54981458	28280322	26701136	13588	6908	6680	76423	39011	37412
湖南	66444864	33995673	32449191	59759648	30546249	29213399	5622	2899	2723	82786	44017	38769
广东	126012510	66873646	59138864	121260372	64136835	57123537	34319	18578	15741	88346	48853	39493
广西	50126804	25916169	24210635	31318824	16298072	15020752	6734	3540	3194	35347	17982	17365
海南	10081232	5345081	4736151	8498241	4516722	3981519	4488	2301	2187	17089	8785	8304
重庆	32054159	16202133	15852026	29883369	15094389	14788980	6297	3315	2982	10032	4979	5053
四川	83674866	42289718	41385148	77986638	39449256	38537382	42993	21799	21194	111280	56045	55235
贵州	38562148	19705293	18856855	24511882	12533161	11978721	49780	27024	22756	204962	104295	100667
云南	47209277	24420924	22788353	31573245	16476357	15096888	25239	13431	11808	737548	370594	366954
西藏	3648100	1913588	1734512	443370	301303	142067	818	564	254	25487	16368	9119
陕西	39528999	20226490	19302509	39306255	20114790	19191465	10453	5323	5130	140202	71226	68976
甘肃	25019831	12700948	12318883	22363438	11378609	10984829	11946	5923	6023	1342385	671003	671382
青海	5923957	3033846	2890111	2993534	1564730	1428804	102447	51547	50900	946273	475381	470892
宁夏	7202654	3668938	3533716	4612964	2365052	2247912	9499	4535	4964	2523581	1270893	1252688
新疆	25852345	13354380	12497965	10920098	5823411	5096687	169143	84501	84642	1102928	562501	540427
"""

# 5-3 各地区家庭户中民族混合户户数 -- region, family households, then (households, % of
# family households) for 单一民族户 / 二个民族户 / 三个民族户 / 四个及以上民族户
TSV_A0503 = """\n
全国	494157423	479763277	97.09	14040196	2.84	340836	0.07	13114	
北京	8230792	7895168	95.92	332294	4.04	3283	0.04	47	
天津	4867116	4771229	98.03	94850	1.95	982	0.02	55	
河北	25429609	24827972	97.63	593805	2.34	7736	0.03	96	
山西	12746142	12717491	99.78	28475	0.22	163		13	
内蒙古	9483957	8373697	88.29	1093463	11.53	16591	0.17	206	
辽宁	17467111	15983981	91.51	1470005	8.42	12958	0.07	167	
吉林	9426822	8935454	94.79	486459	5.16	4837	0.05	72	
黑龙江	13024687	12727295	97.72	295766	2.27	1598	0.01	28	
上海	9644628	9539755	98.91	103734	1.08	1099	0.01	40	
江苏	29910849	29748998	99.46	160078	0.54	1656	0.01	117	
浙江	25008606	24603008	98.38	397474	1.59	7634	0.03	490	
安徽	21910377	21795592	99.48	114341	0.52	419		25	
福建	14371078	14126718	98.30	241158	1.68	3019	0.02	183	
江西	14072847	14009806	99.55	62048	0.44	843	0.01	150	
山东	35184241	35039612	99.59	143177	0.41	1399		53	
河南	31782693	31616628	99.48	165396	0.52	612		57	
湖北	19931045	19480230	97.74	440412	2.21	10228	0.05	175	
湖南	22878336	22137332	96.76	718822	3.14	21808	0.10	374	
广东	42469178	41675124	98.13	775395	1.83	17461	0.04	1198	
广西	16215014	14578426	89.91	1602476	9.88	33295	0.21	817	0.01
海南	2961646	2818348	95.16	140994	4.76	2206	0.07	98	
重庆	12040234	11745054	97.55	282682	2.35	12363	0.10	135	
四川	30756120	30387645	98.80	361379	1.17	6876	0.02	220	
贵州	12696585	10898621	85.84	1704726	13.43	88651	0.70	4587	0.04
云南	15146831	13466436	88.91	1613730	10.65	63898	0.42	2767	0.02
西藏	1014090	988773	97.50	23471	2.31	1718	0.17	128	0.01
陕西	14211344	14172704	99.73	38354	0.27	266		20	
甘肃	8422836	8265160	98.13	154415	1.83	3143	0.04	118	
青海	1965893	1827913	92.98	132497	6.74	5294	0.27	189	0.01
宁夏	2535074	2465995	97.28	68506	2.70	568	0.02	5	
新疆	8351642	8143112	97.50	199814	2.39	8232	0.10	484	0.01
"""

HH_COLS = [("single", "单一民族户"), ("two", "二个民族户"), ("three", "三个民族户"),
           ("four_plus", "四个及以上民族户")]
CHECKS: list[dict] = []


def _chk(name, ok, detail):
    CHECKS.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("  OK   " if ok else "  FAIL ") + name + " :: " + detail)
    return bool(ok)


def rows(tsv: str) -> list[list[str]]:
    return [ln.split("\t") for ln in tsv.strip("\n").split("\n") if ln.strip("\t")]


def I(x):
    """Cell -> int, or None where the source prints an empty cell (a true zero-or-blank)."""
    x = x.strip()
    return int(x) if x else None


def F(x):
    x = x.strip()
    return float(x) if x else None


def region(z: str) -> tuple[str, str]:
    k = "全国" if z == "全国" else prov_key(z)
    return k, ("China" if k == "全国" else prov_en(k))


# ---------------------------------------------------------------- build the long-form blocks
def build():
    # --- 2-1 national by ethnic group -------------------------------------------------
    nat = []
    for r in rows(TSV_A0201):
        z = r[0]
        nat.append({"ethnic_zh": z, "ethnic_en": ETHNIC_EN.get(z, z),
                    "total": I(r[1]), "male": I(r[2]), "female": I(r[3]),
                    "share_pct_of_national": F(r[4]) if len(r) > 4 else None,
                    "recognised_nationality": z not in ("总计", "未定族称人口", "入籍")})
    by_zh = {d["ethnic_zh"]: d for d in nat}
    NAT = by_zh["总计"]["total"]

    # --- 1-4 region x ethnic ----------------------------------------------------------
    sexrows = {r[0]: r for r in rows(TSV_A0104_SEX)}
    reg_eth, reg_tot = [], {}
    for r in rows(TSV_A0104):
        key, en = region(r[0])
        vals = [I(x) for x in r[1:]]
        reg_tot[key] = vals[0]
        sx = sexrows.get(r[0])
        for gi, g in enumerate(A0104_GROUPS):
            rec = {"region_key": key, "region_zh": r[0], "region_en": en,
                   "ethnic_zh": g, "ethnic_en": ETHNIC_EN.get(g, g), "total": vals[gi]}
            if sx and gi < 4:                       # male/female available for the first 4 blocks
                rec["male"], rec["female"] = I(sx[2 + 3 * gi]), I(sx[3 + 3 * gi])
            reg_eth.append(rec)
        # derived roll-up: everything that is not Han and not a residual category
        minority = sum(v or 0 for v in vals[2:57])
        reg_eth.append({"region_key": key, "region_zh": r[0], "region_en": en,
                        "ethnic_zh": "少数民族", "ethnic_en": "Ethnic minorities (55, derived)",
                        "total": minority, "derived": True})

    # --- 5-3 mixed-ethnicity family households ---------------------------------------
    hh = []
    for r in rows(TSV_A0503):
        key, en = region(r[0])
        rec = {"region_key": key, "region_zh": r[0], "region_en": en, "family_households": I(r[1])}
        for i, (slug, zh) in enumerate(HH_COLS):
            rec[f"{slug}_households"] = I(r[2 + 2 * i])
            rec[f"{slug}_pct_of_family_households"] = F(r[3 + 2 * i]) if len(r) > 3 + 2 * i else None
        hh.append(rec)
    return nat, by_zh, NAT, reg_eth, reg_tot, hh


# ---------------------------------------------------------------- reconciliation
def reconcile(nat, by_zh, NAT, reg_eth, reg_tot, hh, cq):
    body = [d for d in nat if d["ethnic_zh"] != "总计"]
    _chk("A0201 printed 总计 equals the published 2020 tabulation total",
         NAT == 1409778724, f"总计 = {NAT:,}")
    for lab, k in (("total", "total"), ("male", "male"), ("female", "female")):
        s = sum(d[k] or 0 for d in body)
        _chk(f"A0201 the 58 group rows sum to the printed 总计 ({lab})", s == by_zh["总计"][k],
             f"{s:,} vs {by_zh['总计'][k]:,}")
    bad = [d["ethnic_zh"] for d in nat if (d["male"] or 0) + (d["female"] or 0) != d["total"]]
    _chk("A0201 male + female == total on every row", not bad, f"{len(nat)} rows, {len(bad)} differ")
    bs = [(d["ethnic_zh"], d["share_pct_of_national"], round(100 * d["total"] / NAT, 2))
          for d in nat if d["share_pct_of_national"] is not None
          and abs(d["share_pct_of_national"] - round(100 * d["total"] / NAT, 2)) > 0.005]
    blanks = [d["ethnic_zh"] for d in nat if d["share_pct_of_national"] is None
              and 100 * d["total"] / NAT >= 0.005]
    _chk("A0201 every printed share == share derived from the printed counts", not bs and not blanks,
         f"{sum(1 for d in nat if d['share_pct_of_national'] is not None)} printed shares match; "
         f"the {sum(1 for d in nat if d['share_pct_of_national'] is None)} blank ones are all "
         f"below 0.005%" + (f"; mismatches {bs[:3]}" if bs else ""))
    _chk("A0201 Han share prints 91.11", by_zh["汉族"]["share_pct_of_national"] == 91.11
         and round(100 * by_zh["汉族"]["total"] / NAT, 2) == 91.11,
         f"Han {by_zh['汉族']['total']:,} / {NAT:,} = "
         f"{round(100 * by_zh['汉族']['total'] / NAT, 2)}% (printed 91.11)")

    # 1-4 double entry: every row sums to its 合计, every column sums to the A0201 national
    idx = {}
    for r in reg_eth:
        if not r.get("derived"):
            idx.setdefault(r["region_key"], {})[r["ethnic_zh"]] = r["total"]
    badr = [k for k, d in idx.items()
            if sum(v or 0 for z, v in d.items() if z != "合计") != d["合计"]]
    _chk("A0104 sum of the 58 ethnic columns == the printed 合计, every region",
         not badr, f"{len(idx)} regions, {len(badr)} differ")
    badc = []
    for g in A0104_GROUPS:
        s = sum((idx[k].get(g) or 0) for k in idx if k != "全国")
        want = by_zh["总计" if g == "合计" else g]["total"]
        if s != want or idx["全国"][g] != want:
            badc.append((g, s, idx["全国"][g], want))
    _chk("A0104 the 31 regions sum to the national row, and the national row == A0201, every group",
         not badc, f"{len(A0104_GROUPS)} columns, {len(badc)} differ" + (f" {badc[:3]}" if badc else ""))
    badmf = [(r["region_key"], r["ethnic_zh"]) for r in reg_eth
             if r.get("male") is not None and r["male"] + r["female"] != r["total"]]
    _chk("A0104 male + female == total on every cell transcribed with a sex split",
         not badmf, f"{sum(1 for r in reg_eth if r.get('male') is not None)} cells, "
                    f"{len(badmf)} differ")
    minor = idx["全国"]["合计"] - idx["全国"]["汉族"]
    m55 = sum(idx["全国"][g] for g in A0104_GROUPS[2:57])
    _chk("2020 minorities (derived): total - Han reconciles with the 55 groups + residuals",
         minor == m55 + idx["全国"]["未定族称人口"] + idx["全国"]["入籍"],
         f"total-Han = {minor:,} = 55 recognised minorities {m55:,} + 未定族称人口 "
         f"{idx['全国']['未定族称人口']:,} + 入籍 {idx['全国']['入籍']:,}")

    # 5-3 households
    badh = [h["region_key"] for h in hh
            if sum(h[f"{s}_households"] or 0 for s, _ in HH_COLS) != h["family_households"]]
    _chk("A0503 single + two + three + four-or-more == family households, every region",
         not badh, f"{len(hh)} regions, {len(badh)} differ")
    s = sum(h["family_households"] for h in hh if h["region_key"] != "全国")
    n = next(h["family_households"] for h in hh if h["region_key"] == "全国")
    _chk("A0503 the 31 regions sum to the national family-household total", s == n,
         f"{s:,} vs {n:,}")
    badhs = []
    for h in hh:
        for slug, _zh in HH_COLS:
            p, d = h[f"{slug}_pct_of_family_households"], round(
                100 * (h[f"{slug}_households"] or 0) / h["family_households"], 2)
            if (p is None and d >= 0.005) or (p is not None and abs(p - d) > 0.005):
                badhs.append((h["region_key"], slug, p, d))
    _chk("A0503 every printed share == share derived from the printed counts", not badhs,
         f"{4 * len(hh)} share cells, {len(badhs)} differ")

    # communiqué cross-check -- a larger base (adds the 2,000,000 servicemen tabulated separately)
    _chk("7th census Communiqué No.2 Han/minority figures sit on a larger base than table 2-1",
         cq["han"] == 1286311334 and cq["minorities"] == 125467390 and cq["han_share_pct"] == 91.11,
         f"communiqué Han {cq['han']:,} ({cq['han_share_pct']}%), minorities {cq['minorities']:,} "
         f"({cq['minority_share_pct']}%) on 1,411,778,724 = 31 regions + servicemen; tabulation base "
         f"is {NAT:,} ({1411778724 - NAT:,} lower), Han {cq['han'] - by_zh['汉族']['total']:,} lower "
         f"-- bases differ, the 91.11% Han share is identical on both")
    return minor, m55


# ---------------------------------------------------------------- change vs 2010 (derived)
def change_vs_2010(nat):
    """Join to the 2010 raw (same lane) on the Chinese group name. Every field here is derived."""
    prev = raw_data("cn_ethnic_2010")
    if not prev:
        return [], "cn_ethnic_2010 raw not present -- 2010/2020 change not computed"
    p = {r["ethnic_zh"]: r["total"] for r in prev["region_ethnic_sex"]
         if r["residence"] == "total" and r["region_key"] == "全国"}
    alias = {"总计": "合计", "未定族称人口": "其他未识别的民族", "入籍": "外国人加入中国籍"}
    out = []
    for d in nat:
        z = d["ethnic_zh"]
        before = p.get(alias.get(z, z))
        if before is None:
            continue
        out.append({"ethnic_zh": z, "ethnic_en": d["ethnic_en"], "pop_2010": before,
                    "pop_2020": d["total"], "change": d["total"] - before,
                    "pct_change": round(100.0 * (d["total"] - before) / before, 2),
                    "derived": True})
    return out, (f"{len(out)} groups joined 2010->2020 on the Chinese name; note the two censuses "
                 f"tabulate slightly different bases (2010: 1,332,810,869; 2020: 1,409,778,724), so "
                 f"the change is 'as tabulated', not a like-for-like demographic rate")


def main():
    print("cn_ethnic_2020 :: 2020 census tabulation (JPG images, transcribed by eye)")
    nat, by_zh, NAT, reg_eth, reg_tot, hh = build()
    print(f"  2-1 national by ethnic group   {len(nat):>5} rows")
    print(f"  1-4 region x ethnic            {len(reg_eth):>5} rows "
          f"({len(reg_tot)} regions x {len(A0104_GROUPS)} groups + a derived 少数民族 row each)")
    print(f"  5-3 mixed-ethnicity households {len(hh):>5} rows")
    cq = communique(2020)
    print("-- reconciliation --")
    minor, m55 = reconcile(nat, by_zh, NAT, reg_eth, reg_tot, hh, cq)
    chg, chg_note = change_vs_2010(nat)
    print(f"  derived change vs 2010: {len(chg)} groups")

    unmapped = sorted({r["ethnic_zh"] for r in reg_eth} - set(ETHNIC_EN) - {"少数民族"})
    _chk("every Chinese group name maps to an official English name", not unmapped,
         f"{len(A0104_GROUPS)} columns, unmapped: {unmapped or 'none'}")

    payload = {
        "census": 2020, "reference_date": "2020-11-01",
        "headline": {"population": NAT, "han": by_zh["汉族"]["total"],
                     "han_share_pct_printed": 91.11,
                     "minorities_incl_residual_derived": minor,
                     "minorities_55_recognised_derived": m55,
                     "communique_han": cq["han"], "communique_minorities": cq["minorities"],
                     "communique_han_share_pct": cq["han_share_pct"],
                     "communique_base_population": 1411778724},
        "national_ethnic": nat,
        # same list under the name pipeline/cn/build/build_ethnicity.py looks for (it accepts
        # "national_by_ethnic" or "national"); aliased here so no builder needs editing.
        "national_by_ethnic": nat,
        "region_ethnic": reg_eth,
        "region_mixed_households": hh,
        "mixed_household_labels": {s: {"zh": z, "en": HH_EN[z]} for s, z in HH_COLS},
        "change_vs_2010_derived": chg,
        "communique": cq,
        "checks": CHECKS,
    }
    sources = [
        src("2020 census 2-1 全国各民族人口及比重", IMG["A0201"], PUB, retrieved=today(),
            method=METHOD, note=PUBLICATION + "; image 476x2127 px, read in three vertical strips"),
        src("2020 census 1-4 各地区分性别、民族的人口", IMG["A0104"], PUB, retrieved=today(),
            method=METHOD, note=PUBLICATION + "; image 15295x1455 px, read as four composite tiles "
                                             "of the 小计 sub-columns (15 groups each) plus the four "
                                             "leftmost blocks in full"),
        src("2020 census 5-3 各地区家庭户中民族混合户户数", IMG["A0503"], PUB, retrieved=today(),
            method=METHOD, note=PUBLICATION + "; image 847x1478 px, read in two strips"),
        src("第七次全国人口普查公报（第二号）, 四、民族人口", GB_BASE + COMMUNIQUE[2020][0], PUB,
            retrieved=today(), method="text",
            note="cross-check only; its figures sit on the 1,411,778,724 base (31 regions + "
                 "servicemen), not the 1,409,778,724 base of the tabulation"),
    ]
    notes = [
        f"Method: {METHOD}. The 2020 tabulation is published only as JPGs; every number in this file "
        f"was read off the image by eye and then reconciled. No figure was adjusted to make a check "
        f"pass -- a failure would be kept and flagged `suspect`.",
        "A0104 (1-4) is a complete 32 x 59 double-entry-checked grid: each region row sums to its "
        "printed 合计 AND each ethnic column sums to the printed national figure in A0201. A single "
        "mis-read digit would break both that cell's row and its column; none did.",
        "Male/female for 1-4 were transcribed only for 合计 / 汉族 / 蒙古族 / 回族 (the four leftmost "
        "blocks); the remaining 55 columns carry the 小计 (total) only.",
        "Empty cells are the source's own blanks (no population printed) and are stored as null, "
        "not 0; they are treated as 0 in the sums, which is what makes the sums balance.",
        "'未定族称人口' (undefined ethnic designation) and '入籍' (naturalised) are census residual "
        "categories, not among the 56 recognised nationalities.",
        "少数民族 rows, minorities_*, and change_vs_2010_derived are DERIVED, not printed.",
        "Communiqué quote (verbatim): " + cq["quote"],
        chg_note,
    ] + [f"CHECK {'PASS' if c['ok'] else 'FAIL'}: {c['check']} -- {c['detail']}" for c in CHECKS]
    if any(not c["ok"] for c in CHECKS):
        payload["suspect"] = True
        notes.insert(0, "SUSPECT: one or more reconciliation checks failed; rows kept unmodified.")

    save_raw("cn_ethnic_2020", payload, sources=sources, notes=notes)
    n = len(nat) + len(reg_eth) + len(hh)
    ckpt_mark("cn_ethnic_2020", ok=all(c["ok"] for c in CHECKS), rows=n,
              note=f"{sum(c['ok'] for c in CHECKS)}/{len(CHECKS)} checks pass")
    print(f"done: {n} rows, {sum(c['ok'] for c in CHECKS)}/{len(CHECKS)} checks pass")


if __name__ == "__main__":
    main()
