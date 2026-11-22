# -*- coding: utf-8 -*-
"""命令行界面。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .cooking import CrockPot, MAX_SLOTS
from .formatting import (
    format_entity_card,
    format_perish,
    sign,
    table,
)
from .registry import Registry, load_registry, normalize
from .search import search

BANNER = f"""\
==============================================================
 《饥荒：联机版》食谱管理工具  v{__version__}
 纯 Python 标准库实现 · 数据库 {{count}} 条 · 烹饪判定与游戏脚本一致
=============================================================="""


def _ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # pragma: no cover - 非标准流
            pass
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:  # pragma: no cover - 非标准流
        pass


def _split_multi(values: Sequence[str] | None) -> list[str]:
    out: list[str] = []
    for value in values or ():
        for piece in str(value).replace("，", ",").split(","):
            piece = piece.strip()
            if piece:
                out.append(piece)
    return out


def _resolve_ids(registry: Registry, names: Sequence[str]) -> tuple[list[str], list[str]]:
    """把用户输入的名字解析成实体 id，返回 (命中, 未命中)。"""
    ids: list[str] = []
    missing: list[str] = []
    for name in names:
        ent = registry.get(name)
        if ent is None:
            hits = search(registry, name, limit=1)
            if hits:
                ent = hits[0].entity
        if ent is None:
            missing.append(name)
        else:
            ids.append(ent.id)
    return ids, missing


# ---------------------------------------------------------------------------
# 各子命令
# ---------------------------------------------------------------------------

def cmd_search(registry: Registry, args: argparse.Namespace) -> int:
    hits = search(
        registry,
        args.query,
        kind=args.kind,
        food_type=args.type,
        category=args.category,
        limit=args.limit,
    )
    need = registry.need(args.query)
    if need is not None:
        print(f"「{args.query}」是一个**需求**而不是某个具体食物。")
        print(f"  想看能满足它的食物：python main.py recommend --need {need.id}")
        effects = "、".join(
            registry.effects.get(s["effect"], {}).get("name_zh", s["effect"])
            for s in need.effects
        )
        if effects:
            print(f"  它对应这些效果：{effects}")
        print()
    if not hits:
        if need is None:
            print(f"没有找到与「{args.query}」匹配的条目。")
            print("提示：支持中文名、英文名、英文 id 与常见口语别名。")
        return 1

    if args.json:
        print(json.dumps(
            [
                {"id": h.entity.id, "name_zh": h.entity.name_zh,
                 "name_en": h.entity.name_en, "kind": h.entity.kind,
                 "score": round(h.score, 4), "matched": h.matched_field}
                for h in hits
            ], ensure_ascii=False, indent=2))
        return 0

    rows = []
    for h in hits:
        e = h.entity
        stats = f"{e.hunger:g}/{sign(e.sanity)}/{sign(e.health)}"
        row = [
            e.name_zh,
            e.name_en,
            e.id,
            "料理" if e.is_dish else "食材",
            stats,
            format_perish(e.perish),
            f"{h.score:.2f}",
        ]
        if args.links:
            wiki = registry.wiki_for(e)
            row.append(wiki["url"] if wiki else "-")
        rows.append(row)
    headers = ["中文名", "英文名", "代码 ID", "类别", "饱食/理智/生命", "保质期", "匹配度"]
    aligns = ["left", "left", "left", "center", "center", "center", "right"]
    if args.links:
        headers.append("中文 Wiki")
        aligns.append("left")
    print(table(headers, rows, aligns))
    if len(hits) == 1:
        print()
        print(format_entity_card(hits[0].entity, registry))
    return 0


def cmd_show(registry: Registry, args: argparse.Namespace) -> int:
    ent = registry.get(args.name)
    if ent is None:
        hits = search(registry, args.name, limit=5)
        if not hits:
            print(f"数据库中没有「{args.name}」。")
            return 1
        if len(hits) > 1:
            print("匹配到多条，请指定更精确的名称：")
            for h in hits:
                print(f"  - {h.entity.label()}  (id={h.entity.id}, 匹配度 {h.score:.2f})")
            return 1
        ent = hits[0].entity
    if args.json:
        print(json.dumps(ent.raw, ensure_ascii=False, indent=2))
        return 0
    print(format_entity_card(ent, registry))
    return 0


def cmd_cook(registry: Registry, args: argparse.Namespace) -> int:
    pot = CrockPot(registry, "portablecookpot" if args.portable else "crockpot")
    ids, missing = _resolve_ids(registry, args.ingredients)
    if missing:
        print(f"无法识别的食材：{'、'.join(missing)}")
        return 1
    if len(ids) > MAX_SLOTS:
        print(f"烹饪锅只有 {MAX_SLOTS} 个格子，收到 {len(ids)} 个食材，只取前 {MAX_SLOTS} 个。")
        ids = ids[:MAX_SLOTS]
    if len(ids) < MAX_SLOTS:
        print(f"注意：烹饪锅需要放满 {MAX_SLOTS} 个食材，当前只放了 {len(ids)} 个（按缺格计算）。")

    result = pot.evaluate(ids)
    if args.json:
        print(json.dumps({
            "ingredients": ids,
            "tags": result.tags,
            "candidates": [
                {"id": e.id, "name_zh": e.name_zh, "priority": e.get("priority")}
                for e in result.candidates
            ],
        }, ensure_ascii=False, indent=2))
        return 0

    print("食材：" + " + ".join(
        registry.entities[i].name_zh if i in registry.entities else i for i in ids
    ))
    remain = MAX_SLOTS - len(ids)
    if remain:
        print(f"（还空着 {remain} 格）")
    tag_text = "，".join(f"{k} {v:g}" for k, v in sorted(result.tags.items()))
    print(f"食物值合计：{tag_text}")
    print()
    if not result.candidates:
        print("没有任何配方成立。")
        return 0
    if result.is_tie:
        print(f"优先级并列 {result.candidates[0].get('priority')}：")
        for ent in result.candidates:
            print(f"  - {ent.label()}（id={ent.id}）")
        print("游戏里会从中随机取一个（等权）。")
    else:
        ent = result.candidates[0]
        print(f"产物：{ent.label()}")
        print(f"  饱食 {ent.hunger:g}／理智 {sign(ent.sanity)}／生命 {sign(ent.health)}"
              f"／保质 {format_perish(ent.perish)}")
        print(f"  烹饪时间 {ent.get('cook_time_seconds')} 秒，优先级 {ent.get('priority')}")
    return 0


def cmd_recipe(registry: Registry, args: argparse.Namespace) -> int:
    ent = registry.get(args.dish)
    if ent is None:
        hits = search(registry, args.dish, kind="dish", limit=3)
        if not hits:
            print(f"没有找到料理「{args.dish}」。")
            return 1
        ent = hits[0].entity
    station = "portablecookpot" if (args.portable or ent.get("cook_station") == "portablecookpot") else "crockpot"
    pot = CrockPot(registry, station)
    sets = pot.find_ingredient_sets(ent.id, limit=args.limit)
    if args.json:
        print(json.dumps({"dish": ent.id, "combos": sets}, ensure_ascii=False, indent=2))
        return 0
    print(f"【{ent.label()}】的配方")
    if ent.get("recipe_hint"):
        print(f"  速记：{ent['recipe_hint']}")
    print(f"  判定：{ent.get('test')}")
    if not sets:
        print("  （未能反解出具体组合，可能是该料理需要便携烹饪锅或特殊食材）")
        return 0
    print("  可用的 4 格食材组合（按食材稀有度从省到贵）：")
    for i, combo in enumerate(sets, 1):
        print(f"    {i}. {_render_combo(combo, registry)}")
    return 0


def cmd_recommend(registry: Registry, args: argparse.Namespace) -> int:
    from .recommend import recommend

    character = registry.character(args.character) if args.character else None
    if args.character and character is None:
        print(f"未知角色：{args.character}")
        return 1

    needs = []
    for name in _split_multi(args.need):
        need = registry.need(name)
        if need is None:
            print(f"未知需求：{name}（用 `python main.py needs` 查看全部需求）")
            return 1
        needs.append(need)

    have, missing = _resolve_ids(registry, _split_multi(args.have))
    for name in missing:
        print(f"提示：无法识别现有食材「{name}」，已忽略。")
    exclude, _ = _resolve_ids(registry, _split_multi(args.exclude))

    kinds = tuple(k.strip() for k in (args.kind or "dish,ingredient").split(",") if k.strip())
    pot = CrockPot(registry)
    results = recommend(
        registry,
        character=character,
        needs=needs,
        have=have,
        exclude=exclude,
        kinds=kinds,
        pot=pot,
        top=args.top,
    )

    heading = []
    if character is not None:
        heading.append(f"角色：{character.name_zh}")
    if needs:
        heading.append("需求：" + "、".join(n.name_zh for n in needs))
    if have:
        heading.append("现有食材：" + "、".join(
            registry.entities[i].name_zh for i in have if i in registry.entities))
    print(" | ".join(heading) if heading else "推荐（未指定条件，按综合收益排序）")
    print()
    if not results:
        print("没有符合条件的推荐。")
        return 0

    if args.json:
        print(json.dumps([
            {"id": s.entity.id, "name_zh": s.entity.name_zh,
             "score": round(s.score, 4), "reasons": s.reasons,
             "recipe": s.recipe}
            for s in results
        ], ensure_ascii=False, indent=2))
        return 0

    rows = []
    for i, s in enumerate(results, 1):
        e = s.entity
        rows.append([
            str(i),
            e.name_zh,
            "料理" if e.is_dish else "食材",
            f"{e.hunger:g}/{sign(e.sanity)}/{sign(e.health)}",
            format_perish(e.perish),
            f"{s.score:.3f}",
            "；".join(s.reasons[:2]),
        ])
    print(table(["#", "名称", "类别", "饱食/理智/生命", "保质期", "评分", "推荐理由"],
                rows, ["right", "left", "center", "center", "center", "right", "left"]))

    if args.detail:
        print()
        for i, s in enumerate(results, 1):
            print(f"{i}. {s.entity.label()} — 评分 {s.score:.3f}")
            for reason in s.reasons:
                print(f"   · {reason}")
            if s.recipe:
                print(f"   · 示例配方：{_render_combo(s.recipe, registry)}")
    return 0


def cmd_combos(registry: Registry, args: argparse.Namespace) -> int:
    from .recommend import recommend_combinations

    have, missing = _resolve_ids(registry, _split_multi(args.have))
    for name in missing:
        print(f"提示：无法识别现有食材「{name}」，已忽略。")
    if not have:
        print("请用 --have 指定手头拥有的食材，例如：--have 浆果 --have 肉")
        return 1
    character = registry.character(args.character) if args.character else None
    needs = [registry.need(n) for n in _split_multi(args.need) if registry.need(n)]

    pot = CrockPot(registry)
    combos = recommend_combinations(
        registry, pot, have, character=character, needs=needs, top=args.top
    )
    if not combos:
        print("这批食材凑不出任何配方。")
        return 0
    rows = []
    for i, c in enumerate(combos, 1):
        e = c.dish
        rows.append([
            str(i),
            e.name_zh,
            c.combo_label(registry),
            f"{e.hunger:g}/{sign(e.sanity)}/{sign(e.health)}",
            f"{c.score:.3f}",
            f"{c.prob * 100:.0f}%",
        ])
    print(table(["#", "产物", "食材组合", "饱食/理智/生命", "评分", "占组合比"],
                rows, ["right", "left", "left", "center", "right", "right"]))
    return 0


def cmd_list(registry: Registry, args: argparse.Namespace) -> int:
    rows = []
    items = [
        e for e in registry.entities.values()
        if (not args.kind or e.kind == args.kind)
        and (not args.type or normalize(e.get("food_type") or "") == normalize(args.type)
             or normalize(e.get("food_type_zh") or "") == normalize(args.type))
        and (not args.category
             or normalize(e.get("ingredient_category") or "") == normalize(args.category))
    ]
    if args.sort == "hunger":
        items.sort(key=lambda e: -e.hunger)
    elif args.sort == "health":
        items.sort(key=lambda e: -e.health)
    elif args.sort == "sanity":
        items.sort(key=lambda e: -e.sanity)
    elif args.sort == "perish":
        items.sort(key=lambda e: -(e.perish if e.perish is not None else 1e9))
    else:
        items.sort(key=lambda e: (e.kind != "dish", e.name_zh))

    for e in items:
        rows.append([
            e.name_zh, e.name_en, e.id,
            "料理" if e.is_dish else "食材",
            e.get("food_type_zh") or "",
            f"{e.hunger:g}/{sign(e.sanity)}/{sign(e.health)}",
            format_perish(e.perish),
            f"{e.get('stack_limit')}",
        ])
    print(table(["中文名", "英文名", "代码 ID", "类别", "食物类型", "饱食/理智/生命", "保质期", "堆叠"],
                rows, ["left"] * 5 + ["center"] * 3))
    print(f"\n共 {len(items)} 条")
    return 0


def cmd_characters(registry: Registry, args: argparse.Namespace) -> int:
    rows = []
    for c in registry.characters.values():
        fav = c.raw.get("favorite_food")
        fav_name = registry.entities[fav].name_zh if fav and fav in registry.entities else "无"
        mult = c.raw.get("affinity_multiplier")
        diet = []
        for rule_id in c.raw.get("diet_rules") or ():
            rule = registry.diet_rules.get(rule_id) or {}
            diet.append(rule.get("name_zh") or rule_id)
        rows.append([
            c.name_zh,
            c.name_en,
            c.id,
            fav_name,
            f"×{mult:g}" if mult else "-",
            "、".join(diet) or "无",
        ])
    print(table(["中文名", "英文名", "ID", "最喜欢的食物", "亲和倍率", "饮食限制"],
                rows, ["left", "left", "left", "left", "center", "left"]))
    print("\n亲和倍率：食用该食物时饱食度按此倍率结算（即额外 +15 饱食），额外部分受新鲜度影响。")
    return 0


def cmd_needs(registry: Registry, args: argparse.Namespace) -> int:
    rows = []
    for need in registry.needs.values():
        alias = "、".join(need.raw.get("aliases") or ())
        effs = need.raw.get("satisfying_effects")
        if effs:
            desc = "、".join(
                f"{registry.effects.get(s['effect'], {}).get('name_zh', s['effect'])}({s['weight']:.2f})"
                for s in effs
            )
        else:
            desc = "（派生指标）"
        rows.append([need.id, need.name_zh, alias, desc])
    print(table(["id", "需求", "可输入的别名", "对应效果（权重）"], rows))
    return 0


def cmd_mechanics(registry: Registry, args: argparse.Namespace) -> int:
    print("""\
