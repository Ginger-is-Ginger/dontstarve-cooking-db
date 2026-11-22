#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按模板录入新条目的导入脚本。

适用场景：游戏更新后公告里有新食材 / 新料理，你把它们按模板写成 JSON，
用这个脚本校验、预览、落盘，并自动重建数据库。

用法::

    python tools/import_entries.py --template                 # 在终端打印模板
    python tools/import_entries.py --template my_entries.json # 让模板生成到文件

    python tools/import_entries.py my_entries.json            # 只校验 + 预览（不写入）
    python tools/import_entries.py my_entries.json --apply    # 写入并重建数据库

常用参数：

    --apply            真正写入 data/custom/ 并重跑 build_data.py / build_recipes.py
    --overwrite        允许覆盖库里已存在的同 id 条目（默认把它当错误报出来）
    --name FILE        指定保存到 data/custom/ 下的文件名（默认取 meta.title）
    --no-build         只写文件，不重建数据库
    --strict           把警告也当作错误（严谨模式）
    --data-dir DIR     指定数据目录（默认仓库里的 data/）

脚本做四件事：

1. **规范化**：补默认值（`kind`、`food_type_zh`、`cook_tool`、`data_source` 等）；
2. **校验**：字段类型、取值域、配方表达式能否编译、配方引用的食材是否存在；
3. **冲突检查**：同 id、别名抢占；
4. **落盘 + 重建**：写入 ``data/custom/`` 后重跑构建，最后再验证新料理能否反解出配方。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dstfood.formatting import table  # noqa: E402
from dstfood.luaexpr import LuaEvalError, compile_lua_test  # noqa: E402

DEFAULT_DATA_DIR = ROOT / "data"
CUSTOM_DIR = "custom"

#: 合法的食物类型（12 类核心 + 扩展）
FOOD_TYPES = {
    "MEAT": "肉类", "FISH": "鱼类", "VEGGIE": "蔬菜类", "FRUIT": "水果类",
    "EGG": "蛋类", "DAIRY": "乳制品", "SWEETENER": "甜味剂", "FAT": "脂肪",
    "MONSTER": "怪物食物", "DECORATION": "装饰", "MAGIC": "魔法",
    "INEDIBLE": "不可食用", "GOODIES": "甜点", "GENERIC": "通用",
    "ROUGHAGE": "粗饲料", "ELEMENTAL": "元素", "BERRY": "浆果", "SEED": "种子",
}

#: 烹饪锅能识别的食物值标签
COOK_TAGS = {
    "meat", "fish", "veggie", "fruit", "egg", "dairy", "sweetener",
    "fat", "monster", "decoration", "magic", "inedible", "frozen", "seed",
}

STATIONS = {"crockpot": "烹饪锅", "portablecookpot": "便携烹饪锅"}

ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
NAME_RE = re.compile(r"names\.([A-Za-z_][A-Za-z0-9_]*)")


# ---------------------------------------------------------------------------
# 模板
# ---------------------------------------------------------------------------

