"""cn_ethnic_languages -- the MoE 中国语言文字概况 family cross-check parser -- hermetic tests (no network).

The 2021 edition printed the 语言的系属 classification as ONE paragraph; the edition MoE re-issued on its disclosure pages
(page dated 2026-11-20, the old URL answers 404) prints one paragraph per family, where the first line alone lists no
languages. Covers: both layouts parse to the same 58 language->family entries; the section stops before unrelated text;
a branch that names its own family (南亚语系孟高棉语族) takes that family; a parse far below 58 fails loudly.
Run:  python3 -m pytest -q tests/test_cn_ethnic_languages_moe.py   (from the repo root)
"""
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "pipeline", "cn", "sources", "cn_ethnic_languages.py")
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "pipeline"))

_spec = importlib.util.spec_from_file_location("cn_ethnic_languages_under_test", SRC)
cel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cel)

# The official classification text (2026 edition wording), one paragraph per family.
FAMILIES = "从语言的系属来看，我国56个民族使用的语言分别属于五大语系：汉藏语系、阿尔泰语系、南岛语系、南亚语系和印欧语系。"
SINO = ("汉藏语系分为汉语和藏缅语族、侗台语族、苗瑶语族。属于藏缅语族的有藏、嘉戎、门巴、仓洛、珞巴、羌、普米、独龙、景颇、彝、"
        "傈僳、哈尼、拉祜、白、纳西、基诺、怒苏、阿侬、柔若、土家、载瓦、阿昌等语言；属于苗瑶语族的有苗、布努、勉等语言；"
        "属于壮侗语族的有壮、布依、傣、侗、水、仫佬、毛南、拉珈、黎、仡佬等语言。")
ALTAIC = ("阿尔泰语系分为蒙古、突厥、满-通古斯三个语族。属于蒙古语族的有蒙古、达斡尔、东乡、东部裕固、土、保安等语言；"
          "属于突厥语族的有维吾尔、哈萨克、柯尔克孜、乌孜别克、塔塔尔、撒拉、西部裕固、图瓦等语言；"
          "属于满-通古斯语族的有满、锡伯、赫哲、鄂温克、鄂伦春等语言。")
REST = ("属于南岛语系的是台湾高山族诸语言，还有海南回族的回辉话。属于南亚语系孟高棉语族的有佤、德昂、布朗、克木等语言。"
        "属于印欧语系的是属斯拉夫语族的俄语和属伊朗语族的塔吉克语。朝鲜语的系属尚未取得统一意见。")
SCRIPTS = "我国有约30种文字。汉字是记录汉语的文字。"

LAYOUT_2026 = "\n".join(["二、汉语方言", "汉语方言通常分为十大方言。", "三、语言的系属",
                         FAMILIES, SINO, ALTAIC, REST, "四、文字", SCRIPTS])
LAYOUT_2021 = "\n".join(["汉语方言通常分为十大方言。", FAMILIES + SINO + ALTAIC + REST, SCRIPTS])   # no numbered headings


class MoeClassification(unittest.TestCase):
    def test_both_layouts_give_the_same_58_entries(self):
        new, _ = cel.moe_family_index(LAYOUT_2026)
        old, _ = cel.moe_family_index(LAYOUT_2021)
        self.assertEqual(len(new), 58)
        self.assertEqual(new, old)

    def test_the_first_line_alone_lists_nothing(self):
        # what the old one-line reader saw on the 2026 page: 0 entries, now refused instead of saved
        only_first = "\n".join(["三、语言的系属", FAMILIES, "四、文字", SCRIPTS])
        self.assertEqual(len(cel.moe_family_index(only_first)[0]), 0)
        with self.assertRaises(RuntimeError):
            cel.moe_index(only_first)

    def test_section_stops_before_unrelated_text(self):
        for text in (LAYOUT_2026, LAYOUT_2021):
            para = cel.moe_classification_text(text)
            self.assertTrue(para.startswith("从语言的系属来看"))
            self.assertTrue(para.endswith("朝鲜语的系属尚未取得统一意见。"))
            self.assertNotIn("约30种文字", para)
            self.assertNotIn("十大方言", para)

    def test_the_cross_check_row_the_site_uses(self):
        idx, _ = cel.moe_index(LAYOUT_2026)
        self.assertEqual(idx["达斡尔"], ("阿尔泰语系", "蒙古语族"))     # NEAC is silent for 达斡尔族
        self.assertEqual(idx["满"], ("阿尔泰语系", "满-通古斯语族"))
        self.assertEqual(idx["藏"], ("汉藏语系", "藏缅语族"))

    def test_a_branch_naming_its_own_family_takes_it(self):
        idx, _ = cel.moe_family_index(LAYOUT_2026)
        for stem in ("佤", "德昂", "布朗", "克木"):
            self.assertEqual(idx[stem], ("南亚语系", "孟高棉语族"))     # was filed under 南岛语系 (the family named last)

    def test_missing_section_fails_loudly(self):
        self.assertEqual(cel.moe_classification_text(SCRIPTS), "")
        with self.assertRaises(RuntimeError):
            cel.moe_index(SCRIPTS)

    def test_points_at_the_live_edition(self):
        self.assertIn("/jyb_xxgk/", cel.MOE_OVERVIEW)
        self.assertNotEqual(cel.MOE_OVERVIEW, cel.MOE_OVERVIEW_2021)


class NeacIndexGuard(unittest.TestCase):
    """2026-12-17: the NEAC index answered a bot-detection script page and the run saved a 0-row file."""
    BOT_PAGE = ("<html><body><script>const botdPromise = import('/botd01989834.js').then((Botd) => Botd.load())"
                "</script></body></html>")

    def test_a_bot_check_page_stops_the_run(self):
        with self.assertRaises(RuntimeError) as cm:
            cel.refuse_thin_index(0, self.BOT_PAGE)
        self.assertIn("bot-detection", str(cm.exception))
        self.assertIn("nothing saved", str(cm.exception))

    def test_a_thin_index_stops_the_run(self):
        with self.assertRaises(RuntimeError) as cm:
            cel.refuse_thin_index(12, "<html><a href='/seac/ztzl/mgz/gk.shtml'>蒙古族</a></html>")
        self.assertIn("layout", str(cm.exception))

    def test_a_full_index_passes(self):
        self.assertIsNone(cel.refuse_thin_index(56, "<html>...</html>"))


if __name__ == "__main__":
    unittest.main()