《饥荒：联机版》烹饪锅机制速查
------------------------------
1. 烹饪锅固定 4 格，把 4 个食材一并放入，等待「烹饪时间」后产出 1 份料理。
2. 每个食材带一组「食物值」（肉/鱼/蔬菜/水果/蛋/乳制品/甜味剂/脂肪/怪物食物/
   装饰/魔法/不可食用，另有 冰/种子 两个辅助值）。4 个食材的食物值相加。
3. 所有配方都会检查自己声明的条件（如「肉 ≥3 且不含不可食用」）。
   成立的全部配方里，取 **优先级 priority 最高** 的一组。
4. 若最高优先级有多条配方并列成立，按权重随机产出一个（本工具按等权模拟）。
5. 所有配方都不成立时，兜底产物是「湿哒哒的糊糊」（优先级 -10）。
6. 结果料理的保质期从出锅开始计算；料理不能再放进烹饪锅。
7. 沃利的「便携烹饪锅」额外解锁 11 道专属料理（优先级普遍 30）。
8. 香料（Spices）只能在沃利的便携研磨器里加到料理上，属于另一套系统。

常见档位换算（tuning.lua）
  生命  tiny 1 / small 3 / medsmall 8 / med 20 / medlarge 30 / large 40 / huge 60 /
        morehuge 75 / superhuge 100
  饱食  tiny 9.375 / small 12.5 / medsmall 18.75 / med 25 / large 37.5 / huge 75 /
        morehuge 100 / superhuge 150
  理智  tiny 5 / small 10 / med 15 / medlarge 20 / large 33 / huge 50
  保质  3 / 6 / 8 / 10 / 15 / 20 / 40 天
