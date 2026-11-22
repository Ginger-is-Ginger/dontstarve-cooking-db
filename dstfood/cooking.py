# -*- coding: utf-8 -*-
"""烹饪锅（Crock Pot）判定器。

机制要点（来自游戏脚本 ``scripts/cooking.lua``）：

1. 把 4 个食材按 ``AddIngredientValues`` 的数值求和，得到 ``names``（每种食材
   的数量）与 ``tags``（``meat`` / ``veggie`` / ``fruit`` / ``fish`` / ``egg`` /
   ``dairy`` / ``sweetener`` / ``fat`` / ``monster`` / ``decoration`` / ``magic`` /
   ``inedible`` / ``frozen`` / ``seed`` 的累计值）。
2. 逐条执行配方 ``test`` 判定，收集所有成立的配方。
3. 取 ``priority`` **最高**的那一组；优先级相同则按 ``weight`` 加权随机。

本模块把第 2、3 步完整实现，所以「给 4 个食材算出会出什么菜」是真正的游戏判定，
而不是查表近似。
"""

from __future__ import annotations

import itertools
import random
import re
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

from .luaexpr import LuaRecipeTest, compile_lua_test
from .registry import Entity, Registry

MAX_SLOTS = 4

# 游戏里的命名别名（cooking.lua 的 aliases 表）
COOK_ALIASES = {
    "cookedsmallmeat": "smallmeat_cooked",
    "cookedmonstermeat": "monstermeat_cooked",
    "cookedmeat": "meat_cooked",
}

#: 通用填充物：覆盖全部烹饪标签，用于反解「这菜怎么做」
FILLERS = (
    "berries", "carrot", "corn", "potato", "meat", "egg", "honey",
    "twigs", "ice", "fishmeat_small", "fishmeat", "monstermeat",
    "butter", "watermelon", "acorn", "eel",
)


@dataclass
class CookResult:
    """一次烹饪判定结果。"""

    names: dict[str, int]
    tags: dict[str, float]
    candidates: list[Entity]          # 并列最高优先级的所有配方
    chosen: Entity | None             # 按 weight 随机抽到的那一个
    station: str = "crockpot"

    @property
    def is_tie(self) -> bool:
        return len(self.candidates) > 1

    @property
    def cook_time(self) -> float | None:
        if self.chosen is None:
            return None
        return self.chosen.get("cook_time_seconds")

    def describe(self) -> str:
        if not self.candidates:
            return "没有任何配方成立（游戏里不会出现这种情况）"
        if self.is_tie:
            names = "、".join(f"{e.name_zh}" for e in self.candidates)
            return f"优先级并列：{names}（游戏内随机取其一）"
        return f"{self.chosen.name_zh}"


