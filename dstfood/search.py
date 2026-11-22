# -*- coding: utf-8 -*-
"""名称检索（模糊匹配 + 别名 + 语义兜底）。

玩家可能输入：英文 id（``meatballs``）、英文名（``Meatballs``）、中文名
（``肉丸``）、口语别名（``肉球``/``回血``），甚至是打错的字。这里用「精确 →
别名 → 前缀/子串 → difflib 相似度 → 分类/说明文本」的阶梯式打分覆盖全部情况，
不依赖任何第三方库。
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Iterable

from .registry import Entity, Registry, normalize

__all__ = ["Hit", "search", "suggest_names"]

EXACT_ID = 1.00
EXACT_NAME = 0.97
PREFIX = 0.90
SUBSTRING = 0.82
FUZZY_BASE = 0.45
FUZZY_SPAN = 0.35
TEXT_HIT = 0.35


@dataclass
class Hit:
    entity: Entity
    score: float
    matched_field: str
    matched_text: str = ""

    @property
    def label(self) -> str:
        return self.entity.label()


def _candidate_keys(reg: Registry, ent: Entity) -> list[tuple[str, str]]:
    """返回 [(归一化 key, 字段名)]。"""
    keys: list[tuple[str, str]] = [
        (normalize(ent.id), "id"),
        (normalize(ent.name_en), "en"),
        (normalize(ent.name_zh), "zh"),
    ]
    for alias, eid in reg.aliases.items():
        if eid == ent.id:
            keys.append((normalize(alias), "alias"))
    return [(k, f) for k, f in keys if k]


def _match_one(query: str, ent: Entity, keys: list[tuple[str, str]]) -> Hit | None:
    best: Hit | None = None
    for key, field in keys:
        if key == query:
            score = EXACT_ID if field == "id" else EXACT_NAME
        elif key.startswith(query) or query.startswith(key):
            score = PREFIX
        elif query in key:
            score = SUBSTRING
        else:
            ratio = difflib.SequenceMatcher(None, query, key).ratio()
            if ratio < 0.55:
                continue
            score = FUZZY_BASE + FUZZY_SPAN * ratio
        if best is None or score > best.score:
            best = Hit(ent, score, field, key)
    return best


def _text_match(query: str, ent: Entity) -> float:
    """在说明性文本里找关键词（获取方式、配方提示、备注、效果）。"""
    haystack_parts: list[str] = []
    for field in ("recipe_hint", "obtain", "notes"):
        value = ent.get(field)
        if value:
            haystack_parts.append(str(value))
    for eff in ent.get("special_effects") or ():
        haystack_parts.append(str(eff))
    haystack = normalize(" ".join(haystack_parts))
    if not haystack:
        return 0.0
    if query in haystack:
        return TEXT_HIT
    return 0.0


def search(
    registry: Registry,
    query: str,
    *,
    kind: str | None = None,
    food_type: str | None = None,
    category: str | None = None,
    limit: int = 10,
) -> list[Hit]:
    """按名称/别名检索实体。

    ``kind``：``"dish"``（料理）或 ``"ingredient"``（食材）。
    """
    q = normalize(query)
    if not q:
        return []

    tokens = q.split()
    results: list[Hit] = []
    want_type = normalize(food_type) if food_type else None
    want_cat = normalize(category) if category else None
    for ent in registry.entities.values():
        if kind and ent.kind != kind:
            continue
        if want_type and want_type not in {
            normalize(ent.get("food_type") or ""),
            normalize(ent.get("food_type_zh") or ""),
        }:
            continue
        if want_cat and normalize(ent.get("ingredient_category") or "") != want_cat:
            continue

        keys = _candidate_keys(registry, ent)
        total = 0.0
        matched_field = ""
        matched_text = ""
        for token in tokens:
            hit = _match_one(token, ent, keys)
            if hit is None:
                total = 0.0
                break
            total += hit.score
            if hit.score > (EXACT_ID if matched_field == "id" else 0) or not matched_field:
                matched_field, matched_text = hit.matched_field, hit.matched_text
        if total > 0:
            results.append(Hit(ent, total / len(tokens), matched_field, matched_text))
            continue

        # 兜底：分类名 / 说明文本
        if len(tokens) == 1:
            cat = normalize(ent.get("ingredient_category") or "")
            ftype = normalize(ent.get("food_type_zh") or "")
            if q and (q in cat or q in ftype):
                results.append(Hit(ent, 0.30, "category", cat))
                continue
            score = _text_match(q, ent)
            if score:
                results.append(Hit(ent, score, "text", ""))

    results.sort(key=lambda h: (-h.score, h.entity.is_dish, h.entity.name_zh))
    return results[:limit]


def suggest_names(registry: Registry, query: str, limit: int = 5) -> list[str]:
    """给 CLI 用的「你是不是想找」。"""
    return [h.entity.label() for h in search(registry, query, limit=limit)]


def filter_entities(
    registry: Registry,
    *,
    kind: str | None = None,
    food_type: str | None = None,
    category: str | None = None,
) -> Iterable[Entity]:
    want_type = normalize(food_type) if food_type else None
    want_cat = normalize(category) if category else None
    for ent in registry.entities.values():
        if kind and ent.kind != kind:
            continue
        if want_type and want_type not in {
            normalize(ent.get("food_type") or ""),
            normalize(ent.get("food_type_zh") or ""),
        }:
            continue
        if want_cat and normalize(ent.get("ingredient_category") or "") != want_cat:
            continue
        yield ent