""")
    return 0


def cmd_web(registry: Registry, args: argparse.Namespace) -> int:
    from .service import Service
    from .webui import serve

    print("正在启动图形界面…（首次加载数据库可能需要一两秒）")
    return serve(
        host=args.host,
        port=args.port,
        open_browser=not args.no_browser,
        verbose=args.verbose,
        service=Service(registry),
    )


def cmd_gui(registry: Registry, args: argparse.Namespace) -> int:
    try:
        from .tkui import run
    except Exception as exc:  # pragma: no cover - 环境缺 tkinter
        print(f"无法加载 tkinter：{exc}")
        print("可以改用浏览器版界面：python main.py web")
        return 1
    return run(registry)


# ---------------------------------------------------------------------------
# 交互模式
# ---------------------------------------------------------------------------

REPL_HELP = """\
可直接输入：
  <名称>              查看该条目详情（例：肉丸 / meatballs / 蜂蜜火腿）
  /搜 <关键词>         名称检索
  /做 <食材1> <食材2> ...   烹饪锅判定（1~4 个食材）
  /锅 <料理名>         反解配方
  /荐 [--need 生命] [--have 肉] [--character 威尔逊]
  /配 <食材,食材,...>   现有食材的 4 格组合推荐
  /需求                列出全部需求
  /角色                列出角色与最喜欢的食物
  /机制                烹饪锅机制速查
  /list [料理|食材]     列表
  /help  /quit