class CrockPot:
    """烹饪锅判定机。"""

    def __init__(self, registry: Registry, station: str = "crockpot"):
        self.registry = registry
        self.station = station
        self._compiled: dict[str, LuaRecipeTest] = {}
        self._recipes: list[tuple[Entity, LuaRecipeTest]] = []
        self._set_cache: dict[tuple, list[list[str]]] = {}
        self._cost_cache: dict[str, float | None] = {}
        self._build()

    # -- 构建 --------------------------------------------------------------
    def _build(self) -> None:
        wanted = {"crockpot"} if self.station == "crockpot" else {"crockpot", "portablecookpot"}
        for ent in self.registry.dishes.values():
            if ent.get("cook_station") not in wanted:
                continue
            expr = ent.get("test")
            if not expr:
                continue
            self._compiled[ent.id] = compile_lua_test(expr)
            self._recipes.append((ent, self._compiled[ent.id]))
        if not self._recipes:  # pragma: no cover - 数据缺失
            raise RuntimeError("没有加载到任何烹饪配方")

    # -- 食物值 ------------------------------------------------------------
    def ingredient_tags(self, prefab: str) -> dict[str, float]:
        return self.registry.cooking_tags(prefab)

    def is_cooking_ingredient(self, prefab: str) -> bool:
        return bool(self.registry.cooking_tags(prefab))

    # -- 判定 --------------------------------------------------------------
    def _ingredient_data(self, prefabs: Sequence[str]) -> tuple[dict[str, int], dict[str, float]]:
        names: dict[str, int] = {}
        tags: dict[str, float] = {}
        for prefab in prefabs:
            key = COOK_ALIASES.get(prefab, prefab)
            names[key] = names.get(key, 0) + 1
            for tag, value in self.ingredient_tags(key).items():
                tags[tag] = tags.get(tag, 0.0) + value
        return names, tags

    def produces(self, prefabs: Sequence[str], dish_id: str) -> bool:
        """这套食材是否**确实**会产出 ``dish_id``（含优先级裁决，但先跑单条配方取快）。"""
        test = self._compiled.get(dish_id)
        if test is None:
            return False
        names, tags = self._ingredient_data(prefabs)
        if not test(names, tags):
            return False
        return dish_id in {e.id for e in self.evaluate(prefabs).candidates}

    def evaluate(self, prefabs: Sequence[str]) -> CookResult:
        """对 4 个（或更少）食材执行一次完整判定。"""
        names, tags = self._ingredient_data(prefabs)

        matches: list[Entity] = []
        for ent, test in self._recipes:
            if test(names, tags):
                matches.append(ent)

        if not matches:
            return CookResult(names, tags, [], None, self.station)

        top_priority = max(e.get("priority") or 0 for e in matches)
        top = [e for e in matches if (e.get("priority") or 0) == top_priority]
        # 游戏里 priority 相同则按 weight 加权随机，这里默认等权
        chosen = random.choices(top, weights=[e.get("weight") or 1 for e in top], k=1)[0]
        return CookResult(names, tags, top, chosen, self.station)

    def candidates(self, prefabs: Sequence[str]) -> list[Entity]:
        return self.evaluate(prefabs).candidates

    # -- 反解：给出「这道菜要怎么做」 --------------------------------------
    def _pool_for(self, dish: Entity) -> list[str]:
        """为某道菜构造候选食材池：配方点名的食材 + 通用填充物。"""
        import re

        pool: list[str] = []
        for name in re.findall(r"names\.([A-Za-z_][A-Za-z0-9_]*)", dish.get("test") or ""):
            key = COOK_ALIASES.get(name, name)
            if key in self.registry.entities and self.is_cooking_ingredient(key):
                if key not in pool:
                    pool.append(key)
        for filler in FILLERS:
            if filler in self.registry.entities and filler not in pool:
                pool.append(filler)
        return pool

    def find_ingredient_sets(
        self,
        dish_id: str,
        *,
        limit: int = 3,
        pool: Sequence[str] | None = None,
    ) -> list[list[str]]:
        """反解出能让 ``dish_id`` 成为最终产物的食材组合（按「便宜」排序）。"""
        dish = self.registry.entities.get(dish_id)
        if dish is None or dish.get("test") is None:
            return []
        test = self._compiled.get(dish_id)
        if test is None:
            return []

        cache_key = (dish_id, limit, tuple(pool) if pool else None)
        if cache_key in self._set_cache:
            return self._set_cache[cache_key]

        # 优先用构建期预计算的结果（tools/build_recipes.py）
        if pool is None:
            static = self.registry.recipe_sets.get(dish_id)
            if static:
                result = [list(c) for c in static[:limit]]
                self._set_cache[cache_key] = result
                return result

        candidates_pool = list(pool) if pool else self._pool_for(dish)
        if not candidates_pool:
            return []

        found: list[tuple[float, list[str]]] = []
        seen: set[tuple[str, ...]] = set()
        for combo in itertools.combinations_with_replacement(candidates_pool, MAX_SLOTS):
            key = tuple(sorted(combo))
            if key in seen:
                continue
            seen.add(key)
            names: dict[str, int] = {}
            tags: dict[str, float] = {}
            for prefab in combo:
                names[prefab] = names.get(prefab, 0) + 1
                for tag, value in self.ingredient_tags(prefab).items():
                    tags[tag] = tags.get(tag, 0.0) + value
            if not test(names, tags):
                continue
            result = self.evaluate(combo)
            if dish.id not in {e.id for e in result.candidates}:
                continue
            found.append((self._combo_cost(combo), sorted(combo)))

        found.sort(key=lambda item: (item[0], len(set(item[1]))))
        out: list[list[str]] = []
        seen: set[tuple[str, ...]] = set()
        covered: set[str] = set()
        # 第一轮：优先挑「引入新食材」的组合，保证示例覆盖各种填充物
        for _, combo in found:
            if len(out) >= limit:
                break
            sig = tuple(combo)
            if sig in seen:
                continue
            if set(combo) - covered:
                seen.add(sig)
                covered.update(combo)
                out.append(combo)
        # 第二轮：用最便宜的补满
        for _, combo in found:
            if len(out) >= limit:
                break
            sig = tuple(combo)
            if sig in seen:
                continue
            seen.add(sig)
            out.append(combo)
        self._set_cache[cache_key] = out
        return out

    def recipe_cost(self, dish_id: str) -> float | None:
        """该料理最省的一套食材的「稀有度成本」，用于性价比排序。"""
        if dish_id in self._cost_cache:
            return self._cost_cache[dish_id]
        static = self.registry.recipe_costs.get(dish_id)
        if static is not None:
            self._cost_cache[dish_id] = static
            return static
        combos = self.find_ingredient_sets(dish_id, limit=1)
        cost = self._combo_cost(combos[0]) if combos else None
        self._cost_cache[dish_id] = cost
        return cost

    def _combo_cost(self, combo: Iterable[str]) -> float:
        total = 0.0
        for prefab in combo:
            ent = self.registry.entities.get(prefab)
            rarity = ent.get("rarity") if ent else None
            total += rarity if rarity else 3.0
        # 食材种类越少越省事
        total += 0.4 * (len(set(combo)) - 1)
        return total

    # -- 从现有食材枚举所有可能 --------------------------------------------
    def possible_results(
        self,
        available: Mapping[str, int] | Sequence[str],
        *,
        max_combos: int = 20000,
    ) -> dict[str, dict]:
        """给定手头食材，列出所有「4 个一组」可以做出的料理。

        返回 ``{dish_id: {"dish": Entity, "combos": [[...]], "prob": float}}``。
        """
        if isinstance(available, Mapping):
            counts = {
                COOK_ALIASES.get(k, k): int(v)
                for k, v in available.items()
                if int(v) > 0
            }
        else:
            counts = {}
            for k in available:
                key = COOK_ALIASES.get(k, k)
                counts[key] = counts.get(key, 0) + 1

        keys = sorted(counts)
        # 展开成逐个物品的列表再取组合（组合内顺序无关，用排序去重）
        bag: list[str] = []
        for key in keys:
            bag.extend([key] * counts[key])

        results: dict[str, dict] = {}
        combos: set[tuple[str, ...]] = set()
        n = 0
        for combo in itertools.combinations(bag, MAX_SLOTS):
            sig = tuple(sorted(combo))
            if sig in combos:
                continue
            combos.add(sig)
            n += 1
            if n > max_combos:  # pragma: no cover - 防御式
                break
            result = self.evaluate(sig)
            for ent in result.candidates:
                slot = results.setdefault(
                    ent.id, {"dish": ent, "combos": [], "weights": 0.0}
                )
                if len(slot["combos"]) < 6:
                    slot["combos"].append(list(sig))
                slot["weights"] += 1.0 / len(result.candidates)
        total = sum(v["weights"] for v in results.values()) or 1.0
        for v in results.values():
            v["prob"] = v["weights"] / total
        return results

    # -- 便利方法 ----------------------------------------------------------
    def resolve_prefab(self, key: str) -> str:
        ent = self.registry.get(key)
        if ent is not None:
            return ent.id
        raise KeyError(f"未知食材：{key}")


