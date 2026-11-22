# -*- coding: utf-8 -*-
"""单元测试（仅用标准库 unittest）。

运行：``python -m unittest discover -s tests -v``
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dstfood.cooking import CrockPot, reachable_with  # noqa: E402
from dstfood.formatting import display_width, pad, table  # noqa: E402
from dstfood.luaexpr import compile_lua_test  # noqa: E402
from dstfood.recommend import recommend, score_entity  # noqa: E402
from dstfood.registry import load_registry  # noqa: E402
from dstfood.search import search  # noqa: E402


class TestRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = load_registry()

    def test_counts(self):
        self.assertGreaterEqual(len(self.reg.dishes), 70)
        self.assertGreaterEqual(len(self.reg.ingredients), 90)
        self.assertGreaterEqual(len(self.reg.characters), 18)
        self.assertTrue(self.reg.needs)
        self.assertTrue(self.reg.cooking_values)

    def test_required_fields(self):
        required = {"id", "name_zh", "name_en", "kind", "food_type", "stats",
                    "perish_days", "stack_limit", "edible_type", "effect_tags"}
        for ent in self.reg.entities.values():
            with self.subTest(entity=ent.id):
                self.assertTrue(required <= set(ent.raw), required - set(ent.raw))
                if ent.is_dish:
                    for key in ("cook_tool", "cook_time_seconds", "priority", "test"):
                        self.assertIn(key, ent.raw)
                else:
                    self.assertIn("obtain", ent.raw)

    def test_twelve_food_types(self):
        core = [t["id"] for t in self.reg.food_types["core"]]
        self.assertEqual(len(core), 12)
        self.assertEqual(len(set(core)), 12)

    def test_resolve_by_name_alias_id(self):
        self.assertEqual(self.reg.get("meatballs").id, "meatballs")
        self.assertEqual(self.reg.get("肉丸").id, "meatballs")
        self.assertEqual(self.reg.get("Meatballs").id, "meatballs")
        self.assertEqual(self.reg.get("肉球").id, "meatballs")
        self.assertEqual(self.reg.get("蜂蜜火腿").id, "honeyham")

    def test_every_favorite_food_exists(self):
        for char in self.reg.characters.values():
            fav = char.raw.get("favorite_food")
            if fav is None:
                continue
            with self.subTest(char=char.id):
                self.assertIn(fav, self.reg.entities)
                self.assertAlmostEqual(
                    self.reg.entities[fav].stats["hunger"] * char.raw["affinity_multiplier"]
                    - self.reg.entities[fav].stats["hunger"],
                    15.0,
                    places=6,
                )


class TestLuaExpression(unittest.TestCase):
    def test_simple(self):
        t = compile_lua_test("tags.meat and tags.meat >= 3 and not tags.inedible")
        self.assertTrue(t({"meat": 3}, {"meat": 3}))
        self.assertFalse(t({"meat": 3}, {"meat": 3, "inedible": 1}))
        self.assertFalse(t({"meat": 1}, {"meat": 1}))

    def test_name_counting(self):
        t = compile_lua_test(
            "((names.potato and names.potato > 1) or "
            "(names.potato_cooked and names.potato_cooked > 1) or "
            "(names.potato and names.potato_cooked)) and names.garlic"
        )
        self.assertTrue(t({"potato": 2, "garlic": 1}, {}))
        self.assertTrue(t({"potato": 1, "potato_cooked": 1, "garlic": 1}, {}))
        self.assertFalse(t({"potato": 1, "garlic": 1}, {}))

    def test_literal_true(self):
        t = compile_lua_test("true")
        self.assertTrue(t({}, {}))

    def test_rejects_unsafe(self):
        with self.assertRaises(Exception):
            compile_lua_test("__import__('os').system('echo hi')")


class TestCooking(unittest.TestCase):
    """用游戏里公认的结果做回归测试。"""

    @classmethod
    def setUpClass(cls):
        cls.reg = load_registry()
        cls.pot = CrockPot(cls.reg)

    CASES = [
        (["meat"] * 4, "bonestew"),                       # 4 大肉 = 肉汤（优先级压过肉丸）
        (["meat"] * 3 + ["berries"], "bonestew"),
        (["egg"] * 2 + ["meat"] * 2, "baconeggs"),        # 培根煎蛋
        (["honey"] + ["meat"] * 3, "honeyham"),           # 蜂蜜火腿
        (["honey", "smallmeat", "smallmeat", "berries"], "honeynuggets"),
        (["monstermeat"] * 4, "monsterlasagna"),          # 4 怪物肉 = 怪物千层面
        (["twigs"] * 4, "beefalofeed"),                   # 4 树枝 = 蒸树枝
        (["ice", "butter", "honey", "berries"], "icecream"),
        (["dragonfruit"] + ["twigs"] * 3, "dragonpie"),
        (["berries"] * 4, "jammypreserves"),              # 4 浆果 = 果酱
        (["corn"] * 3 + ["berries"], "ratatouille"),
        (["honey"] * 4, "taffy"),                         # 4 蜂蜜 = 太妃糖
        (["fishmeat_small"] * 4, "meatballs"),
    ]

    def test_known_combos(self):
        for combo, expected in self.CASES:
            with self.subTest(combo=combo):
                result = self.pot.evaluate(combo)
                self.assertIn(expected, [e.id for e in result.candidates])

    def test_empty_pot_is_wetgoop(self):
        result = self.pot.evaluate([])
        self.assertEqual([e.id for e in result.candidates], ["wetgoop"])

    def test_inedible_blocks_meatballs(self):
        result = self.pot.evaluate(["meat", "twigs", "twigs", "twigs"])
        self.assertNotIn("meatballs", [e.id for e in result.candidates])

    def test_priority_tie_detected(self):
        # 鱼 + 蛙腿 + 玉米 + 树枝 同时满足 Fishsticks(10) 与 Fish Tacos(10)
        result = self.pot.evaluate(["fishmeat", "froglegs", "corn", "twigs"])
        ids = {e.id for e in result.candidates}
        self.assertTrue({"fishsticks", "fishtacos"} <= ids, ids)
        self.assertTrue(result.is_tie)

    def test_portable_cooker_has_warly_recipes(self):
        portable = CrockPot(self.reg, "portablecookpot")
        self.assertIn("moqueca", {e.id for e in portable._recipes and [e for e, _ in portable._recipes]})
        self.assertNotIn("moqueca", {e.id for e, _ in self.pot._recipes})

    def test_reverse_solution_valid(self):
        for dish_id in ("dragonpie", "meatballs", "butterflymuffin", "moqueca"):
            with self.subTest(dish=dish_id):
                pot = (
                    CrockPot(self.reg, "portablecookpot")
                    if self.reg.dishes[dish_id]["cook_station"] == "portablecookpot"
                    else self.pot
                )
                combos = pot.find_ingredient_sets(dish_id, limit=3)
                self.assertTrue(combos)
                for combo in combos:
                    self.assertTrue(pot.produces(combo, dish_id), combo)

    def test_reachable(self):
        ok, missing = reachable_with(
            self.pot, "meatballs", ["meat", "meat", "berries", "ice"]
        )
        self.assertTrue(ok)
        self.assertEqual(missing, [])
        # 树枝属于「不可食用」，放进锅里会让肉丸配方不成立
        ok, missing = reachable_with(
            self.pot, "meatballs", ["meat", "berries", "twigs", "ice"]
        )
        self.assertFalse(ok)
        self.assertTrue(missing)
        ok, missing = reachable_with(
            self.pot, "dragonpie", ["meat", "berries", "twigs", "ice"]
        )
        self.assertFalse(ok)
        self.assertIn("dragonfruit", missing)


class TestSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = load_registry()

    def test_exact(self):
        self.assertEqual(search(self.reg, "meatballs")[0].entity.id, "meatballs")
        self.assertEqual(search(self.reg, "肉丸")[0].entity.id, "meatballs")
        self.assertEqual(search(self.reg, "肉球")[0].entity.id, "meatballs")

    def test_english_case_insensitive(self):
        self.assertEqual(search(self.reg, "DRAGONPIE")[0].entity.id, "dragonpie")

    def test_typo_tolerated(self):
        hits = search(self.reg, "dragonpi")
        self.assertEqual(hits[0].entity.id, "dragonpie")

    def test_kind_filter(self):
        hits = search(self.reg, "肉", kind="dish", limit=5)
        self.assertTrue(all(h.entity.is_dish for h in hits))

    def test_chinese_and_english_both_work(self):
        for query in ("蜂蜜火腿", "honeyham", "Honey Ham"):
            with self.subTest(query=query):
                self.assertEqual(search(self.reg, query)[0].entity.id, "honeyham")


class TestRecommend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = load_registry()
        cls.pot = CrockPot(cls.reg)

    def test_multiple_effect_types_answer_one_need(self):
        """「回复生命」既能由高生命料理满足，也能由彩虹糖豆的持续回血满足。"""
        need = self.reg.need("回复生命")
        self.assertIsNotNone(need)
        results = recommend(self.reg, needs=[need], pot=self.pot, top=40)
        ids = [s.entity.id for s in results]
        self.assertIn("jellybean", ids)      # 持续回复生命
        self.assertIn("mandrakesoup", ids)   # 高额直接回复
        self.assertLess(ids.index("mandrakesoup"), 60)

    def test_effects_mapping_has_two_entries(self):
        need = self.reg.need("heal")
        self.assertEqual(
            {e["effect"] for e in need.effects},
            {"health_value", "health_regen"},
        )

    def test_character_favorite_bonus(self):
        wendy = self.reg.character("温蒂")
        bananapop = self.reg.entities["bananapop"]
        base = score_entity(bananapop, registry=self.reg, pot=self.pot)
        with_char = score_entity(
            bananapop, registry=self.reg, pot=self.pot, character=wendy
        )
        self.assertGreater(with_char.score, base.score)

    def test_diet_filter_wigfrid(self):
        wigfrid = self.reg.character("薇格弗德")
        results = recommend(self.reg, character=wigfrid, pot=self.pot, top=200)
        types = {s.entity.get("food_type") for s in results}
        self.assertTrue(types <= {"MEAT", "GOODIES"}, types)

    def test_diet_filter_wurt(self):
        wurt = self.reg.character("沃特")
        results = recommend(self.reg, character=wurt, pot=self.pot, top=200)
        self.assertNotIn("MEAT", {s.entity.get("food_type") for s in results})
        self.assertIn("durian", [s.entity.id for s in results])

    def test_have_is_only_a_ranking_hint(self):
        """已有食材只加分，不过滤——没有食材的条目仍然会出现。"""
        results = recommend(
            self.reg, needs=[self.reg.need("heal")], have=["meat"], pot=self.pot, top=20
        )
        self.assertTrue(results)
        self.assertTrue(any(s.achievable is False for s in results))

    def test_combinations_from_inventory(self):
        from dstfood.recommend import recommend_combinations

        combos = recommend_combinations(
            self.reg, self.pot, {"meat": 3, "berries": 1}, top=5
        )
        self.assertTrue(combos)
        self.assertEqual(combos[0].dish.id, "bonestew")


class TestFormatting(unittest.TestCase):
    def test_display_width(self):
        self.assertEqual(display_width("abc"), 3)
        self.assertEqual(display_width("肉丸"), 4)
        self.assertEqual(display_width("a肉"), 3)

    def test_pad(self):
        self.assertEqual(pad("肉", 4), "肉  ")
        self.assertEqual(pad("肉", 4, "right"), "  肉")

    def test_table_alignment(self):
        text = table(["名称", "值"], [["肉丸", 1]], ["left", "right"])
        lines = text.splitlines()
        self.assertEqual(len(lines), 3)


class TestCLI(unittest.TestCase):
    def test_main_returns_zero(self):
        from dstfood.cli import main

        for argv in (
            ["characters"],
            ["needs"],
            ["search", "肉丸"],
            ["show", "honey"],
            ["cook", "肉", "肉", "肉", "肉"],
            ["list", "--kind", "dish"],
        ):
            with self.subTest(argv=argv):
                self.assertEqual(main(argv), 0)

    def test_unknown_name_returns_nonzero(self):
        from dstfood.cli import main

        self.assertEqual(main(["show", "这不是一个食物"]), 1)


class TestRequirements(unittest.TestCase):
    """配方需求解析：缺口要用「蔬菜 ≥1.5」表达，而不是「两根胡萝卜」。"""

    @classmethod
    def setUpClass(cls):
        cls.reg = load_registry()
        cls.pot = CrockPot(cls.reg)

    def test_named_and_tags(self):
        from dstfood.cooking import describe_requirements

        reqs = describe_requirements(self.pot, "surfnturf")
        self.assertIn("肉 ≥2.5", reqs)
        self.assertIn("鱼 ≥1.5", reqs)
        self.assertIn("不含冰", reqs)

    def test_strict_operator_kept(self):
        from dstfood.cooking import describe_requirements

        self.assertIn("肉 >1.5", describe_requirements(self.pot, "honeyham"))

    def test_negation_not_treated_as_minimum(self):
        from dstfood.cooking import recipe_requirements

        req = recipe_requirements(self.pot, "dragonpie")
        self.assertIn("meat", req["forbidden"])
        self.assertNotIn("meat", req["min_tags"])

    def test_missing_is_value_based(self):
        from dstfood.cooking import missing_requirements

        # 需要 2 单位蔬菜时，不应该报"两个胡萝卜"
        missing = missing_requirements(self.pot, "figatoni", [])
        self.assertIn("蔬菜 ≥2", missing)
        self.assertFalse(any("胡萝卜" in m for m in missing), missing)
        # 手上有胡萝卜时只报差额
        missing = missing_requirements(self.pot, "figatoni", ["carrot"])
        self.assertTrue(
            any(m.startswith("蔬菜 ≥2") and "现有 1" in m for m in missing), missing
        )

    def test_named_requirement_still_specific(self):
        from dstfood.cooking import missing_requirements

        self.assertEqual(missing_requirements(self.pot, "mandrakesoup", []), ["曼德拉草"])


class TestService(unittest.TestCase):
    """图形界面用的服务层（Web 与 tkinter 共用）。"""

    @classmethod
    def setUpClass(cls):
        from dstfood.service import Service

        cls.svc = Service(load_registry())

    def test_meta_shape(self):
        meta = self.svc.meta()
        self.assertGreaterEqual(len(meta["needs"]), 10)
        self.assertEqual(len(meta["characters"]), 19)
        self.assertIn("categories", meta)
        self.assertTrue(meta["categories"])
        self.assertEqual(meta["max_slots"], 4)

    def test_ingredients_are_cookable(self):
        items = self.svc.ingredients()
        self.assertGreaterEqual(len(items), 90)
        self.assertTrue(all("name_zh" in x for x in items))

    def test_search_marks_need(self):
        data = self.svc.search("回血")
        self.assertEqual(data["need"]["id"], "heal")
        data = self.svc.search("肉丸")
        self.assertEqual(data["hits"][0]["id"], "meatballs")

    def test_detail_has_recipes(self):
        data = self.svc.detail("dragonpie")
        self.assertIsNotNone(data)
        self.assertTrue(data["recipes"])
        self.assertIn("dragonfruit", data["test"])

    def test_detail_and_cards_carry_wiki_link(self):
        detail = self.svc.detail("honeyham")
        self.assertEqual(detail["wiki"]["kind"], "page")
        self.assertIn("wiki/", detail["wiki"]["url"])
        cards = self.svc.browse(kind="dish", limit=5)["items"]
        self.assertTrue(all(c["wiki"] and c["wiki"]["url"] for c in cards))

    def test_cook_payload(self):
        data = self.svc.cook(["肉", "肉", "肉", "肉"])
        self.assertEqual([c["id"] for c in data["candidates"]], ["bonestew"])
        self.assertEqual(data["empty_slots"], 0)
        self.assertTrue(data["tags"])

    def test_cook_unknown_names(self):
        data = self.svc.cook(["这不是食材"])
        self.assertEqual(data["unknown"], ["这不是食材"])
        self.assertEqual([c["id"] for c in data["candidates"]], ["wetgoop"])

    def test_recommend_payload(self):
        data = self.svc.recommend(needs=["heal"], top=5)
        self.assertEqual(len(data["results"]), 5)
        ids = [r["entity"]["id"] for r in data["results"]]
        self.assertIn("jellybean", [r["entity"]["id"] for r in
                                    self.svc.recommend(needs=["heal"], top=40)["results"]])
        self.assertTrue(all("reasons" in r for r in data["results"]))

    def test_combos_payload(self):
        data = self.svc.combos(["meat", "meat", "meat", "berries"])
        self.assertTrue(data["results"])
        self.assertEqual(data["results"][0]["entity"]["id"], "bonestew")
        self.assertIn("×", data["results"][0]["combo"]["text"])

    def test_browse_filters(self):
        data = self.svc.browse(kind="dish", sort="health", limit=5)
        self.assertGreater(data["total"], 60)
        self.assertTrue(all(x["kind"] == "dish" for x in data["items"]))

    def test_browse_query_and_extra_filters(self):
        base = self.svc.browse(limit=400)["total"]
        self.assertEqual(base, 190)
        veg = self.svc.browse(diet="veg", limit=400)["total"]
        meat = self.svc.browse(diet="meat", limit=400)["total"]
        self.assertEqual(veg + meat, base)
        self.assertGreater(veg, meat)
        effect = self.svc.browse(effect="yes", limit=400)["total"]
        none = self.svc.browse(effect="no", limit=400)["total"]
        self.assertEqual(effect + none, base)
        hits = self.svc.browse(query="蜂蜜", limit=10)["items"]
        self.assertTrue(hits)
        self.assertTrue(all("蜂" in h["name_zh"] for h in hits))
        # 英文也能搜到
        self.assertTrue(self.svc.browse(query="honey", limit=10)["total"] >= 3)

    def test_combos_use_requirement_wording(self):
        data = self.svc.combos(["meat", "meat", "meat", "berries"])
        self.assertTrue(data["results"])


class TestWebApi(unittest.TestCase):
    """本地 Web 界面的 HTTP 接口。"""

    @classmethod
    def setUpClass(cls):
        import threading

        from dstfood.service import Service
        from dstfood.webui import make_server

        cls.server = make_server("127.0.0.1", 0, Service(load_registry()))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def _call(self, path, body=None):
        import json
        import urllib.request

        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(self.base + path, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_meta(self):
        status, data = self._call("/api/meta")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(data["counts"]["dishes"], 70)

    def test_cook(self):
        status, data = self._call(
            "/api/cook", {"names": ["肉", "浆果", "蜂蜜", "树枝"]}
        )
        self.assertEqual(status, 200)
        self.assertEqual([c["id"] for c in data["candidates"]], ["kabobs"])

    def test_recommend(self):
        status, data = self._call(
            "/api/recommend",
            {"character": "wilson", "needs": ["heal"], "have": ["浆果"], "top": 3},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(data["results"]), 3)

    def test_static_files(self):
        import urllib.request

        for path, needle in (("/", b"<title>"), ("/app.js", b"function"),
                             ("/style.css", b"--accent")):
            with urllib.request.urlopen(self.base + path, timeout=10) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn(needle, resp.read())

    def test_404(self):
        import urllib.error

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._call("/api/detail?id=__missing__")
        self.assertEqual(ctx.exception.code, 404)


class TestWikiLinks(unittest.TestCase):
    """每个条目都应有可点的中文 Wiki 链接。"""

    @classmethod
    def setUpClass(cls):
        cls.reg = load_registry()

    def test_every_entity_has_a_link(self):
        for ent in self.reg.entities.values():
            with self.subTest(entity=ent.id):
                wiki = self.reg.wiki_for(ent)
                self.assertIsNotNone(wiki)
                self.assertTrue(wiki["url"].startswith("https://"))
                self.assertIn(wiki["kind"], {"page", "search"})

    def test_known_page(self):
        wiki = self.reg.wiki_for("meatballs")
        self.assertEqual(wiki["kind"], "page")
        self.assertEqual(wiki["title"], "肉丸")
        self.assertEqual(
            wiki["url"],
            "https://dontstarve.wiki.gg/zh/wiki/%E8%82%89%E4%B8%B8",
        )

    def test_page_coverage(self):
        pages = [
            e.id for e in self.reg.entities.values()
            if self.reg.wiki_for(e)["kind"] == "page"
        ]
        self.assertGreaterEqual(len(pages), 140)

    def test_search_fallback_shape(self):
        fallbacks = [
            e for e in self.reg.entities.values()
            if self.reg.wiki_for(e)["kind"] == "search"
        ]
        for ent in fallbacks[:5]:
            with self.subTest(entity=ent.id):
                self.assertIn("search=", self.reg.wiki_for(ent)["url"])

    def test_lookup_by_id_string(self):
        wiki = self.reg.wiki_for("honeyham")
        self.assertEqual(wiki["kind"], "page")
        self.assertEqual(wiki["title"], "蜜汁火腿")


class TestImportEntries(unittest.TestCase):
    """录入脚本：校验 → 落盘 → 重建 → 新条目真的能用。"""

    SAMPLE = {
        "meta": {"title": "测试批次", "source": "测试", "note": "测试用"},
        "ingredients": [{
            "id": "moonberry",
            "name_zh": "月亮浆果",
            "name_en": "Moonberry",
            "food_type": "FRUIT",
            "ingredient_category": "水果类",
            "stats": {"hunger": 12.5, "sanity": 5, "health": 3},
            "perish_days": 6,
            "stack_limit": 40,
            "edible_type": "生食",
            "cook_values": {"fruit": 1.0},
            "obtain": "月岛夜间采集",
            "cook_tool": "营火",
            "rarity": 3,
            "aliases": ["月莓"],
        }],
        "dishes": [{
            "id": "moonberry_pie",
            "name_zh": "月亮浆果派",
            "name_en": "Moonberry Pie",
            "food_type": "VEGGIE",
            "stats": {"hunger": 75, "sanity": 20, "health": 30},
            "perish_days": 10,
            "cook_station": "crockpot",
            "cook_time_seconds": 40,
            "priority": 15,
            "test": "names.moonberry and tags.fruit >= 1.5 and not tags.meat",
            "recipe_hint": "月亮浆果 ×1 + 水果 ≥1.5，且不含肉",
        }],
    }

    @classmethod
    def setUpClass(cls):
        import json
        import shutil
        import tempfile

        sys.path.insert(0, str(ROOT / "tools"))
        import import_entries

        cls.import_entries = import_entries
        cls.tmp = Path(tempfile.mkdtemp(prefix="dst-import-test-"))
        cls.data_dir = cls.tmp / "data"
        shutil.copytree(ROOT / "data", cls.data_dir)

        cls.sample_path = cls.tmp / "sample.json"
        cls.sample_path.write_text(
            json.dumps(cls.SAMPLE, ensure_ascii=False), encoding="utf-8"
        )
        cls.rc, cls.out = cls._run_import(cls.sample_path, apply=True, name="test-batch")
        cls.reg = load_registry(cls.data_dir)

    @classmethod
    def tearDownClass(cls):
        import shutil

        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def _run_import(cls, path, *, apply=False, overwrite=False, name=None,
                    build=True, strict=False):
        """调用导入脚本并吞掉它的控制台输出。"""
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cls.import_entries.import_file(
                Path(path), data_dir=cls.data_dir, apply=apply,
                overwrite=overwrite, name=name, build=build, strict=strict,
            )
        return rc, buf.getvalue()

    def _write(self, name, payload):
        import json

        path = self.tmp / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    # -- 正常流程 ---------------------------------------------------------
    def test_import_succeeds(self):
        self.assertEqual(self.rc, 0, self.out)
        self.assertIn("导入完成", self.out)

    def test_custom_file_written(self):
        path = self.data_dir / "custom" / "test-batch.json"
        self.assertTrue(path.is_file())
        self.assertIn('"moonberry"', path.read_text(encoding="utf-8"))

    def test_ingredient_added_with_cook_values(self):
        self.assertIn("moonberry", self.reg.entities)
        ent = self.reg.entities["moonberry"]
        self.assertEqual(ent.cook_values, {"fruit": 1.0})
        self.assertEqual(ent.name_zh, "月亮浆果")
        self.assertEqual(ent.get("rarity"), 3)

    def test_dish_added_and_cookable(self):
        dish = self.reg.entities["moonberry_pie"]
        self.assertEqual(dish.get("priority"), 15)
        self.assertEqual(dish.get("cook_time_seconds"), 40)
        pot = CrockPot(self.reg)
        combos = pot.find_ingredient_sets("moonberry_pie", limit=1)
        self.assertTrue(combos, "新料理应能反解出配方")
        self.assertTrue(pot.produces(combos[0], "moonberry_pie"))

    def test_alias_registered(self):
        self.assertEqual(self.reg.get("月莓").id, "moonberry")
        self.assertEqual(self.reg.get("月亮浆果派").id, "moonberry_pie")

    # -- 拒绝错误输入 -----------------------------------------------------
    def test_bad_file_is_rejected(self):
        bad = {
            "meta": {"title": "坏样本"},
            "ingredients": [{
                "id": "Bad-ID", "name_zh": "坏条目", "food_type": "MEATBALL",
                "stats": {"hunger": 1, "sanity": 0, "health": 0},
                "perish_days": -1, "stack_limit": 0, "obtain": "",
                "cook_values": {"veggies": 1},
            }],
            "dishes": [{
                "id": "bad_dish", "name_zh": "坏料理", "food_type": "VEGGIE",
                "stats": {"hunger": 1, "sanity": 0, "health": 0},
                "test": "tags.meat >>> 3",
            }],
        }
        rc, out = self._run_import(self._write("bad.json", bad), build=False)
        self.assertEqual(rc, 1)
        self.assertIn("不是合法的食物值标签", out)
        self.assertIn("test 无法解析", out)
        self.assertFalse((self.data_dir / "custom" / "坏样本.json").exists())

    def test_duplicate_id_needs_overwrite(self):
        dup = {"meta": {"title": "重复"}, "ingredients": [{
            "id": "meat", "name_zh": "大肉", "name_en": "Meat",
            "food_type": "MEAT", "stats": {"hunger": 25, "sanity": -10, "health": 1},
            "perish_days": 6, "stack_limit": 20, "obtain": "测试",
            "cook_values": {"meat": 1},
        }]}
        path = self._write("dup.json", dup)
        rc, out = self._run_import(path, build=False)
        self.assertEqual(rc, 1)
        self.assertIn("已存在同 id 条目", out)
        rc, _ = self._run_import(path, overwrite=True, build=False)
        self.assertEqual(rc, 0)

    def test_missing_required_fields(self):
        bad = {"meta": {}, "ingredients": [{"id": "no_name"}]}
        rc, out = self._run_import(self._write("noname.json", bad), build=False)
        self.assertEqual(rc, 1)
        self.assertIn("缺少 name_zh", out)
        self.assertIn("缺少 obtain", out)

    def test_template_is_importable_shape(self):
        tpl = self.import_entries.build_template()
        self.assertEqual(tpl["ingredients"], [])
        self.assertEqual(tpl["dishes"], [])
        self.assertIn("_examples", tpl)
        self.assertIn("test", tpl["_examples"]["dishes"][0])
        # 模板本身不该被当成条目导入
        path = self.tmp / "_TEMPLATE.json"
        path.write_text(__import__("json").dumps(tpl, ensure_ascii=False),
                        encoding="utf-8")
        rc, _ = self._run_import(path, build=False)
        self.assertEqual(rc, 1, "空模板应当报告没有可导入条目")


if __name__ == "__main__":
    unittest.main(verbosity=2)