def build_template() -> dict[str, Any]:
    """返回一份可直接编辑的模板（``_`` 开头的键不会被导入）。"""
    return {
        "_readme": (
            "这是录入模板。把 ``_examples`` 里的示例复制到 ingredients / dishes 数组里，"
            "改成你要新增的条目，然后运行：\n"
            "  python tools/import_entries.py 本文件.json          # 先校验\n"
            "  python tools/import_entries.py 本文件.json --apply  # 确认无误后写入\n"
            "字段含义见 docs/录入条目指南.md；数组留空表示这一类不新增。"
        ),
        "_字段说明": {
            "ingredients[]": {
                "id": "代码英文 id（= 游戏 prefab 名），小写字母开头，唯一",
                "name_zh": "中文名（必填）",
                "name_en": "英文名（必填）",
                "food_type": f"食物类型，取值：{' / '.join(FOOD_TYPES)}",
                "ingredient_category": "食材分类，如 肉类 / 蔬菜类 / 菌类 / 其他",
                "stats": {"hunger": "饱食度", "sanity": "理智", "health": "生命"},
                "perish_days": "保质期（天）；写 null 表示永不腐烂",
                "stack_limit": "堆叠上限，默认 40",
                "edible_type": "生食 / 烹饪后食用 / 不可食用 / 料理",
                "cook_values": "烹饪锅食物值，如 {\"meat\": 1.0}；不参与锅配方就写 {}",
                "obtain": "获取方式（必填，一句话即可）",
                "cook_tool": "可否上火烤：写 \"营火\" 或 null",
                "special_effects": ["特殊食用效果，一条一句"],
                "extra_tags": ["附加标签，如 cooked / dried / long_shelf"],
                "rarity": "获取难度 1~5，省略则自动按 3",
                "aliases": ["别名，便于检索，如 西红柿"],
                "notes": "备注",
            },
            "dishes[]": {
                "id": "代码英文 id（= 游戏 prefab 名）",
                "name_zh": "中文名（必填）",
                "name_en": "英文名（必填）",
                "food_type": f"食物类型，取值：{' / '.join(FOOD_TYPES)}",
                "secondary_food_type": "次要类型，如 MONSTER；没有写 null",
                "stats": {"hunger": "饱食度", "sanity": "理智", "health": "生命"},
                "perish_days": "保质期（天）；null 表示永不腐烂",
                "stack_limit": "堆叠上限，默认 40",
                "cook_station": "crockpot（烹饪锅）或 portablecookpot（沃利便携锅）",
                "cook_time_seconds": "烹饪时间（秒），游戏里是 cooktime×20",
                "priority": "配方优先级，数字越大越优先",
                "test": "★ 必填：游戏原始 Lua 判定式，如 tags.meat and not tags.inedible",
                "recipe_hint": "给玩家看的一句配方速记",
                "temperature": "hot / cold / null（升温或降温）",
                "temperature_duration": "温标持续秒数",
                "special_effects": ["特殊效果描述"],
                "extra_tags": ["附加标签"],
                "aliases": ["别名"],
                "notes": "备注",
            },
            "characters[]": {
                "id": "角色 id，如 wilson",
                "name_zh": "中文名",
                "name_en": "英文名",
                "favorite_food": "最喜欢的食物的 id（会自动算亲和倍率）",
                "diet_rules": ["可选，引用已有规则 id，如 meat_only / no_meat"],
                "notes": "备注",
            },
            "aliases": "额外的中文别名映射，如 {\"西红柿\": \"tomato\"}",
        },
        "meta": {
            "title": "2026-02 更新（示例标题，会用作保存的文件名）",
            "source": "官方更新公告链接",
            "note": "本次新增了什么",
        },
        "ingredients": [],
        "dishes": [],
        "characters": [],
        "aliases": {},
        "_examples": {
            "ingredients": [
                {
                    "id": "example_berry",
                    "name_zh": "示例浆果",
                    "name_en": "Example Berry",
                    "food_type": "FRUIT",
                    "ingredient_category": "水果类",
                    "stats": {"hunger": 12.5, "sanity": 0, "health": 3},
                    "perish_days": 6,
                    "stack_limit": 40,
                    "edible_type": "生食",
                    "cook_values": {"fruit": 0.5},
                    "obtain": "采集示例浆果丛",
                    "cook_tool": "营火",
                    "special_effects": [],
                    "extra_tags": [],
                    "rarity": 2,
                    "aliases": ["示例莓"],
                    "notes": "这是一条示例，请删除或改写后使用",
                }
            ],
            "dishes": [
                {
                    "id": "example_soup",
                    "name_zh": "示例浓汤",
                    "name_en": "Example Soup",
                    "food_type": "MEAT",
                    "secondary_food_type": None,
                    "stats": {"hunger": 62.5, "sanity": 5, "health": 20},
                    "perish_days": 10,
                    "stack_limit": 40,
                    "cook_station": "crockpot",
                    "cook_time_seconds": 20,
                    "priority": 10,
                    "test": "tags.meat and tags.meat >= 1 and not tags.inedible",
                    "recipe_hint": "肉 ≥1，且不含不可食用",
                    "temperature": None,
                    "temperature_duration": 0,
                    "special_effects": [],
                    "extra_tags": [],
                    "aliases": [],
                    "notes": "这是一条示例，请删除或改写后使用",
                }
            ],
        },
    }