def _required_names(pot: CrockPot, dish: Entity) -> list[str]:
    """配方里点名要求的食材（``names.X``）。"""
    import re

    out: list[str] = []
    for name in re.findall(r"names\.([A-Za-z_][A-Za-z0-9_]*)", dish.get("test") or ""):
        key = COOK_ALIASES.get(name, name)
        if key in out:
            continue
        if key in pot.registry.entities and pot.is_cooking_ingredient(key):
            out.append(key)
    return out


def _candidate_combos(
    pot: CrockPot, dish: Entity, have: Sequence[str], max_bases: int = 40
) -> list[list[str]]:
    """围绕玩家现有食材构造一批候选 4 格组合（含「补一件」的替换变体）。

    * 玩家食材 ≥4 件时：直接枚举「只用现有食材」的全部 4 件子集（因此「能不能
      做出来」的判断是精确的）。
    * 不足 4 件时：用现有食材 + 通用填充物凑一格基准组合。
    * 再对每套基准组合做「把某一格换成别的食材」的变体，用于估算「还差什么」。
    """
    have_list = [h for h in have if pot.is_cooking_ingredient(h)]
    named = _required_names(pot, dish)
    alphabet: list[str] = []
    for item in named + list(have_list) + list(FILLERS):
        if item not in alphabet and pot.is_cooking_ingredient(item):
            alphabet.append(item)
    alphabet = alphabet[:10]

    bases: list[list[str]] = []
    if len(have_list) >= MAX_SLOTS:
        seen: set[tuple[str, ...]] = set()
        for combo in itertools.combinations(sorted(have_list), MAX_SLOTS):
            sig = tuple(combo)
            if sig in seen:
                continue
            seen.add(sig)
            bases.append(list(combo))
        # 优先挑「含配方点名食材」的组合，再按种类数排序
        named_set = set(named)
        bases.sort(key=lambda c: (-len(set(c) & named_set), len(set(c)), c))
        bases = bases[:max_bases]
    if not bases:
        base = list(dict.fromkeys(have_list))
        for filler in FILLERS:
            if len(base) >= MAX_SLOTS:
                break
            if filler not in base:
                base.append(filler)
        bases.append(base[:MAX_SLOTS])

    candidates: list[list[str]] = [list(b) for b in bases]
    for base in bases:
        for idx in range(len(base)):
            for item in alphabet:
                if base[idx] == item:
                    continue
                variant = list(base)
                variant[idx] = item
                candidates.append(variant)
    return candidates


