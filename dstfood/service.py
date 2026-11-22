# -*- coding: utf-8 -*-
"""UI 无关的应用服务层。

Web GUI（``dstfood/webui.py``）与桌面窗口（``dstfood/tkui.py``）都只调用这里，
因此界面部分不需要了解注册表结构、烹饪判定细节或推荐打分逻辑。

所有函数都返回**可直接 JSON 序列化**的普通 dict/list。
"""

from __future__ import annotations

import threading
from typing import Any, Iterable, Mapping, Sequence

from .cooking import (
    MAX_SLOTS,
    CrockPot,
    describe_requirements,
    missing_requirements,
    reachable_with,
)
from .formatting import format_perish, sign
from .recommend import recommend, recommend_combinations
from .registry import Entity, Registry, load_registry, normalize
from .search import search as _search

__all__ = ["Service", "get_service"]

_LOCK = threading.RLock()


#: 算作「特殊食用效果」的标签（用于数据库筛选）
SPECIAL_EFFECT_TAGS = {
    "health_regen", "sanity_regen", "hunger_regen", "light",
    "sleep_resist", "electric_attack", "dry", "nochill",
}

DIET_FILTERS = [
    ("", "全部"),
    ("veg", "素食可用"),
    ("meat", "含肉/鱼"),
]

EFFECT_FILTERS = [
    ("", "全部"),
    ("yes", "有特殊效果"),
    ("no", "无特殊效果"),
]


def _is_meat(ent: Entity) -> bool:
    """是否算「肉食」：肉类/鱼类，或食物值里含肉、含怪物成分。"""
    if (ent.get("food_type") or "").upper() in {"MEAT", "FISH"}:
        return True
    if "monster" in ent.effect_tags:
        return True
    cook = ent.get("cook_values") or {}
    return bool(cook.get("monster") or cook.get("meat"))


def _has_special_effect(ent: Entity) -> bool:
    if ent.get("temperature"):
        return True
    if ent.get("special_effects"):
        return True
    return bool(ent.effect_tags & SPECIAL_EFFECT_TAGS)


def _combo_text(combo: Iterable[str], reg: Registry) -> str:
    counts: dict[str, int] = {}
    for prefab in combo:
        counts[prefab] = counts.get(prefab, 0) + 1
    parts = []
    for prefab, n in counts.items():
        ent = reg.entities.get(prefab)
        name = ent.name_zh if ent else prefab
        parts.append(name if n == 1 else f"{name}×{n}")
    return " + ".join(parts)