# ---------------------------------------------------------------------------
# 规范化
# ---------------------------------------------------------------------------

def _num(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    return float(value)


def _int(value: Any, default: int) -> int:
    """注意：0 是合法值，不能用 ``value or default`` 掩盖。"""
    if value is None or value == "":
        return default
    return int(value)


def normalize_stats(raw: Any) -> dict[str, float]:
    stats = raw if isinstance(raw, dict) else {}
    return {
        "hunger": _num(stats.get("hunger")),
        "sanity": _num(stats.get("sanity")),
        "health": _num(stats.get("health")),
    }


def _str_list(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    return [str(x) for x in value if str(x).strip()]


def normalize_ingredient(raw: dict, existing: dict | None = None) -> dict[str, Any]:
    food_type = str(raw.get("food_type") or "OTHER").upper()
    if "cook_values" in raw:
        cook = dict(raw.get("cook_values") or {})
    elif existing is not None:
        cook = dict(existing.get("cook_values") or {})
    else:
        cook = {}
    return {
        "id": str(raw.get("id") or "").strip(),
        "name_zh": str(raw.get("name_zh") or "").strip(),
        "name_en": str(raw.get("name_en") or "").strip(),
        "kind": "ingredient",
        "food_type": food_type,
        "food_type_zh": FOOD_TYPES.get(food_type, food_type),
        "ingredient_category": str(raw.get("ingredient_category") or "其他").strip(),
        "cook_values": {str(k): float(v) for k, v in cook.items()},
        "stats": normalize_stats(raw.get("stats")),
        "perish_days": None if raw.get("perish_days") is None
        else float(raw["perish_days"]),
        "stack_limit": _int(raw.get("stack_limit"), 40),
        "edible_type": str(raw.get("edible_type") or "生食").strip(),
        "cookable_on_fire": bool(raw.get("cook_tool")),
        "cook_tool": raw.get("cook_tool") or None,
        "obtain": str(raw.get("obtain") or "").strip(),
        "special_effects": _str_list(raw.get("special_effects")),
        "extra_tags": _str_list(raw.get("extra_tags")),
        "favorite_of": [],
        "rarity": int(raw["rarity"]) if raw.get("rarity") is not None else None,
        "data_source": str(raw.get("data_source") or "custom"),
        "notes": str(raw.get("notes") or "").strip(),
        "aliases": _str_list(raw.get("aliases")),
    }


def normalize_dish(raw: dict) -> dict[str, Any]:
    food_type = str(raw.get("food_type") or "GENERIC").upper()
    station = str(raw.get("cook_station") or "crockpot").strip()
    secondary = raw.get("secondary_food_type")
    temperature = raw.get("temperature")
    return {
        "id": str(raw.get("id") or "").strip(),
        "name_zh": str(raw.get("name_zh") or "").strip(),
        "name_en": str(raw.get("name_en") or "").strip(),
        "kind": "dish",
        "food_type": food_type,
        "food_type_zh": FOOD_TYPES.get(food_type, food_type),
        "secondary_food_type": str(secondary).upper() if secondary else None,
        "cook_values": {},
        "stats": normalize_stats(raw.get("stats")),
        "perish_days": None if raw.get("perish_days") is None
        else float(raw["perish_days"]),
        "stack_limit": _int(raw.get("stack_limit"), 40),
        "edible_type": str(raw.get("edible_type") or "料理").strip(),
        "cook_tool": STATIONS.get(station, "烹饪锅"),
        "cook_station": station,
        "cook_time_seconds": _int(raw.get("cook_time_seconds"), 20),
        "priority": _int(raw.get("priority"), 0),
        "test": str(raw.get("test") or "").strip(),
        "temperature": temperature if temperature in {"hot", "cold"} else None,
        "temperature_duration": _int(raw.get("temperature_duration"), 0),
        "special_effects": _str_list(raw.get("special_effects")),
        "extra_tags": _str_list(raw.get("extra_tags")),
        "favorite_of": [],
        "recipe_hint": str(raw.get("recipe_hint") or "").strip(),
        "data_source": str(raw.get("data_source") or "custom"),
        "notes": str(raw.get("notes") or "").strip(),
        "aliases": _str_list(raw.get("aliases")),
    }


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------

def validate_common(rec: dict, errors: list[str], warnings: list[str],
                    existing_ids: set[str], imported_ids: set[str],
                    allow_overwrite: bool) -> None:
    rid = rec["id"]
    label = f"{rid or '(缺少 id)'}"

    if not rid:
        errors.append(f"{label}：缺少 id")
    elif not ID_RE.match(rid):
        errors.append(f"{label}：id 只能由小写字母、数字、下划线组成，且以字母开头")
    elif rid in imported_ids:
        errors.append(f"{label}：本次导入里 id 重复")
    elif rid in existing_ids and not allow_overwrite:
        errors.append(f"{label}：库里已存在同 id 条目，"
                      f"确实要覆盖请加 --overwrite")

    if not rec["name_zh"]:
        errors.append(f"{label}：缺少 name_zh（中文名）")
    if not rec["name_en"]:
        warnings.append(f"{label}：缺少 name_en（英文名），检索会少一个入口")
    if rec["food_type"] not in FOOD_TYPES:
        errors.append(f"{label}：food_type={rec['food_type']!r} 不合法，"
                      f"可选 {' / '.join(sorted(FOOD_TYPES))}")

    stats = rec["stats"]
    for key, low, high in (("hunger", -50, 300), ("sanity", -100, 100),
                           ("health", -100, 150)):
        value = stats[key]
        if not isinstance(value, (int, float)):
            errors.append(f"{label}：stats.{key} 必须是数字")
        elif not (low <= value <= high):
            warnings.append(f"{label}：stats.{key}={value:g} 超出常见范围 "
                            f"[{low}, {high}]，确认一下？")

    perish = rec["perish_days"]
    if perish is not None:
        if perish <= 0:
            errors.append(f"{label}：perish_days 必须为正数或 null")
        elif perish > 100000:
            warnings.append(f"{label}：perish_days={perish:g} 非常大，"
                            f"永不腐烂请写 null")

    if not isinstance(rec["stack_limit"], int) or not (1 <= rec["stack_limit"] <= 999):
        errors.append(f"{label}：stack_limit 必须是 1~999 的整数")

    if rec.get("rarity") is not None and not (1 <= rec["rarity"] <= 5):
        errors.append(f"{label}：rarity 取值 1~5")


def validate_ingredient(rec: dict, errors: list[str], warnings: list[str]) -> None:
    rid = rec["id"]
    for tag, value in rec["cook_values"].items():
        if tag not in COOK_TAGS:
            errors.append(f"{rid}：cook_values 里的 {tag!r} 不是合法的食物值标签，"
                          f"可选 {' / '.join(sorted(COOK_TAGS))}")
        elif not isinstance(value, (int, float)) or value <= 0:
            errors.append(f"{rid}：cook_values.{tag} 必须是正数")
        elif value > 8:
            warnings.append(f"{rid}：cook_values.{tag}={value:g} 偏大（常见 ≤4）")

    if not rec["obtain"]:
        errors.append(f"{rid}：缺少 obtain（获取方式）")
    if not rec["cook_values"]:
        warnings.append(f"{rid}：cook_values 为空，这个食材将不参与烹饪锅配方")
    if rec["cookable_on_fire"] and not rec["cook_tool"]:
        warnings.append(f"{rid}：填了 cook_tool 但值为空")


def validate_dish(rec: dict, errors: list[str], warnings: list[str],
                  known_names: set[str]) -> None:
    rid = rec["id"]
    test = rec["test"]
    if not test:
        errors.append(f"{rid}：缺少 test（配方判定式，必填）")
    else:
        try:
            compile_lua_test(test)
        except LuaEvalError as exc:
            errors.append(f"{rid}：test 无法解析 —— {exc}")
        else:
            refs = set(NAME_RE.findall(test))
            unknown = sorted(r for r in refs if r not in known_names)
            if unknown:
                warnings.append(
                    f"{rid}：test 引用了库里没有的食材 {unknown}，"
                    f"如果是这次新增的请一并导入，否则拼写要核对")
            if test.strip() in {"true", "1"}:
                warnings.append(f"{rid}：test 恒为真，会抢在所有料理前面，确认一下？")

    if rec["cook_station"] not in STATIONS:
        errors.append(f"{rid}：cook_station 只能是 crockpot 或 portablecookpot")
    if rec["cook_time_seconds"] <= 0:
        errors.append(f"{rid}：cook_time_seconds 必须为正")
    elif rec["cook_time_seconds"] % 5 != 0:
        warnings.append(f"{rid}：cook_time_seconds={rec['cook_time_seconds']} 不是 5 的倍数，"
                        f"游戏里是 cooktime×20")
    if rec["temperature"] and rec["temperature_duration"] <= 0:
        warnings.append(f"{rid}：填了 temperature 但 duration 为 0，温标不会生效")
    if not rec["recipe_hint"]:
        warnings.append(f"{rid}：建议补一个 recipe_hint（给玩家看的配方速记）")


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------

def print_report(payload: dict, result: dict) -> None:
    rows = []
    for item in result["ingredients"]:
        rec = item["record"]
        rows.append([
            "食材", rec["name_zh"] or "-", rec["id"] or "-",
            "覆盖" if item["action"] == "replace" else "新增",
            f"{rec['food_type_zh']}",
            f"{rec['stats']['hunger']:g}/{rec['stats']['sanity']:+g}/{rec['stats']['health']:+g}",
            "、".join(f"{k}={v:g}" for k, v in rec["cook_values"].items()) or "—",
        ])
    for item in result["dishes"]:
        rec = item["record"]
        rows.append([
            "料理", rec["name_zh"] or "-", rec["id"] or "-",
            "覆盖" if item["action"] == "replace" else "新增",
            f"{rec['food_type_zh']}",
            f"{rec['stats']['hunger']:g}/{rec['stats']['sanity']:+g}/{rec['stats']['health']:+g}",
            f"优先级 {rec['priority']}",
        ])
    for item in result["characters"]:
        rec = item["record"]
        rows.append(["角色", rec.get("name_zh", "-"), rec.get("id", "-"),
                     "覆盖" if item["action"] == "replace" else "新增", "-", "-", "-"])

    if rows:
        print()
        print(table(
            ["类型", "名称", "id", "动作", "食物类型", "饱食/理智/生命", "备注"],
            rows, ["center", "left", "left", "center", "center", "center", "left"]))

    if result["aliases"]:
        print()
        print("别名：" + "、".join(f"{k}→{v}" for k, v in result["aliases"].items()))

    if result["warnings"]:
        print()
        print(f"⚠ 警告 {len(result['warnings'])} 条：")
        for warn in result["warnings"]:
            print(f"   · {warn}")

    if result["errors"]:
        print()
        print(f"✗ 错误 {len(result['errors'])} 条（修好后再导入）：")
        for err in result["errors"]:
            print(f"   · {err}")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def _load_registry(data_dir: Path):
    from dstfood.registry import load_registry

    try:
        return load_registry(data_dir)
    except FileNotFoundError:
        return None


def _slugify(text: str, fallback: str) -> str:
    text = (text or "").strip()
    text = re.sub(r"[\\/:*?\"<>|\s]+", "_", text)
    text = text.strip("_")
    return text[:60] or fallback


def _run(script: str, data_dir: Path) -> bool:
    cmd = [sys.executable, str(ROOT / "tools" / script), "--data-dir", str(data_dir)]
    print("  $ " + " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if proc.stdout.strip():
        for line in proc.stdout.strip().splitlines():
            print("    " + line)
    if proc.returncode != 0:
        print(f"    ! {script} 失败（退出码 {proc.returncode}）")
        if proc.stderr.strip():
            for line in proc.stderr.strip().splitlines()[-8:]:
                print("    " + line)
        return False
    return True


def import_file(path: Path, *, data_dir: Path, apply: bool, overwrite: bool,
                name: str | None, build: bool, strict: bool) -> int:
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        print(f"找不到文件：{path}")
        return 1
    except json.JSONDecodeError as exc:
        print(f"{path.name} 不是合法 JSON：{exc}")
        print("提示：JSON 不能有注释和结尾多余逗号；中文引号也不行。")
        return 1
    if not isinstance(raw, dict):
        print("顶层必须是一个对象，形如 {\"ingredients\": [...], \"dishes\": [...]}")
        return 1

    reg = _load_registry(data_dir)
    existing_ids = set(reg.entities) if reg else set()
    existing_aliases = dict(reg.aliases) if reg else {}

    errors: list[str] = []
    warnings: list[str] = []
    result: dict[str, Any] = {"ingredients": [], "dishes": [], "characters": [],
                              "aliases": {}, "errors": errors, "warnings": warnings}

    imported_ids: set[str] = set()
    new_ingredient_ids: set[str] = set()
    pending_aliases: dict[str, str] = {}

    # -- 食材 ------------------------------------------------------------
    for raw_rec in raw.get("ingredients") or []:
        if not isinstance(raw_rec, dict):
            errors.append("ingredients 里每一项都必须是对象")
            continue
        rid = str(raw_rec.get("id") or "").strip()
        existing = reg.entities.get(rid) if reg and rid in reg.entities else None
        try:
            rec = normalize_ingredient(raw_rec, existing)
        except (TypeError, ValueError) as exc:
            errors.append(f"{rid or '(缺少 id)'}：数值字段无法解析（{exc}）")
            continue
        for alias in rec.pop("aliases", []):
            pending_aliases.setdefault(alias, rec["id"])
        validate_common(rec, errors, warnings, existing_ids, imported_ids, overwrite)
        validate_ingredient(rec, errors, warnings)
        imported_ids.add(rec["id"])
        new_ingredient_ids.add(rec["id"])
        result["ingredients"].append({
            "record": rec,
            "action": "replace" if rec["id"] in existing_ids else "add",
        })

    # -- 料理 ------------------------------------------------------------
    known_names = set()
    if reg:
        known_names |= set(reg.entities)
        known_names |= set(reg.cooking_values)
    known_names |= imported_ids

    for raw_rec in raw.get("dishes") or []:
        if not isinstance(raw_rec, dict):
            errors.append("dishes 里每一项都必须是对象")
            continue
        rid = str(raw_rec.get("id") or "").strip()
        try:
            rec = normalize_dish(raw_rec)
        except (TypeError, ValueError) as exc:
            errors.append(f"{rid or '(缺少 id)'}：数值字段无法解析（{exc}）")
            continue
        for alias in rec.pop("aliases", []):
            pending_aliases.setdefault(alias, rec["id"])
        validate_common(rec, errors, warnings, existing_ids, imported_ids, overwrite)
        validate_dish(rec, errors, warnings, known_names)
        imported_ids.add(rec["id"])
        result["dishes"].append({
            "record": rec,
            "action": "replace" if rec["id"] in existing_ids else "add",
        })

    # -- 角色 ------------------------------------------------------------
    for raw_rec in raw.get("characters") or []:
        if not isinstance(raw_rec, dict):
            errors.append("characters 里每一项都必须是对象")
            continue
        rec = {
            "id": str(raw_rec.get("id") or "").strip(),
            "name_zh": str(raw_rec.get("name_zh") or "").strip(),
            "name_en": str(raw_rec.get("name_en") or "").strip(),
            "favorite_food": raw_rec.get("favorite_food") or None,
            "diet_rules": _str_list(raw_rec.get("diet_rules")),
            "notes": str(raw_rec.get("notes") or "").strip(),
        }
        if not rec["id"] or not ID_RE.match(rec["id"]):
            errors.append(f"{rec['id'] or '(缺少 id)'}：角色 id 不合法")
        if not rec["name_zh"]:
            errors.append(f"{rec['id']}：角色缺少 name_zh")
        fav = rec["favorite_food"]
        if fav and fav not in (known_names | imported_ids):
            warnings.append(f"{rec['id']}：最喜欢的食物 {fav!r} 不在库里（可能是本次新增）")
        result["characters"].append({"record": rec, "action": "add"})

    # -- 别名（记录自带 + 文件顶层 aliases）-------------------------------
    bundle_ids = known_names | imported_ids
    merged_aliases = dict(pending_aliases)
    for alias, target in (raw.get("aliases") or {}).items():
        merged_aliases.setdefault(str(alias).strip(), str(target).strip())
    for alias, target in merged_aliases.items():
        alias = str(alias).strip()
        target = str(target).strip()
        if not alias or not target:
            continue
        if target not in bundle_ids:
            warnings.append(f"别名「{alias}」指向的 {target!r} 不存在")
            continue
        if alias in existing_aliases and existing_aliases[alias] != target:
            warnings.append(f"别名「{alias}」已被 {existing_aliases[alias]!r} 占用，"
                            f"本次导入不会覆盖")
            continue
        result["aliases"][alias] = target

    # -- 打印 ------------------------------------------------------------
    title = (raw.get("meta") or {}).get("title") if isinstance(raw.get("meta"), dict) else None
    print("=" * 68)
    print(f" 导入文件：{path.name}")
    if title:
        print(f" 批次标题：{title}")
    meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
    for key, label in (("source", "来源"), ("note", "说明")):
        if meta.get(key):
            print(f" {label}：{meta[key]}")
    print("=" * 68)
    print_report(raw, result)

    total = len(result["ingredients"]) + len(result["dishes"]) + len(result["characters"])
    if not total and not result["aliases"]:
        print("\n这个文件里没有要导入的条目（ingredients / dishes / characters 都是空的）。")
        return 1

    if errors:
        print(f"\n共 {len(errors)} 处错误，未写入任何内容。")
        return 1
    if strict and warnings:
        print(f"\n--strict 模式下 {len(warnings)} 条警告也算失败，未写入任何内容。")
        return 1

    adds = sum(1 for x in result["ingredients"] + result["dishes"] + result["characters"]
               if x["action"] == "add")
    replaces = total - adds
    print(f"\n校验通过：新增 {adds} 条，覆盖 {replaces} 条，"
          f"别名 {len(result['aliases'])} 个。")

    if not apply:
        print("\n这只是预览，还没有写入。确认无误后加 --apply 正式导入：")
        print(f"   python tools/import_entries.py {path.name} --apply")
        return 0

    # -- 落盘 ------------------------------------------------------------
    folder = data_dir / CUSTOM_DIR
    folder.mkdir(parents=True, exist_ok=True)
    default_name = _slugify(title or path.stem, "imported")
    out_path = folder / f"{_slugify(name, default_name) if name else default_name}.json"
    payload = {
        "meta": dict(meta, source=meta.get("source") or str(path.name)),
        "ingredients": [x["record"] for x in result["ingredients"]],
        "dishes": [x["record"] for x in result["dishes"]],
        "characters": [x["record"] for x in result["characters"]],
        "aliases": result["aliases"],
    }
    existed = out_path.exists()
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(f"\n已{'覆盖' if existed else '写入'}：{out_path}")

    if not build:
        print("（--no-build：跳过重建，记得手动跑 "
              "tools/build_data.py 与 tools/build_recipes.py）")
        return 0

    print("\n重建数据库：")
    if not _run("build_data.py", data_dir):
        return 1
    if not _run("build_recipes.py", data_dir):
        return 1

    # -- 重建后复检 ------------------------------------------------------
    print("\n复检新条目：")
    from dstfood.cooking import CrockPot
    from dstfood.registry import load_registry

    reg2 = load_registry(data_dir)
    pot = CrockPot(reg2, "portablecookpot")
    problems = 0
    for item in result["ingredients"]:
        rec = item["record"]
        if rec["id"] not in reg2.entities:
            print(f"   ✗ 食材 {rec['id']} 没有出现在数据库里")
            problems += 1
            continue
        ent = reg2.entities[rec["id"]]
        extra = ""
        if ent.get("cook_values"):
            extra = "（锅内：" + "、".join(
                f"{k} {v:g}" for k, v in ent["cook_values"].items()) + "）"
        print(f"   ✓ 食材 {ent.name_zh}（{ent.id}）{extra}")
    for item in result["dishes"]:
        rec = item["record"]
        if rec["id"] not in reg2.entities:
            print(f"   ✗ 料理 {rec['id']} 没有出现在数据库里")
            problems += 1
            continue
        sets = pot.find_ingredient_sets(rec["id"], limit=1)
        if sets:
            text = " + ".join(
                reg2.entities[i].name_zh if i in reg2.entities else i for i in sets[0])
            print(f"   ✓ 料理 {reg2.entities[rec['id']].name_zh}（{rec['id']}）"
                  f"示例配方：{text}")
        else:
            print(f"   ⚠ 料理 {rec['id']} 已入库，但反解不出任何 4 格组合 —— "
                  f"请检查 test 判定式")
            problems += 1

    print()
    if problems:
        print(f"导入完成，但有 {problems} 处需要人工看一下（数据已写入）。")
    else:
        print("导入完成 ✅")
    print("建议补一条单元测试并跑一遍： python -m unittest discover -s tests")
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # pragma: no cover
        pass

    parser = argparse.ArgumentParser(
        prog="import_entries",
        description="按模板录入新食材 / 新料理，校验后写入 data/custom/ 并重建数据库",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
示例：
  python tools/import_entries.py --template                    # 看模板
  python tools/import_entries.py --template my.json            # 模板写进文件
  python tools/import_entries.py my.json                       # 只校验
  python tools/import_entries.py my.json --apply                # 校验并写入
  python tools/import_entries.py fix.json --apply --overwrite   # 覆盖同 id 条目
""",
    )
    parser.add_argument("file", nargs="?", help="要导入的 JSON 文件")
    parser.add_argument("--apply", action="store_true", help="真正写入并重建数据库")
    parser.add_argument("--overwrite", action="store_true",
                        help="允许覆盖库里已存在的同 id 条目")
    parser.add_argument("--name", help="保存到 data/custom/ 的文件名")
    parser.add_argument("--no-build", action="store_true", help="只写文件，不重建")
    parser.add_argument("--strict", action="store_true", help="把警告也当错误")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR,
                        help="数据目录，默认 ./data")
    parser.add_argument("--template", nargs="?", const="-", default=None,
                        metavar="PATH", help="输出录入模板（省略 PATH 则打印到终端）")
    args = parser.parse_args(argv)

    if args.template is not None:
        text = json.dumps(build_template(), ensure_ascii=False, indent=2)
        if args.template == "-":
            print(text)
        else:
            Path(args.template).write_text(text + "\n", encoding="utf-8")
            print(f"模板已写入 {args.template}")
            print("填好后运行： python tools/import_entries.py "
                  f"{args.template}")
        return 0

    if not args.file:
        parser.print_help()
        return 2

    return import_file(
        Path(args.file),
        data_dir=args.data_dir,
        apply=args.apply,
        overwrite=args.overwrite,
        name=args.name,
        build=not args.no_build,
        strict=args.strict,
    )


if __name__ == "__main__":
    raise SystemExit(main())