def reachable_with(
    pot: CrockPot, dish_id: str, have: Sequence[str]
) -> tuple[bool, list[str]]:
    """判断「手上的食材」能否做出某道菜。

    返回 ``(能否直接做, 还缺的食材)``。第二个元素是**带重复**的列表
    （``["小鱼肉", "小鱼肉"]`` 表示还差 2 个小鱼肉），空表示完全够用。

    做法：围绕玩家现有食材枚举少量候选 4 格组合（含「把某格换成缺少的点名
    食材」的变体），逐个跑真实的锅判定，取「缺得最少但依然成立」的那套。
    """
    from collections import Counter

    dish = pot.registry.entities.get(dish_id)
    if dish is None or not dish.get("test"):
        return False, []
    have_counter = Counter(have)
    best: tuple[int, list[str]] | None = None
    for combo in _candidate_combos(pot, dish, have):
        missing = Counter(combo) - have_counter
        total = sum(missing.values())
        if best is not None and total >= best[0]:
            continue
        if not pot.produces(combo, dish_id):
            continue
        if total == 0:
            return True, []
        best = (total, sorted(missing.elements()))
    return False, (best[1] if best else [])


# ---------------------------------------------------------------------------
# 配方需求：把「还差什么」表达成需求，而不是某一根胡萝卜
# ---------------------------------------------------------------------------

#: 烹饪标签的中文名（用于生成"蔬菜 ≥1.5"这类需求描述）
TAG_CN = {
    "meat": "肉", "fish": "鱼", "veggie": "蔬菜", "fruit": "水果",
    "egg": "蛋", "dairy": "乳制品", "sweetener": "甜味剂", "fat": "脂肪",
    "monster": "怪物食物", "decoration": "装饰", "magic": "魔法",
    "inedible": "不可食用", "frozen": "冰", "seed": "种子",
}

_NAMED_OR_RE = re.compile(r"names\.\w+(?:\s+or\s+names\.\w+)+")
_NAMED_RE = re.compile(r"names\.([A-Za-z_][A-Za-z0-9_]*)")
_MIN_RE = re.compile(r"tags\.(\w+)\s*(>=|>)\s*([0-9.]+)")
_MAX_RE = re.compile(r"tags\.(\w+)\s*(<=|<)\s*([0-9.]+)")
_NEG_RE = re.compile(r"not\s*\(?\s*tags\.(\w+)")
_CMP_RE = re.compile(r"tags\.\w+\s*(?:>=|<=|>|<|==)\s*[0-9.]+")
_COUNT_RE = re.compile(r"names\.([A-Za-z_][A-Za-z0-9_]*)\s*(>=|>)\s*(\d+)")


def _fmt_need(tag: str, spec: tuple[float, bool]) -> str:
    value, strict = spec
    cn = TAG_CN.get(tag, tag)
    return f"{cn} >{value:g}" if strict else f"{cn} ≥{value:g}"