"""


def cmd_repl(registry: Registry, args: argparse.Namespace) -> int:
    print(REPL_HELP)
    while True:
        try:
            line = input("dst> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        # 某些终端/管道会送进代理对字符，先清洗再处理
        line = line.encode("utf-8", "replace").decode("utf-8", "replace").strip()
        if not line:
            continue
        if line in {"/quit", "/q", "quit", "exit", "q"}:
            return 0
        if line in {"/help", "help", "?", "/h"}:
            print(REPL_HELP)
            continue
        if line in {"/需求", "/needs"}:
            cmd_needs(registry, args)
            continue
        if line in {"/角色", "/characters"}:
            cmd_characters(registry, args)
            continue
        if line in {"/机制", "/mechanics"}:
            cmd_mechanics(registry, args)
            continue
        if line.startswith("/搜"):
            ns = argparse.Namespace(query=line[2:].strip(), kind=None, type=None,
                                    category=None, limit=10, json=False, links=True)
            cmd_search(registry, ns)
            continue
        if line.startswith("/做"):
            names = line[2:].split()
            ns = argparse.Namespace(ingredients=names, portable=False, json=False)
            cmd_cook(registry, ns)
            continue
        if line.startswith("/锅"):
            ns = argparse.Namespace(dish=line[2:].strip(), limit=3, portable=False, json=False)
            cmd_recipe(registry, ns)
            continue
        if line.startswith("/荐"):
            tail = line[2:].split()
            ns = argparse.Namespace(character=None, need=[], have=[], exclude=[],
                                    kind="dish,ingredient", top=10, json=False, detail=True)
            i = 0
            while i < len(tail):
                if tail[i] in {"--need", "-n"} and i + 1 < len(tail):
                    ns.need.append(tail[i + 1]); i += 2
                elif tail[i] in {"--have", "-H"} and i + 1 < len(tail):
                    ns.have.append(tail[i + 1]); i += 2
                elif tail[i] in {"--character", "-c"} and i + 1 < len(tail):
                    ns.character = tail[i + 1]; i += 2
                else:
                    i += 1
            cmd_recommend(registry, ns)
            continue
        if line.startswith("/配"):
            ns = argparse.Namespace(have=[line[2:].strip()], character=None, need=[], top=8)
            cmd_combos(registry, ns)
            continue
        if line.startswith("/list"):
            parts = line[5:].strip()
            kind = None
            if parts in {"料理", "dish"}:
                kind = "dish"
            elif parts in {"食材", "ingredient"}:
                kind = "ingredient"
            ns = argparse.Namespace(kind=kind, type=None, category=None, sort=None)
            cmd_list(registry, ns)
            continue
        # 默认当作名称查询
        ent = registry.get(line)
        if ent is not None:
            print(format_entity_card(ent, registry))
        else:
            ns = argparse.Namespace(query=line, kind=None, type=None, category=None,
                                    limit=8, json=False, links=False)
            cmd_search(registry, ns)
    return 0


# ---------------------------------------------------------------------------

def _render_combo(combo: Sequence[str], registry: Registry) -> str:
    counts: dict[str, int] = {}
    for prefab in combo:
        counts[prefab] = counts.get(prefab, 0) + 1
    parts = []
    for prefab, n in counts.items():
        ent = registry.entities.get(prefab)
        name = ent.name_zh if ent else prefab
        parts.append(name if n == 1 else f"{name}×{n}")
    return " + ".join(parts)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dst-food",
        description="《饥荒：联机版》食谱管理工具：数据库查询、烹饪判定与智能推荐",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
示例：
  python main.py search 肉丸
  python main.py show dragonpie
  python main.py cook 肉 肉 肉 树枝
  python main.py recipe 火龙果派
  python main.py recommend --character 威尔逊 --need 回复生命 --need 回复理智
  python main.py recommend --need 回复生命 --have 浆果 --have 蜂蜜 --detail
  python main.py combos --have 肉,浆果,蜂蜜,树枝
  python main.py repl
""",
    )
    parser.add_argument("--data-dir", type=Path, default=None, help="数据目录（默认 ./data）")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出（便于二次处理）")
    parser.add_argument("--version", action="version", version=f"dst-food {__version__}")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("search", help="按名称/别名检索")
    p.add_argument("query")
    p.add_argument("--kind", choices=["dish", "ingredient"])
    p.add_argument("--type", help="按食物类型过滤，如 MEAT / 肉类")
    p.add_argument("--category", help="按食材分类过滤，如 肉类 / 蔬菜类")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--links", action="store_true", help="额外输出中文 Wiki 链接列")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("show", help="查看某个条目的全部字段")
    p.add_argument("name")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("cook", help="烹饪锅判定：给 1~4 个食材，算会出什么")
    p.add_argument("ingredients", nargs="+")
    p.add_argument("--portable", action="store_true", help="按便携烹饪锅（含沃利配方）判定")
    p.set_defaults(func=cmd_cook)

    p = sub.add_parser("recipe", help="反解某道料理的 4 格食材组合")
    p.add_argument("dish")
    p.add_argument("--limit", type=int, default=3)
    p.add_argument("--portable", action="store_true")
    p.set_defaults(func=cmd_recipe)

    p = sub.add_parser("recommend", help="按角色/需求/现有食材推荐")
    p.add_argument("--character", "-c", help="角色名或 id")
    p.add_argument("--need", "-n", action="append", default=[],
                   help="需求（可重复），如 生命 / 理智 / 保暖 / 发光")
    p.add_argument("--have", "-H", action="append", default=[],
                   help="现有食材（可重复或用逗号分隔）")
    p.add_argument("--exclude", "-x", action="append", default=[], help="排除的条目")
    p.add_argument("--kind", default="dish,ingredient", help="候选类别，默认 dish,ingredient")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--detail", action="store_true", help="展开完整推荐理由")
    p.set_defaults(func=cmd_recommend)

    p = sub.add_parser("combos", help="把现有食材按 4 格组合，算出最值得做的菜")
    p.add_argument("--have", "-H", action="append", default=[], required=True)
    p.add_argument("--character", "-c")
    p.add_argument("--need", "-n", action="append", default=[])
    p.add_argument("--top", type=int, default=8)
    p.set_defaults(func=cmd_combos)

    p = sub.add_parser("list", help="列出数据库条目")
    p.add_argument("--kind", choices=["dish", "ingredient"])
    p.add_argument("--type", help="食物类型，如 MEAT")
    p.add_argument("--category", help="食材分类")
    p.add_argument("--sort", choices=["name", "hunger", "health", "sanity", "perish"])
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("characters", help="角色与最喜欢的食物")
    p.set_defaults(func=cmd_characters)

    p = sub.add_parser("needs", help="推荐系统支持的需求")
    p.set_defaults(func=cmd_needs)

    p = sub.add_parser("mechanics", help="烹饪锅机制速查")
    p.set_defaults(func=cmd_mechanics)

    p = sub.add_parser("repl", help="进入交互模式（终端）")
    p.set_defaults(func=cmd_repl)

    p = sub.add_parser("web", help="启动图形界面（本地网页，自动打开浏览器）")
    p.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机")
    p.add_argument("--port", type=int, default=8765, help="端口，默认 8765（被占用会自动顺延）")
    p.add_argument("--no-browser", action="store_true", help="不要自动打开浏览器")
    p.add_argument("--verbose", action="store_true", help="打印每个 HTTP 请求")
    p.set_defaults(func=cmd_web)

    p = sub.add_parser("gui", help="启动桌面窗口界面（tkinter）")
    p.set_defaults(func=cmd_gui)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _ensure_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0

    registry = load_registry(args.data_dir)
    if args.command == "repl":
        print(BANNER.format(count=len(registry)))
    return int(args.func(registry, args) or 0)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