class Service:
    """把数据库 / 判定 / 推荐包装成面向界面的操作。"""

    def __init__(self, registry: Registry | None = None):
        self.reg = registry or load_registry()
        self.pots = {
            "crockpot": CrockPot(self.reg, "crockpot"),
            "portablecookpot": CrockPot(self.reg, "portablecookpot"),
        }

    # -- 基础 --------------------------------------------------------------
    def pot(self, station: str = "crockpot") -> CrockPot:
        return self.pots.get(station) or self.pots["crockpot"]

    def counts(self) -> dict[str, int]:
        return {
            "entities": len(self.reg.entities),
            "ingredients": len(self.reg.ingredients),
            "dishes": len(self.reg.dishes),
            "characters": len(self.reg.characters),
            "aliases": len(self.reg.aliases),
            "cooking_values": len(self.reg.cooking_values),
        }

    # -- 实体序列化 --------------------------------------------------------
    def entity_payload(self, ent: Entity, *, with_recipes: bool = False) -> dict[str, Any]:
        reg = self.reg
        cook = ent.get("cook_values") or {}
        payload: dict[str, Any] = {
            "id": ent.id,
            "name_zh": ent.name_zh,
            "name_en": ent.name_en,
            "kind": ent.kind,
            "kind_zh": "料理" if ent.is_dish else "食材",
            "food_type": ent.get("food_type"),
            "food_type_zh": ent.get("food_type_zh"),
            "secondary_food_type": ent.get("secondary_food_type"),
            "stats": {
                "hunger": ent.hunger,
                "sanity": ent.sanity,
                "health": ent.health,
                "hunger_text": f"{ent.hunger:g}",
                "sanity_text": sign(ent.sanity),
                "health_text": sign(ent.health),
            },
            "perish_days": ent.perish,
            "perish_text": format_perish(ent.perish),
            "stack_limit": ent.get("stack_limit"),
            "edible_type": ent.get("edible_type"),
            "ingredient_category": ent.get("ingredient_category"),
            "obtain": ent.get("obtain"),
            "cook_tool": ent.get("cook_tool"),
            "cook_station": ent.get("cook_station"),
            "cook_time_seconds": ent.get("cook_time_seconds"),
            "priority": ent.get("priority"),
            "test": ent.get("test"),
            "cook_values": [
                {"tag": k, "value": v} for k, v in sorted(cook.items())
            ],
            "temperature": ent.get("temperature"),
            "temperature_duration": ent.get("temperature_duration"),
            "special_effects": list(ent.get("special_effects") or ()),
            "effect_tags": sorted(ent.effect_tags),
            "favorite_of": list(ent.get("favorite_of") or ()),
            "recipe_hint": ent.get("recipe_hint"),
            "rarity": ent.get("rarity"),
            "data_source": ent.get("data_source"),
            "notes": ent.get("notes"),
            "wiki": self.reg.wiki_for(ent),
            "recipes": [],
        }
        if with_recipes and ent.is_dish:
            station = ent.get("cook_station") or "crockpot"
            pot = self.pot(station)
            sets = pot.find_ingredient_sets(ent.id, limit=6)
            payload["recipes"] = [
                {"ids": list(c), "text": _combo_text(c, reg)} for c in sets
            ]
            payload["requirements"] = describe_requirements(pot, ent.id)
        return payload

    def card(self, ent: Entity) -> dict[str, Any]:
        """列表用的精简卡片。"""
        return {
            "id": ent.id,
            "name_zh": ent.name_zh,
            "name_en": ent.name_en,
            "kind": ent.kind,
            "kind_zh": "料理" if ent.is_dish else "食材",
            "food_type_zh": ent.get("food_type_zh"),
            "stats": {
                "hunger": ent.hunger,
                "sanity": ent.sanity,
                "health": ent.health,
                "sanity_text": sign(ent.sanity),
                "health_text": sign(ent.health),
            },
            "perish_text": format_perish(ent.perish),
            "stack_limit": ent.get("stack_limit"),
            "favorite_of": [f["name_zh"] for f in (ent.get("favorite_of") or ())],
            "wiki": self.reg.wiki_for(ent),
        }

    # -- 元数据 ------------------------------------------------------------
    def meta(self) -> dict[str, Any]:
        reg = self.reg
        cats = sorted(
            {
                e.get("ingredient_category")
                for e in reg.ingredients.values()
                if e.get("ingredient_category")
            }
        )
        return {
            "counts": self.counts(),
            "food_types": reg.food_types,
            "categories": cats,
            "diet_rules": reg.diet_rules,
            "diet_filters": [{"id": i, "name_zh": n} for i, n in DIET_FILTERS],
            "effect_filters": [{"id": i, "name_zh": n} for i, n in EFFECT_FILTERS],
            "characters": [
                {
                    "id": c.id,
                    "name_zh": c.name_zh,
                    "name_en": c.name_en,
                    "favorite_food": c.raw.get("favorite_food"),
                    "favorite_name": (
                        reg.entities[c.raw["favorite_food"]].name_zh
                        if c.raw.get("favorite_food") in reg.entities
                        else None
                    ),
                    "affinity_multiplier": c.raw.get("affinity_multiplier"),
                    "diet_rules": c.raw.get("diet_rules") or [],
                    "notes": c.raw.get("notes"),
                }
                for c in reg.characters.values()
            ],
            "needs": [
                {
                    "id": n.id,
                    "name_zh": n.name_zh,
                    "aliases": list(n.raw.get("aliases") or ()),
                    "effects": [
                        {
                            "id": s["effect"],
                            "name_zh": reg.effects.get(s["effect"], {}).get(
                                "name_zh", s["effect"]
                            ),
                            "weight": s["weight"],
                        }
                        for s in n.effects
                    ],
                }
                for n in reg.needs.values()
            ],
            "max_slots": MAX_SLOTS,
        }

    # -- 检索 --------------------------------------------------------------
    def search(
        self,
        query: str,
        *,
        kind: str | None = None,
        food_type: str | None = None,
        category: str | None = None,
        limit: int = 30,
    ) -> dict[str, Any]:
        with _LOCK:
            hits = _search(
                self.reg,
                query,
                kind=kind,
                food_type=food_type,
                category=category,
                limit=limit,
            )
        need = self.reg.need(query)
        return {
            "query": query,
            "hits": [
                dict(self.card(h.entity), score=round(h.score, 3),
                     matched=h.matched_field)
                for h in hits
            ],
            "need": (
                None if need is None else
                {"id": need.id, "name_zh": need.name_zh}
            ),
        }

    def detail(self, key: str) -> dict[str, Any] | None:
        ent = self.reg.get(key)
        if ent is None:
            return None
        with _LOCK:
            return self.entity_payload(ent, with_recipes=True)

    def browse(
        self,
        *,
        kind: str | None = None,
        food_type: str | None = None,
        category: str | None = None,
        sort: str = "name",
        query: str = "",
        diet: str = "",
        effect: str = "",
        limit: int = 400,
    ) -> dict[str, Any]:
        """数据库页：带文本搜索与多维筛选的列表。"""
        needle = normalize(query)
        items = []
        for ent in self.reg.entities.values():
            if kind and ent.kind != kind:
                continue
            if food_type and food_type not in {
                ent.get("food_type"), ent.get("food_type_zh")
            }:
                continue
            if category and ent.get("ingredient_category") != category:
                continue
            if diet == "veg" and _is_meat(ent):
                continue
            if diet == "meat" and not _is_meat(ent):
                continue
            if effect == "yes" and not _has_special_effect(ent):
                continue
            if effect == "no" and _has_special_effect(ent):
                continue
            if needle:
                haystack = " ".join(
                    normalize(x) for x in (
                        ent.id, ent.name_zh, ent.name_en,
                        ent.get("food_type_zh") or "",
                        ent.get("ingredient_category") or "",
                    )
                )
                aliases = " ".join(
                    normalize(a) for a, eid in self.reg.aliases.items() if eid == ent.id
                )
                if needle not in haystack and needle not in aliases:
                    continue
            items.append(ent)

        if sort == "hunger":
            items.sort(key=lambda e: -e.hunger)
        elif sort == "health":
            items.sort(key=lambda e: -e.health)
        elif sort == "sanity":
            items.sort(key=lambda e: -e.sanity)
        elif sort == "perish":
            items.sort(key=lambda e: -(e.perish if e.perish is not None else 1e9))
        else:
            items.sort(key=lambda e: (e.kind != "dish", e.name_zh))
        return {
            "total": len(items),
            "items": [self.card(e) for e in items[:limit]],
        }

    # -- 烹饪判定 ----------------------------------------------------------
    def cook(self, names: Sequence[str], *, portable: bool = False) -> dict[str, Any]:
        station = "portablecookpot" if portable else "crockpot"
        pot = self.pot(station)
        ids: list[str] = []
        unknown: list[str] = []
        for name in names:
            ent = self.reg.get(name)
            if ent is None:
                unknown.append(name)
            else:
                ids.append(ent.id)
        ids = ids[:MAX_SLOTS]
        with _LOCK:
            result = pot.evaluate(ids)
        return {
            "ingredients": [
                self.card(self.reg.entities[i]) if i in self.reg.entities else
                {"id": i, "name_zh": i, "name_en": i, "kind": "ingredient",
                 "kind_zh": "食材"}
                for i in ids
            ],
            "unknown": unknown,
            "empty_slots": MAX_SLOTS - len(ids),
            "tags": [
                {"tag": k, "value": v} for k, v in sorted(result.tags.items())
            ],
            "is_tie": result.is_tie,
            "candidates": [self.card(e) for e in result.candidates],
            "chosen": self.card(result.chosen) if result.chosen else None,
        }

    def recipe(self, dish_key: str, *, limit: int = 6) -> dict[str, Any] | None:
        ent = self.reg.get(dish_key)
        if ent is None:
            hits = _search(self.reg, dish_key, kind="dish", limit=1)
            if not hits:
                return None
            ent = hits[0].entity
        station = ent.get("cook_station") or "crockpot"
        with _LOCK:
            sets = self.pot(station).find_ingredient_sets(ent.id, limit=limit)
        return {
            "dish": self.card(ent),
            "test": ent.get("test"),
            "hint": ent.get("recipe_hint"),
            "combos": [
                {"ids": list(c), "text": _combo_text(c, self.reg)} for c in sets
            ],
        }

    # -- 推荐 --------------------------------------------------------------
    def recommend(
        self,
        *,
        character: str | None = None,
        needs: Sequence[str] = (),
        have: Sequence[str] = (),
        exclude: Sequence[str] = (),
        kinds: Sequence[str] = ("dish", "ingredient"),
        top: int = 12,
    ) -> dict[str, Any]:
        char = self.reg.character(character) if character else None
        need_objs = [n for n in (self.reg.need(k) for k in needs) if n]
        have_ids = [
            e.id for e in (self.reg.get(h) for h in have) if e is not None
        ]
        exclude_ids = [
            e.id for e in (self.reg.get(x) for x in exclude) if e is not None
        ]
        with _LOCK:
            suggestions = recommend(
                self.reg,
                character=char,
                needs=need_objs,
                have=have_ids,
                exclude=exclude_ids,
                kinds=tuple(kinds),
                pot=self.pot(),
                top=top,
            )
            for sug in suggestions:
                if sug.recipe is None and sug.entity.is_dish:
                    sug.recipe = None
        return {
            "character": (
                None if char is None else
                {"id": char.id, "name_zh": char.name_zh,
                 "favorite_food": char.raw.get("favorite_food")}
            ),
            "needs": [{"id": n.id, "name_zh": n.name_zh} for n in need_objs],
            "have": [
                self.card(self.reg.entities[i])
                for i in have_ids
                if i in self.reg.entities
            ],
            "results": [
                {
                    "entity": self.card(s.entity),
                    "score": round(s.score, 4),
                    "reasons": s.reasons,
                    "breakdown": {k: round(v, 4) for k, v in s.breakdown.items()},
                    "recipe": (
                        None if not s.recipe else
                        {"ids": list(s.recipe),
                         "text": _combo_text(s.recipe, self.reg)}
                    ),
                    "achievable": s.achievable,
                    "missing": list(s.missing),
                }
                for s in suggestions
            ],
        }

    def combos(
        self,
        have: Sequence[str],
        *,
        character: str | None = None,
        needs: Sequence[str] = (),
        top: int = 10,
    ) -> dict[str, Any]:
        char = self.reg.character(character) if character else None
        need_objs = [n for n in (self.reg.need(k) for k in needs) if n]
        have_ids = [
            e.id for e in (self.reg.get(h) for h in have) if e is not None
        ]
        if not have_ids:
            return {"have": [], "results": []}
        with _LOCK:
            combos = recommend_combinations(
                self.reg, self.pot(), have_ids,
                character=char, needs=need_objs, top=top,
            )
            reach = {}
            for c in combos:
                ok, missing = reachable_with(self.pot(), c.dish.id, have_ids)
                reach[c.dish.id] = (ok, missing)
        return {
            "have": [
                self.card(self.reg.entities[i])
                for i in have_ids
                if i in self.reg.entities
            ],
            "results": [
                {
                    "entity": self.card(c.dish),
                    "combo": {"ids": list(c.combo),
                              "text": _combo_text(c.combo, self.reg)},
                    "score": round(c.score, 4),
                    "prob": round(c.prob, 4),
                    "prob_text": f"{c.prob * 100:.0f}%",
                    "reasons": c.reasons,
                }
                for c in combos
            ],
        }

    # -- 供自动补全 --------------------------------------------------------
    def ingredients(self) -> list[dict[str, Any]]:
        data = []
        for ent in self.reg.ingredients.values():
            if not self.pot().is_cooking_ingredient(ent.id):
                continue
            data.append({"id": ent.id, "name_zh": ent.name_zh,
                         "name_en": ent.name_en})
        data.sort(key=lambda x: x["name_zh"])
        return data


_SERVICE: Service | None = None


def get_service(registry: Registry | None = None) -> Service:
    """进程内单例，避免界面每次操作都重新加载数据库。"""
    global _SERVICE
    with _LOCK:
        if registry is not None:
            _SERVICE = Service(registry)
        elif _SERVICE is None:
            _SERVICE = Service()
        return _SERVICE