def recipe_requirements(pot: CrockPot, dish_id: str) -> dict:
    """从游戏的 ``test`` 表达式里解析出「配方需求」。

    返回 ``{"named": [组...], "named_counts": {...}, "min_tags": {...},
    "max_tags": {...}, "forbidden": [...]}``：

    * ``named`` 是「必须出现的食材」分组，同一组内是"或"关系
      （例如玉米 / 爆米花 / 某种海鱼 任取其一）。
    * ``min_tags`` 是食物值下限，值是 ``(阈值, 是否严格大于)``，
      例如 ``{"veggie": (1.5, False)}`` 表示「蔬菜 ≥1.5」；
      裸引用 ``tags.fish`` 视为「至少 0.5 份」。
    * ``max_tags`` / ``forbidden`` 是上限与禁用项。
    """
    empty = {"named": [], "named_counts": {}, "min_tags": {},
             "max_tags": {}, "forbidden": []}
    dish = pot.registry.entities.get(dish_id)
    if dish is None or not dish.get("test"):
        return empty
    expr = dish["test"]

    groups: list[list[str]] = []
    for match in _NAMED_OR_RE.finditer(expr):
        groups.append(_NAMED_RE.findall(match.group(0)))
    rest = _NAMED_OR_RE.sub(" ", expr)
    for match in _NAMED_RE.finditer(rest):
        groups.append([match.group(1)])

    named: list[list[str]] = []
    for group in groups:
        mapped = [COOK_ALIASES.get(name, name) for name in group]
        mapped = [name for name in mapped if pot.is_cooking_ingredient(name)]
        if mapped:
            named.append(mapped)

    named_counts: dict[str, int] = {}
    for name, op, value in _COUNT_RE.findall(expr):
        key = COOK_ALIASES.get(name, name)
        count = int(value) + (1 if op == ">" else 0)
        if count > 1:
            named_counts[key] = max(named_counts.get(key, 1), count)

    # 先剔掉 `not tags.X` 子句，否则 `not tags.meat` 会被误当成「肉 ≥0.5」
    forbidden = sorted(set(_NEG_RE.findall(expr)))
    clean = _NEG_RE.sub(" ", expr)

    min_tags: dict[str, tuple[float, bool]] = {}
    for tag, op, value in _MIN_RE.findall(clean):
        strict = op == ">"
        threshold = float(value)
        previous = min_tags.get(tag)
        if previous is None or threshold > previous[0]:
            min_tags[tag] = (threshold, strict)
    # 裸引用的 tags.X（没有比较运算）按「至少 0.5 份」处理
    bare = _CMP_RE.sub(" ", clean)
    for match in re.finditer(r"tags\.(\w+)", bare):
        min_tags.setdefault(match.group(1), (0.5, False))

    max_tags: dict[str, float] = {}
    for tag, _op, value in _MAX_RE.findall(clean):
        max_tags[tag] = min(max_tags.get(tag, float("inf")), float(value))

    return {"named": named, "named_counts": named_counts,
            "min_tags": min_tags, "max_tags": max_tags, "forbidden": forbidden}


def _display_name(pot: CrockPot, prefab: str) -> str:
    ent = pot.registry.entities.get(prefab)
    return ent.name_zh if ent else prefab


def describe_requirements(pot: CrockPot, dish_id: str) -> list[str]:
    """把配方需求写成一句句话（用于界面展示）。"""
    req = recipe_requirements(pot, dish_id)
    out: list[str] = []
    for group in req["named"]:
        count = req["named_counts"].get(group[0], 1)
        label = (" / ".join(_display_name(pot, g) for g in group[:3])
                 + (" …" if len(group) > 3 else ""))
        out.append(f"{label} ×{count}" if count > 1 else label)
    for tag, spec in sorted(req["min_tags"].items()):
        out.append(_fmt_need(tag, spec))
    for tag, limit in sorted(req["max_tags"].items()):
        out.append(f"{TAG_CN.get(tag, tag)} ≤{limit:g}")
    for tag in req["forbidden"]:
        out.append(f"不含{TAG_CN.get(tag, tag)}")
    return out


def missing_requirements(
    pot: CrockPot, dish_id: str, have: Sequence[str]
) -> list[str]:
    """相对玩家现有食材，列出**还缺的需求**（而不是某几根具体蔬菜）。

    例如配方要 1.5 份蔬菜而玩家一根都没有，输出 ``蔬菜 ≥1.5``；
    只有当配方点名要某种食材（``names.mandrake``）时才输出具体名字。
    """
    req = recipe_requirements(pot, dish_id)
    have_keys = {COOK_ALIASES.get(h, h) for h in have}

    out: list[str] = []
    for group in req["named"]:
        if any(member in have_keys for member in group):
            continue
        count = req["named_counts"].get(group[0], 1)
        label = (" / ".join(_display_name(pot, g) for g in group[:3])
                 + (" …" if len(group) > 3 else ""))
        out.append(f"{label} ×{count}" if count > 1 else label)

    # 现有食材能提供多少食物值（同类只算一次，避免高估）
    supply: dict[str, float] = {}
    for prefab in have_keys:
        for tag, value in pot.ingredient_tags(prefab).items():
            supply[tag] = supply.get(tag, 0.0) + value

    for tag, (need, strict) in sorted(req["min_tags"].items()):
        current = supply.get(tag, 0.0)
        covered = current > need if strict else current >= need
        if covered:
            continue
        cn = TAG_CN.get(tag, tag)
        sign = ">" if strict else "≥"
        suffix = f"（现有 {current:g}）" if current else ""
        out.append(f"{cn} {sign}{need:g}{suffix}")
    return out
