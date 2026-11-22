# -*- coding: utf-8 -*-
"""数据库加载与索引。"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 全角字符 -> 半角（含常见标点），便于检索时忽略输入法差异
_FULLWIDTH = {
    "，": ",", "。": ".", "、": ",", "：": ":", "；": ";", "（": "(",
    "）": ")", "！": "!", "？": "?", "　": " ", "－": "-", "─": "-",
}


def normalize(text: str) -> str:
    """统一大小写、空白与全角半角，供检索比对使用。"""
    if text is None:
        return ""
    s = unicodedata.normalize("NFKC", str(text)).strip().lower()
    for src, dst in _FULLWIDTH.items():
        s = s.replace(src, dst)
    return " ".join(s.split())


class Entity:
    """数据库中的一条可食用实体（食材 / 生食 / 料理）。"""

    __slots__ = ("raw",)

    def __init__(self, raw: dict[str, Any]):
        self.raw = raw

    # -- 字典式访问 --------------------------------------------------------
    def __getitem__(self, key: str) -> Any:
        return self.raw[key]

    def __contains__(self, key: str) -> bool:
        return key in self.raw

    def get(self, key: str, default: Any = None) -> Any:
        return self.raw.get(key, default)

    def __getattr__(self, name: str) -> Any:
        try:
            return self.raw[name]
        except KeyError as exc:  # pragma: no cover - 防御式
            raise AttributeError(name) from exc

    # -- 常用派生属性 ------------------------------------------------------
    @property
    def id(self) -> str:
        return self.raw["id"]

    @property
    def kind(self) -> str:
        return self.raw.get("kind", "ingredient")

    @property
    def is_dish(self) -> bool:
        return self.kind == "dish"

    @property
    def name_zh(self) -> str:
        return self.raw.get("name_zh") or self.id

    @property
    def name_en(self) -> str:
        return self.raw.get("name_en") or self.id

    @property
    def hunger(self) -> float:
        return float(self.raw.get("stats", {}).get("hunger") or 0)

    @property
    def sanity(self) -> float:
        return float(self.raw.get("stats", {}).get("sanity") or 0)

    @property
    def health(self) -> float:
        return float(self.raw.get("stats", {}).get("health") or 0)

    @property
    def perish(self) -> float | None:
        v = self.raw.get("perish_days")
        return None if v is None else float(v)

    @property
    def effect_tags(self) -> set[str]:
        return set(self.raw.get("effect_tags") or ())

    def label(self) -> str:
        if self.name_en and self.name_en != self.name_zh:
            return f"{self.name_zh}（{self.name_en}）"
        return self.name_zh

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"<Entity {self.id} {self.name_zh}>"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Entity) and other.id == self.id

    def __hash__(self) -> int:
        return hash(self.id)


@dataclass
class Character:
    raw: dict[str, Any]

    def __getattr__(self, name: str) -> Any:
        try:
            return self.raw[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    @property
    def id(self) -> str:
        return self.raw["id"]

    @property
    def name_zh(self) -> str:
        return self.raw.get("name_zh", self.id)

    @property
    def name_en(self) -> str:
        return self.raw.get("name_en", self.id)


@dataclass
class Need:
    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return self.raw["id"]

    @property
    def name_zh(self) -> str:
        return self.raw.get("name_zh", self.id)

    @property
    def effects(self) -> list[dict[str, Any]]:
        return self.raw.get("satisfying_effects") or []


@dataclass
class Registry:
    """整个数据库的只读视图 + 检索索引。"""

    entities: dict[str, Entity]
    dishes: dict[str, Entity]
    ingredients: dict[str, Entity]
    characters: dict[str, Character]
    needs: dict[str, Need]
    effects: dict[str, dict[str, Any]]
    cooking_values: dict[str, dict[str, float]]
    aliases: dict[str, str]
    food_types: dict[str, Any]
    diet_rules: dict[str, dict[str, Any]]
    # 预计算的「示例食材组合」与成本（可选，来自 data/recipes.json）
    recipe_sets: dict[str, list[list[str]]] = field(default_factory=dict)
    recipe_costs: dict[str, float] = field(default_factory=dict)
    # 中文 Wiki 页面链接（可选，来自 data/wiki_links.json）
    wiki_links: dict[str, dict[str, str]] = field(default_factory=dict)
    wiki_search_template: str = ""
    # 归一化检索索引：key -> 实体 id
    index: dict[str, str] = field(default_factory=dict)

    # -- 查询 --------------------------------------------------------------
    def __len__(self) -> int:
        return len(self.entities)

    def __iter__(self) -> Iterable[Entity]:
        return iter(self.entities.values())

    def get(self, key: str) -> Entity | None:
        """按 id / 中文名 / 英文名 / 别名解析实体。"""
        if not key:
            return None
        if key in self.entities:
            return self.entities[key]
        n = normalize(key)
        eid = self.index.get(n)
        if eid:
            return self.entities[eid]
        # 允许“烤肉串（Kabobs）”这类带括号的写法
        head = n.split("（")[0].split("(")[0].strip()
        eid = self.index.get(head)
        return self.entities[eid] if eid else None

    def resolve(self, key: str) -> Entity:
        ent = self.get(key)
        if ent is None:
            raise KeyError(f"数据库中没有找到：{key}")
        return ent

    def character(self, key: str) -> Character | None:
        if not key:
            return None
        if key in self.characters:
            return self.characters[key]
        n = normalize(key)
        for c in self.characters.values():
            if n in {normalize(c.name_zh), normalize(c.name_en), c.id}:
                return c
        return None

    def need(self, key: str) -> Need | None:
        if not key:
            return None
        if key in self.needs:
            return self.needs[key]
        n = normalize(key)
        for nd in self.needs.values():
            keys = {nd.id, normalize(nd.name_zh)}
            keys.update(normalize(a) for a in (nd.raw.get("aliases") or ()))
            if n in keys:
                return nd
        return None

    def cooking_tags(self, prefab: str) -> dict[str, float]:
        """取某个 prefab 在烹饪锅里的食物值（含 *略写* 别名）。"""
        from .cooking import COOK_ALIASES

        name = COOK_ALIASES.get(prefab, prefab)
        return self.cooking_values.get(name, {})

    # -- 中文 Wiki 链接 ----------------------------------------------------
    def wiki_for(self, entity: Entity | str) -> dict[str, str] | None:
        """返回该实体的中文 Wiki 链接。

        ``kind`` 为 ``"page"`` 表示直接命中对应条目；``"search"`` 表示该 wiki
        暂无这个条目的独立页面，退回站内搜索页（两者都是可点的真实链接）。
        """
        from urllib.parse import quote

        ent = self.entities.get(entity) if isinstance(entity, str) else entity
        if ent is None:
            return None
        link = self.wiki_links.get(ent.id)
        if link:
            return {"title": link["title"], "url": link["url"], "kind": "page"}
        if self.wiki_search_template:
            return {
                "title": ent.name_zh,
                "url": self.wiki_search_template + quote(ent.name_zh),
                "kind": "search",
            }
        return None


def _load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def load_registry(data_dir: Path | str | None = None) -> Registry:
    """从 ``data/`` 目录加载全部数据并建立索引。"""
    root = Path(data_dir) if data_dir else DATA_DIR

    entities_raw: list[dict[str, Any]] = _load_json(root / "entities.json")["entities"]
    dishes_raw: list[dict[str, Any]] = _load_json(root / "dishes.json")["dishes"]
    chars_raw = _load_json(root / "characters.json")
    eff_raw = _load_json(root / "effects.json")
    cooking_values = _load_json(root / "cooking_values.json")
    aliases = _load_json(root / "aliases.json")
    food_types = _load_json(root / "food_types.json")

    entities: dict[str, Entity] = {}
    for raw in entities_raw + dishes_raw:
        entities[raw["id"]] = Entity(raw)

    dishes = {e.id: e for e in entities.values() if e.is_dish}
    ingredients = {e.id: e for e in entities.values() if not e.is_dish}

    characters = {
        c["id"]: Character(c) for c in chars_raw.get("characters", [])
    }
    needs = {n["id"]: Need(n) for n in eff_raw.get("needs", [])}
    effects = {e["id"]: e for e in eff_raw.get("effects", [])}

    index: dict[str, str] = {}
    for ent in entities.values():
        for key in (ent.id, ent.name_zh, ent.name_en):
            if not key:
                continue
            n = normalize(key)
            index.setdefault(n, ent.id)
            # 英文名去掉空格/连字符的紧凑写法
            compact = n.replace(" ", "").replace("'", "").replace("-", "")
            index.setdefault(compact, ent.id)
    for alias, eid in aliases.items():
        if eid in entities:
            index.setdefault(normalize(alias), eid)

    recipe_sets: dict[str, list[list[str]]] = {}
    recipe_costs: dict[str, float] = {}
    recipes_path = root / "recipes.json"
    if recipes_path.exists():
        payload = _load_json(recipes_path)
        for dish_id, info in (payload.get("dishes") or {}).items():
            recipe_sets[dish_id] = info.get("combos") or []
            if info.get("cost") is not None:
                recipe_costs[dish_id] = float(info["cost"])

    wiki_links: dict[str, dict[str, str]] = {}
    wiki_search = ""
    wiki_path = root / "wiki_links.json"
    if wiki_path.exists():
        payload = _load_json(wiki_path)
        wiki_links = payload.get("links") or {}
        wiki_search = (payload.get("meta") or {}).get("search_url_template", "")

    return Registry(
        entities=entities,
        dishes=dishes,
        ingredients=ingredients,
        characters=characters,
        needs=needs,
        effects=effects,
        cooking_values=cooking_values,
        aliases=aliases,
        food_types=food_types,
        diet_rules=chars_raw.get("diet_rules", {}),
        recipe_sets=recipe_sets,
        recipe_costs=recipe_costs,
        wiki_links=wiki_links,
        wiki_search_template=wiki_search,
        index=index,
    )
