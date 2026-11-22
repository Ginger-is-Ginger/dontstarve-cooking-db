# -*- coding: utf-8 -*-
"""终端输出格式化（中文等宽对齐、表格、详情卡片）。"""

from __future__ import annotations

import unicodedata
from typing import Iterable, Sequence

from .registry import Entity, Registry

__all__ = [
    "display_width",
    "pad",
    "table",
    "sign",
    "format_perish",
    "format_food_type",
    "format_entity_card",
    "format_effects",
]


def display_width(text: str) -> int:
    """按终端显示宽度计算字符串长度（全角算 2）。"""
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def pad(text: str, width: int, align: str = "left") -> str:
    text = str(text)
    gap = max(0, width - display_width(text))
    if align == "right":
        return " " * gap + text
    if align == "center":
        left = gap // 2
        return " " * left + text + " " * (gap - left)
    return text + " " * gap


def table(
    headers: Sequence[str],
    rows: Iterable[Sequence[str]],
    aligns: Sequence[str] | None = None,
) -> str:
    """生成等宽文本表格。"""
    rows = [[str(c) for c in row] for row in rows]
    aligns = list(aligns or ["left"] * len(headers))
    widths = [display_width(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(widths):
                widths[i] = max(widths[i], display_width(cell))
    sep = "  "
    out = [sep.join(pad(h, widths[i], aligns[i]) for i, h in enumerate(headers))]
    out.append(sep.join("-" * w for w in widths))
    for row in rows:
        out.append(sep.join(pad(c, widths[i], aligns[i]) for i, c in enumerate(row)))
    return "\n".join(out)


def sign(value: float) -> str:
    """把数值格式化成带正负号的短字符串。"""
    if value is None:
        return "-"
    v = float(value)
    if v == int(v):
        return f"{int(v):+d}" if v else "0"
    return f"{v:+.2f}".rstrip("0").rstrip(".")


def format_perish(days: float | None) -> str:
    if days is None:
        return "永不腐烂"
    if days >= 1000:
        return f"{days:g} 天（极长）"
    return f"{days:g} 天"


def format_food_type(ent: Entity) -> str:
    zh = ent.get("food_type_zh") or ent.get("food_type")
    code = ent.get("food_type")
    secondary = ent.get("secondary_food_type")
    text = f"{zh}（{code}）"
    if secondary:
        text += f" + {secondary}"
    return text


def format_effects(ent: Entity) -> list[str]:
    out: list[str] = []
    if ent.get("temperature") == "hot":
        out.append(f"升温 +40，持续 {ent.get('temperature_duration') or 0:g} 秒")
    elif ent.get("temperature") == "cold":
        out.append(f"降温 -40，持续 {ent.get('temperature_duration') or 0:g} 秒")
    for eff in ent.get("special_effects") or ():
        out.append(str(eff))
    return out


def format_entity_card(ent: Entity, registry: Registry) -> str:
    """实体详情卡片。"""
    lines: list[str] = []
    lines.append(f"【{ent.label()}】")
    lines.append(f"  代码 ID     : {ent.id}")
    kind_zh = {"dish": "料理", "ingredient": "食材"}.get(ent.kind, ent.kind)
    lines.append(f"  类别        : {kind_zh}")
    lines.append(f"  食物类型    : {format_food_type(ent)}")
    if ent.get("ingredient_category"):
        lines.append(f"  食材分类    : {ent['ingredient_category']}")
    if ent.kind == "dish":
        station = ent.get("cook_tool") or "-"
        lines.append(
            f"  烹饪工具    : {station}（{ent.get('cook_time_seconds')} 秒，"
            f"优先级 {ent.get('priority')}）"
        )
    else:
        if ent.get("cook_tool"):
            lines.append(f"  加热方式    : {ent.get('cook_tool')}（可烤成另一种食物）")
    lines.append(f"  食用类型    : {ent.get('edible_type') or '-'}")
    lines.append(
        f"  三围        : 饱食 {ent.hunger:g}／理智 {sign(ent.sanity)}／生命 {sign(ent.health)}"
    )
    lines.append(f"  保质期      : {format_perish(ent.perish)}")
    lines.append(f"  堆叠上限    : {ent.get('stack_limit')} 个/格")

    cook = ent.get("cook_values") or {}
    if cook:
        parts = [f"{k} {v:g}" for k, v in sorted(cook.items())]
        lines.append(f"  烹饪锅食物值: {'，'.join(parts)}")
    elif ent.kind == "dish":
        lines.append("  烹饪锅食物值: —（料理是产物，不能再入锅）")
    else:
        lines.append("  烹饪锅食物值: 无（不参与烤锅配方）")

    if ent.kind == "dish" and ent.get("test"):
        lines.append(f"  配方判定    : {ent['test']}")
    if ent.get("recipe_hint"):
        lines.append(f"  配方速记    : {ent['recipe_hint']}")
    if ent.get("obtain"):
        lines.append(f"  获取方式    : {ent['obtain']}")

    effects = format_effects(ent)
    if effects:
        lines.append("  特殊效果    : " + "；".join(effects))

    favs = ent.get("favorite_of") or []
    if favs:
        desc = "，".join(
            f"{f['name_zh']}（饱食 ×{f['multiplier']:g}）" for f in favs
        )
        lines.append(f"  角色最爱    : {desc}")

    if ent.kind == "dish":
        station = ent.get("cook_station") or "crockpot"
        try:
            pot = _shared_pot(registry, station)
            sets = pot.find_ingredient_sets(ent.id, limit=2)
        except Exception:  # pragma: no cover - 数据异常时不影响展示
            sets = []
        if sets:
            rendered = "；".join(_render_combo(combo, registry) for combo in sets)
            lines.append(f"  示例配方    : {rendered}")

    if ent.get("notes"):
        lines.append(f"  备注        : {ent['notes']}")
    src = ent.get("data_source") or "scripts"
    lines.append(f"  数据来源    : {src}")

    wiki = registry.wiki_for(ent)
    if wiki:
        suffix = "" if wiki["kind"] == "page" else "（该 wiki 暂无独立条目，为站内搜索）"
        lines.append(f"  中文 Wiki   : {wiki['url']}{suffix}")
    return "\n".join(lines)


def _render_combo(combo: Iterable[str], registry: Registry) -> str:
    counts: dict[str, int] = {}
    for prefab in combo:
        counts[prefab] = counts.get(prefab, 0) + 1
    parts = []
    for prefab, n in counts.items():
        ent = registry.entities.get(prefab)
        name = ent.name_zh if ent else prefab
        parts.append(name if n == 1 else f"{name}×{n}")
    return " + ".join(parts)


_POT_CACHE: dict[tuple[int, str], object] = {}


def _shared_pot(registry: Registry, station: str = "crockpot"):
    """按 (数据库, 烹饪锅类型) 复用判定器，避免重复编译配方。"""
    from .cooking import CrockPot

    key = (id(registry), station)
    pot = _POT_CACHE.get(key)
    if pot is None:
        pot = CrockPot(registry, station)
        _POT_CACHE[key] = pot
    return pot
