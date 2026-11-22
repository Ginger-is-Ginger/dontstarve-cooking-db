# -*- coding: utf-8 -*-
"""构建 ``data/*.json`` 数据库（构建期工具，运行期不需要它）。

数据来源
--------
1. 《饥荒：联机版》游戏脚本快照
   https://github.com/taichunmin/dont-starve-together-game-scripts
   - ``scripts/tuning.lua``                 数值档位常量（HEALING_* / CALORIES_* / PERISH_* / STACK_SIZE_*）
   - ``scripts/cooking.lua``                食材食物值（AddIngredientValues）与别名
   - ``scripts/preparedfoods.lua``          烹饪锅配方（test / priority / 属性）
   - ``scripts/preparedfoods_warly.lua``    便携烹饪锅（沃利）配方
   - ``scripts/preparednonfoods.lua``       非食物产物（琥珀蜜）
   - ``scripts/prefabs/preparedfoods.lua``  菜肴堆叠上限（STACK_SIZE_SMALLITEM = 40）
   - ``scripts/prefabs/meats.lua``          肉类属性与堆叠上限
   - ``scripts/prefabs/veggies.lua``        农作作物属性与堆叠上限
   - ``scripts/components/stackable.lua``   堆叠上限默认值（STACK_SIZE_MEDITEM = 20）
2. Don't Starve Wiki (wiki.gg) 的 MediaWiki API
   - ``Dishes`` / ``Crock Pot/Recipe Table``      配方总表与优先级
   - ``Food/Table``                               食材三围与保质期
   - ``Food Value/DST``                           烹饪食物值分类
   - ``Food Type/DST``                            食物类型（12 类）与角色饮食限制
   - ``Food/DST``（#Favorite Food）               角色最喜欢的食物

运行：``python tools/build_data.py``
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# ---------------------------------------------------------------------------
# 常量：来自 tuning.lua
# ---------------------------------------------------------------------------

# 食物类型（游戏内 FOODTYPE），中文名见 food_types.json
FOODTYPE_ZH = {
    "VEGGIE": "蔬菜类",
    "MEAT": "肉类",
    "FISH": "鱼类",
    "EGG": "蛋类",
    "DAIRY": "乳制品",
    "FRUIT": "水果类",
    "SWEETENER": "甜味剂",
    "FAT": "脂肪",
    "MONSTER": "怪物食物",
    "DECORATION": "装饰",
    "MAGIC": "魔法",
    "INEDIBLE": "不可食用",
    "GOODIES": "甜点",
    "GENERIC": "通用",
    "ROUGHAGE": "粗饲料",
    "ELEMENTAL": "元素",
    "BERRY": "浆果",
    "SEED": "种子",
}

# 「最喜欢的食物」亲和倍率：把该食物提供的饱食度乘以倍率，使其恰好 +15 饱食
AFFINITY_TIERS = [
    (9.375, 2.6, "AFFINITY_15_CALORIES_TINY"),
    (12.5, 2.2, "AFFINITY_15_CALORIES_SMALL"),
    (25.0, 1.6, "AFFINITY_15_CALORIES_MED"),
    (37.5, 1.4, "AFFINITY_15_CALORIES_LARGE"),
    (75.0, 1.2, "AFFINITY_15_CALORIES_HUGE"),
    (float("inf"), 1.1, "AFFINITY_15_CALORIES_SUPERHUGE"),
]


def affinity_for(hunger: float):
    """按饱食度档位给出亲和倍率（游戏内即'额外 +15 饱食'）。"""
    for limit, mult, name in AFFINITY_TIERS:
        if hunger <= limit:
            return mult, name
    return 1.1, "AFFINITY_15_CALORIES_SUPERHUGE"


# ---------------------------------------------------------------------------
# 食材 / 生食
# ---------------------------------------------------------------------------

INGREDIENTS: list[dict] = []


def ing(
    id,
    zh,
    en,
    category,
    food_type,
    stats,
    perish,
    stack,
    edible,
    obtain,
    *,
    cook=None,
    effects=None,
    tags=None,
    src="scripts",
    notes="",
    tool=None,
):
    INGREDIENTS.append(
        {
            "id": id,
            "name_zh": zh,
            "name_en": en,
            "kind": "ingredient",
            "food_type": food_type,
            "food_type_zh": FOODTYPE_ZH.get(food_type, food_type),
            "ingredient_category": category,
            "cook_values": cook or {},
            "stats": {"hunger": stats[0], "sanity": stats[1], "health": stats[2]},
            "perish_days": perish,
            "stack_limit": stack,
            "edible_type": edible,
            "cookable_on_fire": bool(tool),
            "cook_tool": tool,
            "obtain": obtain,
            "special_effects": effects or [],
            "extra_tags": tags or [],
            "favorite_of": [],
            "data_source": src,
            "notes": notes,
        }
    )


# --- 肉类 ---------------------------------------------------------------
ing("meat", "大肉", "Meat", "肉类", "MEAT", (25, -10, 1), 6, 20,
    "生食", "击杀野牛/猪人/兔人等；猪人喂食后也会掉落", cook={"meat": 1}, tool="营火",
    notes="生吃扣理智；可做成肉干")
ing("meat_cooked", "熟大肉", "Cooked Meat", "肉类", "MEAT", (25, 0, 3), 10, 20,
    "生食", "把大肉放到营火/火堆上烤", cook={"meat": 1}, tags=["cooked"])
ing("meat_dried", "肉干", "Jerky", "肉类", "MEAT", (25, 15, 20), 20, 20,
    "生食", "把大肉挂到晒肉架上晾干", cook={"meat": 1}, tags=["cooked", "dried"])
ing("monstermeat", "怪物肉", "Monster Meat", "肉类", "MEAT", (18.75, -15, -20), 6, 20,
    "生食", "击杀蜘蛛/猎犬/触手等怪物；猪人变身也会掉落", cook={"meat": 1, "monster": 1},
    tool="营火", notes="生吃大幅扣生命与理智，是「怪物食物」")
ing("monstermeat_cooked", "熟怪物肉", "Cooked Monster Meat", "肉类", "MEAT",
    (18.75, -10, -3), 15, 20, "生食", "把怪物肉放到营火/火堆上烤",
    cook={"meat": 1, "monster": 1}, tags=["cooked"])
ing("monstermeat_dried", "怪物肉干", "Monster Jerky", "肉类", "MEAT",
    (18.75, -5, -3), 20, 20, "生食", "把怪物肉挂到晒肉架上晾干",
    cook={"meat": 1, "monster": 1}, tags=["cooked", "dried"])
ing("smallmeat", "小肉", "Morsel", "肉类", "MEAT", (12.5, -10, 0), 6, 40,
    "生食", "击杀兔子/鸟/小动物；拆解小型尸体", cook={"meat": 0.5}, tool="营火")
ing("smallmeat_cooked", "熟小肉", "Cooked Morsel", "肉类", "MEAT", (12.5, 0, 1), 10, 40,
    "生食", "把小肉放到营火/火堆上烤", cook={"meat": 0.5}, tags=["cooked"])
ing("smallmeat_dried", "小肉干", "Small Jerky", "肉类", "MEAT", (12.5, 10, 8), 20, 40,
    "生食", "把小肉挂到晒肉架上晾干", cook={"meat": 0.5}, tags=["cooked", "dried"])
ing("drumstick", "鸟腿", "Drumstick", "肉类", "MEAT", (12.5, -10, 0), 6, 20,
    "生食", "击杀火鸡、乌鸦等鸟类", cook={"meat": 0.5}, tool="营火")
ing("drumstick_cooked", "烤鸟腿", "Fried Drumstick", "肉类", "MEAT", (12.5, 0, 1), 10, 20,
    "生食", "把鸟腿放到营火/火堆上烤", cook={"meat": 0.5}, tags=["cooked"])
ing("froglegs", "蛙腿", "Frog Legs", "肉类", "MEAT", (12.5, -10, 0), 6, 20,
    "生食", "击杀青蛙、毒镖蛙", cook={"meat": 0.5}, tool="营火")
ing("froglegs_cooked", "熟蛙腿", "Cooked Frog Legs", "肉类", "MEAT", (12.5, 0, 1), 10, 20,
    "生食", "把蛙腿放到营火/火堆上烤", cook={"meat": 0.5}, tags=["cooked"])
ing("batwing", "蝙蝠翅膀", "Batilisk Wing", "肉类", "MEAT", (12.5, -10, 3), 6, 20,
    "生食", "击杀洞穴蝙蝠", cook={"meat": 0.5}, tool="营火")
ing("batwing_cooked", "熟蝙蝠翅膀", "Cooked Batilisk Wing", "肉类", "MEAT",
    (18.75, 0, 8), 10, 20, "生食", "把蝙蝠翅膀放到营火/火堆上烤",
    cook={"meat": 0.5}, tags=["cooked"])
ing("batnose", "蝙蝠鼻子", "Batnose", "肉类", "MEAT", (12.5, -10, 3), 6, 20,
    "生食", "击杀洞穴蝙蝠（较稀有掉落）", cook={"meat": 0.5}, tool="营火")
ing("batnose_cooked", "熟蝙蝠鼻子", "Cooked Batnose", "肉类", "MEAT",
    (18.75, 0, 8), 10, 20, "生食", "把蝙蝠鼻子放到营火/火堆上烤",
    cook={"meat": 0.5}, tags=["cooked"])
ing("plantmeat", "树叶肉", "Leafy Meat", "肉类", "MEAT", (12.5, -10, 0), 6, 20,
    "生食", "击杀草食性变异生物（如食人花/蕨类怪）后取得", cook={"meat": 1}, tool="营火")
ing("plantmeat_cooked", "熟树叶肉", "Cooked Leafy Meat", "肉类", "MEAT",
    (18.75, 0, 1), 10, 20, "生食", "把树叶肉放到营火/火堆上烤",
    cook={"meat": 1}, tags=["cooked"])
ing("trunk_summer", "象鼻", "Koalefant Trunk", "肉类", "MEAT", (37.5, 0, 30), 6, 20,
    "生食", "击杀无尾象（夏季形态）后取得", cook={"meat": 1}, tool="营火")
ing("trunk_winter", "冬象鼻", "Winter Koalefant Trunk", "肉类", "MEAT",
    (37.5, 0, 30), 6, 20, "生食", "击杀无尾象（冬季形态）后取得",
    cook={"meat": 1}, tool="营火")
ing("trunk_cooked", "烤象鼻", "Koalefant Trunk Steak", "肉类", "MEAT",
    (75, 0, 40), 15, 20, "生食", "把象鼻放到营火/火堆上烤",
    cook={"meat": 1}, tags=["cooked"])
ing("wobster_sheller_land", "龙虾", "Wobster", "鱼与海鲜", "MEAT", (12.5, 0, 1), 3, 20,
    "生食", "海钓或在礁石区捕捉", cook={"meat": 1, "fish": 1}, tool="营火",
    notes="烹饪锅里按 1 肉 + 1 鱼 计算")

# --- 鱼与海鲜 -----------------------------------------------------------
ing("fishmeat", "鱼肉", "Fish", "鱼与海鲜", "FISH", (25, 0, 8), 3, 20,
    "生食", "海钓获得的大型海鱼剖取", cook={"meat": 1, "fish": 1}, tool="营火")
ing("fishmeat_cooked", "熟鱼肉", "Cooked Fish", "鱼与海鲜", "FISH",
    (25, 0, 8), 6, 20, "生食", "把鱼肉放到营火/火堆上烤",
    cook={"meat": 1, "fish": 1}, tags=["cooked"])
ing("fishmeat_small", "小鱼肉", "Fish Morsel", "鱼与海鲜", "FISH",
    (12.5, 0, 1), 3, 40, "生食", "海钓获得的小型海鱼剖取",
    cook={"meat": 0.5, "fish": 0.5}, tool="营火")
ing("fishmeat_small_cooked", "熟小鱼肉", "Cooked Fish Morsel", "鱼与海鲜", "FISH",
    (12.5, 0, 1), 6, 40, "生食", "把小鱼肉放到营火/火堆上烤",
    cook={"meat": 0.5, "fish": 0.5}, tags=["cooked"])
ing("eel", "鳗鱼", "Eel", "鱼与海鲜", "FISH", (9.375, 0, 3), 6, 20,
    "生食", "在洞穴池塘钓鱼获得", cook={"meat": 0.5, "fish": 1}, tool="营火")
ing("eel_cooked", "熟鳗鱼", "Cooked Eel", "鱼与海鲜", "FISH", (12.5, 0, 8), 10, 20,
    "生食", "把鳗鱼放到营火/火堆上烤", cook={"meat": 0.5, "fish": 1}, tags=["cooked"])
ing("barnacle", "藤壶", "Barnacle", "鱼与海鲜", "MEAT", (12.5, -5, 0), 6, 20,
    "生食", "用铲子从藤壶礁石上采下", cook={"meat": 0.25, "fish": 0.25}, tool="营火")
ing("barnacle_cooked", "熟藤壶", "Cooked Barnacle", "鱼与海鲜", "MEAT",
    (12.5, 0, 1), 15, 20, "生食", "把藤壶放到营火/火堆上烤",
    cook={"meat": 0.25, "fish": 0.25}, tags=["cooked"])

# --- 蔬菜 ---------------------------------------------------------------
VEG_T, VEG_F = "蔬菜类", "VEGGIE"
ing("carrot", "胡萝卜", "Carrot", VEG_T, VEG_F, (12.5, 0, 1), 10, 40,
    "生食", "地上采集、兔子洞挖掘、农场种植", cook={"veggie": 1}, tool="营火")
ing("carrot_cooked", "烤胡萝卜", "Roasted Carrot", VEG_T, VEG_F, (12.5, 0, 3), 6, 40,
    "生食", "把胡萝卜放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("corn", "玉米", "Corn", VEG_T, VEG_F, (25, 0, 3), 10, 40,
    "生食", "农场种植（种子），或用玉米种子培育", cook={"veggie": 1}, tool="营火")
ing("corn_cooked", "爆米花", "Popcorn", VEG_T, VEG_F, (12.5, 0, 3), 15, 40,
    "生食", "把玉米放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("pumpkin", "南瓜", "Pumpkin", VEG_T, VEG_F, (37.5, 0, 3), 10, 20,
    "生食", "农场种植；南瓜是体积较大的作物，堆叠上限较低",
    cook={"veggie": 1}, tool="营火")
ing("pumpkin_cooked", "烤南瓜", "Hot Pumpkin", VEG_T, VEG_F, (37.5, 0, 8), 6, 20,
    "生食", "把南瓜放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("eggplant", "茄子", "Eggplant", VEG_T, VEG_F, (25, 0, 8), 10, 20,
    "生食", "农场种植", cook={"veggie": 1}, tool="营火")
ing("eggplant_cooked", "烤茄子", "Braised Eggplant", VEG_T, VEG_F, (25, 0, 20), 6, 20,
    "生食", "把茄子放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("potato", "土豆", "Potato", VEG_T, VEG_F, (12.5, -5, -3), 10, 40,
    "生食", "农场种植", cook={"veggie": 1}, tool="营火")
ing("potato_cooked", "烤土豆", "Roasted Potato", VEG_T, VEG_F, (25, 0, 20), 6, 40,
    "生食", "把土豆放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"],
    notes="沃尔夫冈最喜欢的食物")
ing("tomato", "番茄", "Toma Root", VEG_T, VEG_F, (12.5, 0, 3), 6, 40,
    "生食", "农场种植", cook={"veggie": 1}, tool="营火")
ing("tomato_cooked", "烤番茄", "Roast Toma Root", VEG_T, VEG_F, (12.5, 0, 20), 10, 40,
    "生食", "把番茄放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("asparagus", "芦笋", "Asparagus", VEG_T, VEG_F, (12.5, 0, 3), 6, 40,
    "生食", "农场种植", cook={"veggie": 1}, tool="营火")
ing("asparagus_cooked", "熟芦笋", "Cooked Asparagus", VEG_T, VEG_F, (25, 0, 3), 3, 40,
    "生食", "把芦笋放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("onion", "洋葱", "Onion", VEG_T, VEG_F, (9.375, -10, 0), 15, 40,
    "生食", "农场种植", cook={"veggie": 1}, tool="营火")
ing("onion_cooked", "烤洋葱", "Roast Onion", VEG_T, VEG_F, (9.375, -5, 1), 10, 40,
    "生食", "把洋葱放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("garlic", "大蒜", "Garlic", VEG_T, VEG_F, (9.375, -10, 0), 15, 40,
    "生食", "农场种植", cook={"veggie": 1}, tool="营火")
ing("garlic_cooked", "烤大蒜", "Roast Garlic", VEG_T, VEG_F, (9.375, -5, 1), 10, 40,
    "生食", "把大蒜放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("pepper", "辣椒", "Pepper", VEG_T, VEG_F, (9.375, -15, -20), 15, 40,
    "生食", "农场种植", cook={"veggie": 1}, tool="营火",
    notes="生吃生命 -20，非常不建议直接食用")
ing("pepper_cooked", "烤辣椒", "Roasted Pepper", VEG_T, VEG_F, (9.375, -10, -3), 15, 40,
    "生食", "把辣椒放到营火/火堆上烤", cook={"veggie": 1}, tags=["cooked"])
ing("cactus_meat", "仙人掌肉", "Cactus Flesh", VEG_T, VEG_F, (12.5, -5, -3), 10, 40,
    "生食", "沙漠中采集仙人掌", cook={"veggie": 1}, tool="营火")
ing("cactus_meat_cooked", "烤仙人掌肉", "Cooked Cactus Flesh", VEG_T, VEG_F,
    (12.5, 15, 1), 10, 40, "生食", "把仙人掌肉放到营火/火堆上烤",
    cook={"veggie": 1}, tags=["cooked"])
ing("cactus_flower", "仙人掌花", "Cactus Flower", VEG_T, VEG_F, (12.5, 5, 8), 10, 40,
    "生食", "仙人掌开花时采集", cook={"veggie": 0.5})
ing("kelp", "海带叶", "Kelp Frond", VEG_T, VEG_F, (9.375, -10, -1), 10, 40,
    "生食", "在近岸海带丛采集", cook={"veggie": 0.5}, tool="营火")
ing("kelp_cooked", "熟海带叶", "Cooked Kelp Frond", VEG_T, VEG_F, (9.375, -5, 0), 10, 40,
    "生食", "把海带叶放到营火/火堆上烤", cook={"veggie": 0.5}, tags=["cooked"])
ing("kelp_dried", "干海带叶", "Dried Kelp Frond", VEG_T, VEG_F, (9.375, 10, 1), 20, 40,
    "生食", "把海带叶挂到晒肉架上晾干", cook={"veggie": 0.5}, tags=["cooked", "dried"])
ing("lichen", "地衣", "Lichen", VEG_T, VEG_F, (12.5, -5, 3), 2, 40,
    "生食", "洞穴中采集地衣", cook={"veggie": 1})
ing("mandrake", "曼德拉草", "Mandrake", VEG_T, VEG_F, (75, 0, 60), None, 20,
    "生食", "在草地/森林中采集（稀有）", cook={"veggie": 1, "magic": 1},
    effects=["食用后强制入睡（白天/黄昏搬运时会跳起来尖叫）"],
    tags=["sleep", "magic"])
ing("mandrake_cooked", "烤曼德拉草", "Cooked Mandrake", VEG_T, VEG_F, (150, 0, 100), None, 20,
    "生食", "把曼德拉草放到营火/火堆上烤", cook={"veggie": 1, "magic": 1},
    effects=["食用后强制入睡"], tags=["sleep", "magic", "cooked"])

# --- 菌类 ---------------------------------------------------------------
FUN_T = "菌类"
ing("red_cap", "红蘑菇", "Red Cap", FUN_T, "VEGGIE", (12.5, 0, -20), 10, 40,
    "生食", "森林与洞穴中采集", cook={"veggie": 0.5}, tool="营火")
ing("red_cap_cooked", "烤红蘑菇", "Cooked Red Cap", FUN_T, "VEGGIE", (0, -10, 1), 10, 40,
    "生食", "把红蘑菇放到营火/火堆上烤", cook={"veggie": 0.5}, tags=["cooked"])
ing("green_cap", "绿蘑菇", "Green Cap", FUN_T, "VEGGIE", (12.5, -50, 0), 10, 40,
    "生食", "森林与洞穴中采集", cook={"veggie": 0.5}, tool="营火",
    notes="生吃理智 -50，是危险的生食材")
ing("green_cap_cooked", "烤绿蘑菇", "Cooked Green Cap", FUN_T, "VEGGIE",
    (0, 15, -1), 10, 40, "生食", "把绿蘑菇放到营火/火堆上烤",
    cook={"veggie": 0.5}, tags=["cooked"])
ing("blue_cap", "蓝蘑菇", "Blue Cap", FUN_T, "VEGGIE", (12.5, -15, 20), 10, 40,
    "生食", "森林与洞穴中采集", cook={"veggie": 0.5}, tool="营火")
ing("blue_cap_cooked", "烤蓝蘑菇", "Cooked Blue Cap", FUN_T, "VEGGIE", (0, 10, -3), 10, 40,
    "生食", "把蓝蘑菇放到营火/火堆上烤", cook={"veggie": 0.5}, tags=["cooked"])
ing("moon_cap", "月亮蘑菇", "Moon Shroom", FUN_T, "VEGGIE", (12.5, -10, 0), 10, 40,
    "生食", "月岛上采集月亮蘑菇", cook={"veggie": 0.5}, tool="营火",
    effects=["生吃会进入困倦状态"], tags=["sleep"], src="wiki+est")
ing("moon_cap_cooked", "烤月亮蘑菇", "Cooked Moon Shroom", FUN_T, "VEGGIE",
    (12.5, 0, 0), 10, 40, "生食", "把月亮蘑菇放到营火/火堆上烤",
    cook={"veggie": 0.5}, tags=["cooked"], src="wiki+est")

# --- 水果 ---------------------------------------------------------------
FRU_T, FRU_F = "水果类", "FRUIT"
ing("berries", "浆果", "Berries", FRU_T, FRU_F, (9.375, 0, 0), 6, 40,
    "生食", "采集浆果丛（可反复再生）", cook={"fruit": 0.5}, tool="营火")
ing("berries_cooked", "烤浆果", "Roasted Berries", FRU_T, FRU_F, (12.5, 0, 1), 3, 40,
    "生食", "把浆果放到营火/火堆上烤", cook={"fruit": 0.5}, tags=["cooked"])
ing("berries_juicy", "多汁浆果", "Juicy Berries", FRU_T, FRU_F, (12.5, 0, 1), 2, 40,
    "生食", "采集嫁接过的多汁浆果丛", cook={"fruit": 0.5}, tool="营火")
ing("berries_juicy_cooked", "烤多汁浆果", "Roasted Juicy Berries", FRU_T, FRU_F,
    (18.75, 0, 3), 1, 40, "生食", "把多汁浆果放到营火/火堆上烤",
    cook={"fruit": 0.5}, tags=["cooked"])
ing("cave_banana", "洞穴香蕉", "Cave Banana", FRU_T, FRU_F, (12.5, 0, 1), 10, 40,
    "生食", "洞穴内香蕉树上采摘", cook={"fruit": 1}, tool="营火")
ing("cave_banana_cooked", "烤洞穴香蕉", "Cooked Cave Banana", FRU_T, FRU_F,
    (12.5, 0, 3), 6, 40, "生食", "把洞穴香蕉放到营火/火堆上烤",
    cook={"fruit": 1}, tags=["cooked"], notes="沃姆伍德最喜欢的食物")
ing("dragonfruit", "火龙果", "Dragon Fruit", FRU_T, FRU_F, (9.375, 0, 3), 6, 40,
    "生食", "农场种植（稀有种子）", cook={"fruit": 1}, tool="营火")
ing("dragonfruit_cooked", "烤火龙果", "Prepared Dragon Fruit", FRU_T, FRU_F,
    (12.5, 0, 20), 3, 40, "生食", "把火龙果放到营火/火堆上烤",
    cook={"fruit": 1}, tags=["cooked"])
ing("durian", "榴莲", "Durian", FRU_T, FRU_F, (25, -5, -3), 10, 20,
    "生食", "农场种植（稀有种子）", cook={"fruit": 1, "monster": 1}, tool="营火",
    notes="同时算水果与怪物食物；沃特最喜欢的食物")
ing("durian_cooked", "烤榴莲", "Extra Smelly Durian", FRU_T, FRU_F, (25, -5, 0), 6, 20,
    "生食", "把榴莲放到营火/火堆上烤", cook={"fruit": 1, "monster": 1}, tags=["cooked"])
ing("fig", "无花果", "Fig", FRU_T, FRU_F, (12.5, 0, 0), 6, 40,
    "生食", "月岛/洞穴的无花果树采摘", cook={"fruit": 0.5}, tool="营火")
ing("fig_cooked", "烤无花果", "Cooked Fig", FRU_T, FRU_F, (18.75, 0, 1), 3, 40,
    "生食", "把无花果放到营火/火堆上烤", cook={"fruit": 0.5}, tags=["cooked"])
ing("pomegranate", "石榴", "Pomegranate", FRU_T, FRU_F, (9.375, 0, 3), 6, 40,
    "生食", "农场种植（稀有种子）", cook={"fruit": 1}, tool="营火",
    notes="沃拓克斯最喜欢的食物")
ing("pomegranate_cooked", "切开的石榴", "Sliced Pomegranate", FRU_T, FRU_F,
    (12.5, 0, 20), 3, 40, "生食", "把石榴放到营火/火堆上烤",
    cook={"fruit": 1}, tags=["cooked"])
ing("watermelon", "西瓜", "Watermelon", FRU_T, FRU_F, (12.5, 5, 3), 6, 20,
    "生食", "农场种植", cook={"fruit": 1}, tool="营火",
    effects=["食用后体温 -40，持续 5 秒"], tags=["cold"])
ing("watermelon_cooked", "烤西瓜", "Grilled Watermelon", FRU_T, FRU_F,
    (12.5, 7.5, 1), 3, 20, "生食", "把西瓜放到营火/火堆上烤",
    cook={"fruit": 1}, tags=["cooked"])
ing("wormlight", "荧光浆果", "Glow Berry", FRU_T, FRU_F, (25, -10, 10), 10, 40,
    "生食", "洞穴深处或在月岛洞穴中采集", cook={"fruit": 1}, tool="营火",
    effects=["食用后身体发光 90 秒"], tags=["light"])
ing("wormlight_lesser", "小型荧光浆果", "Lesser Glow Berry", FRU_T, FRU_F,
    (12.5, -5, 3), 10, 40, "生食", "由荧光浆果劣化获得", cook={"fruit": 0.5},
    effects=["食用后身体发光（时间较短）"], tags=["light"], src="wiki+est")

# --- 蛋 / 乳 / 甜 / 脂 ---------------------------------------------------
ing("egg", "蛋", "Egg", "蛋类", "EGG", (9.375, 0, 0), 10, 40,
    "生食", "把肉喂给鸟笼中的鸟（可无限获取）；或采集鸟窝", cook={"egg": 1}, tool="营火")
ing("egg_cooked", "熟蛋", "Cooked Egg", "蛋类", "EGG", (12.5, 0, 0), 6, 40,
    "生食", "把蛋放到营火/火堆上烤", cook={"egg": 1}, tags=["cooked"])
ing("tallbirdegg", "高鸟蛋", "Tallbird Egg", "蛋类", "EGG", (25, 0, 3), None, 20,
    "生食", "偷取高鸟巢中的蛋（会被高鸟追赶）", cook={"egg": 4}, tool="营火")
ing("tallbirdegg_cooked", "煎高鸟蛋", "Fried Tallbird Egg", "蛋类", "EGG",
    (37.5, 0, 0), 6, 20, "生食", "把高鸟蛋放到营火/火堆上烤",
    cook={"egg": 4}, tags=["cooked"])
ing("honey", "蜂蜜", "Honey", "甜味剂", "SWEETENER", (9.375, 0, 3), 40, 40,
    "生食", "采集蜂巢/养蜂箱", cook={"sweetener": 1})
ing("honeycomb", "蜂巢", "Honeycomb", "甜味剂", "SWEETENER", (0, 0, 0), None, 40,
    "不可食用", "破坏蜂巢后取得，主要用于建造养蜂箱", cook={"sweetener": 1})
ing("royal_jelly", "蜂王浆", "Royal Jelly", "甜味剂", "SWEETENER", (9.375, 0, 3), 40, 40,
    "生食", "击杀蜂后获得", cook={"sweetener": 3}, src="wiki+est",
    notes="食物值等效 3 份甜味剂，是彩虹糖豆的唯一材料")
ing("butter", "黄油", "Butter", "脂肪", "FAT", (25, 0, 40), 40, 20,
    "生食", "击杀蝴蝶时有小概率掉落（也可由格罗姆黏液兑换）",
    cook={"fat": 1, "dairy": 1}, notes="同时算脂肪与乳制品")
ing("goatmilk", "电羊奶", "Electric Milk", "乳制品", "DAIRY", (12.5, 5, 3), 6, 40,
    "生食", "给闪电山羊挤奶（需要山羊被闪电击中后）", cook={"dairy": 1})
ing("ice", "冰", "Ice", "其他", "GENERIC", (2.3, 0, 0.5), 3, 40,
    "生食", "冬季/冰洞中采集；靠近火源会迅速融化", cook={"frozen": 1},
    effects=["食用后体温 -40，持续 7.5 秒"], tags=["cold", "frozen"])

# --- 装饰 / 魔法 / 不可食用 ---------------------------------------------
ing("butterflywings", "蝴蝶翅膀", "Butterfly Wings", "装饰", "DECORATION",
    (9.375, 0, 8), 6, 40, "生食", "捕捉蝴蝶后取得", cook={"decoration": 2},
    notes="烹饪锅里算 2 份「装饰」，是黄油松饼的关键材料")
ing("moonbutterflywings", "月蛾翅膀", "Moon Moth Wings", "装饰", "DECORATION",
    (9.375, 0, 8), 6, 40, "生食", "月岛上捕捉月蛾后取得", cook={"decoration": 2},
    src="wiki+est")
ing("forgetmelots", "勿忘我", "Forget-Me-Lots", "装饰", "DECORATION", (0, 0, 0), None, 40,
    "不可食用", "在基地种植的花圃中采集（也可作为餐点装饰）", cook={"decoration": 1})
ing("refined_dust", "收集的尘埃", "Collected Dust", "装饰", "DECORATION", (0, 0, 0), None, 40,
    "不可食用", "击杀尘蛾/清理灰尘堆后获得", cook={"decoration": 2},
    notes="烹饪产物为「琥珀蜜」")
ing("twigs", "树枝", "Twigs", "其他", "INEDIBLE", (0, 0, 0), None, 40,
    "不可食用", "采集树苗丛；也可由浣熊/挖掘取得", cook={"inedible": 1},
    notes="不能直接吃，但可放进烹饪锅当「不可食用」填充物")
ing("nightmarefuel", "梦魇燃料", "Nightmare Fuel", "魔法", "MAGIC", (0, 0, 0), None, 40,
    "不可食用", "击杀影怪/在梦魇裂隙处采集", cook={"inedible": 1, "magic": 1})
ing("boneshard", "骨头碎片", "Bone Shards", "其他", "INEDIBLE", (0, 0, 0), None, 40,
    "不可食用", "用锤子敲碎骨头堆/骸骨", cook={"inedible": 1})
ing("lightninggoathorn", "闪电羊角", "Volt Goat Horn", "魔法", "INEDIBLE", (0, 0, 0), None, 20,
    "不可食用", "击杀闪电山羊后掉落", cook={"inedible": 1},
    notes="烹饪锅里算 1 份不可食用，是电羊羊羹的关键材料")
ing("seeds", "种子", "Seeds", "其他", "SEED", (4.6875, 0, 0), 40, 40,
    "生食", "喂鸟/采集野草/破坏鸟窝", cook={}, notes="种子不参与烹饪锅配方数值")
ing("acorn", "桦栗果", "Birchnut", "其他", "SEED", (0, 0, 0), None, 40,
    "不可食用", "砍伐桦栗树后掉落", cook={"seed": 1})
ing("acorn_cooked", "烤桦栗果", "Roasted Birchnut", "其他", "SEED", (9.375, 0, 1), 6, 40,
    "生食", "把桦栗果放到营火/火堆上烤", cook={"seed": 1}, tags=["cooked"])
ing("mole", "鼹鼠", "Moleworm", "肉类", "MEAT", (12.5, 0, 0), None, 20,
    "生食", "用锤子敲击鼹鼠丘捕获", cook={"meat": 0.5}, src="wiki+est",
    notes="原为小动物，烹饪锅按 0.5 肉计算")
ing("rock_avocado_fruit_ripe", "熟石果", "Ripe Stone Fruit", "蔬菜类", "VEGGIE",
    (12.5, 0, 1), 6, 20, "生食", "把石果放到普通火堆上烤熟", cook={"veggie": 1},
    src="wiki+est")
ing("glowberry_dried", "干荧光浆果", "Dried Glow Berry", "水果类", "FRUIT",
    (12.5, -5, 3), 20, 40, "生食", "把荧光浆果挂到晒肉架上晾干", cook={"fruit": 0.5},
    src="wiki+est", tags=["cooked", "dried"])


# ---------------------------------------------------------------------------
# 烹饪锅料理
# ---------------------------------------------------------------------------

DISHES: list[dict] = []


def dish(
    id,
    zh,
    en,
    foodtype,
    stats,
    perish,
    cook_time,
    priority,
    test,
    *,
    secondary=None,
    temp=None,
    temp_dur=0,
    effects=None,
    tags=None,
    hint="",
    station="crockpot",
    src="scripts",
    notes="",
):
    DISHES.append(
        {
            "id": id,
            "name_zh": zh,
            "name_en": en,
            "kind": "dish",
            "food_type": foodtype,
            "food_type_zh": FOODTYPE_ZH.get(foodtype, foodtype),
            "secondary_food_type": secondary,
            "cook_values": {},
            "stats": {"hunger": stats[0], "sanity": stats[1], "health": stats[2]},
            "perish_days": perish,
            "stack_limit": 40,
            "edible_type": "料理",
            "cook_tool": "烹饪锅" if station == "crockpot" else "便携烹饪锅",
            "cook_station": station,
            "cook_time_seconds": cook_time,
            "priority": priority,
            "test": test,
            "temperature": temp,
            "temperature_duration": temp_dur,
            "special_effects": effects or [],
            "extra_tags": tags or [],
            "favorite_of": [],
            "recipe_hint": hint,
            "data_source": src,
            "notes": notes,
        }
    )


# --- 常规烹饪锅料理 ------------------------------------------------------
dish("butterflymuffin", "黄油松饼", "Butter Muffin", "VEGGIE", (37.5, 5, 20), 15, 40, 1,
     "(names.butterflywings or names.moonbutterflywings) and not tags.meat and tags.veggie and tags.veggie >= 0.5",
     hint="蝴蝶翅膀/月蛾翅膀 ×1 + 蔬菜 ≥0.5，且不含肉")
dish("frogglebunwich", "蛙腿三明治", "Froggle Bunwich", "MEAT", (37.5, 5, 20), 15, 40, 1,
     "(names.froglegs or names.froglegs_cooked) and tags.veggie and tags.veggie >= 0.5",
     hint="蛙腿 ×1 + 蔬菜 ≥0.5")
dish("taffy", "太妃糖", "Taffy", "GOODIES", (25, 15, -3), 15, 40, 10,
     "tags.sweetener and tags.sweetener >= 3 and not tags.meat",
     hint="甜味剂 ≥3，且不含肉")
dish("pumpkincookie", "南瓜饼干", "Pumpkin Cookie", "VEGGIE", (37.5, 15, 0), 10, 40, 10,
     "(names.pumpkin or names.pumpkin_cooked) and tags.sweetener and tags.sweetener >= 2",
     hint="南瓜 ×1 + 甜味剂 ≥2")
dish("stuffedeggplant", "填馅茄子", "Stuffed Eggplant", "VEGGIE", (37.5, 5, 3), 15, 40, 1,
     "(names.eggplant or names.eggplant_cooked) and tags.veggie and tags.veggie > 1",
     hint="茄子 ×1 + 蔬菜 >1", temp="hot", temp_dur=5)
dish("fishsticks", "炸鱼条", "Fishsticks", "MEAT", (37.5, 5, 40), 10, 40, 10,
     "tags.fish and names.twigs and (tags.inedible and tags.inedible <= 1)",
     hint="鱼 ≥1 + 树枝 ×1（其余填充物不可超过 1 份不可食用）")
dish("honeynuggets", "蜂蜜块", "Honey Nuggets", "MEAT", (37.5, 5, 20), 15, 40, 2,
     "names.honey and tags.meat and tags.meat <= 1.5 and not tags.inedible",
     hint="蜂蜜 ×1 + 肉 ≤1.5，且不含不可食用")
dish("honeyham", "蜂蜜火腿", "Honey Ham", "MEAT", (75, 5, 30), 15, 40, 2,
     "names.honey and tags.meat and tags.meat > 1.5 and not tags.inedible",
     hint="蜂蜜 ×1 + 肉 >1.5，且不含不可食用", temp="hot", temp_dur=10)
dish("dragonpie", "火龙果派", "Dragonpie", "VEGGIE", (75, 5, 40), 15, 40, 1,
     "(names.dragonfruit or names.dragonfruit_cooked) and not tags.meat",
     hint="火龙果 ×1，且不含肉", temp="hot", temp_dur=10)
dish("kabobs", "烤肉串", "Kabobs", "MEAT", (37.5, 5, 3), 15, 40, 5,
     "tags.meat and names.twigs and (not tags.monster or tags.monster <= 1) and (tags.inedible and tags.inedible <= 1)",
     hint="肉 ≥0.5 + 树枝 ×1；怪物肉 ≤1", temp="hot", temp_dur=15)
dish("mandrakesoup", "曼德拉草汤", "Mandrake Soup", "VEGGIE", (150, 5, 100), 6, 60, 10,
     "names.mandrake", hint="曼德拉草 ×1", effects=["食用后强制入睡（可用作救命手段）"],
     tags=["sleep"])
dish("baconeggs", "培根煎蛋", "Bacon and Eggs", "MEAT", (75, 5, 20), 20, 40, 10,
     "tags.egg and tags.egg > 1 and tags.meat and tags.meat > 1 and not tags.veggie",
     hint="蛋 >1 + 肉 >1，且不含蔬菜")
dish("meatballs", "肉丸", "Meatballs", "MEAT", (62.5, 5, 3), 10, 15, -1,
     "tags.meat and not tags.inedible", hint="任意肉 ≥0.5，且不含不可食用")
dish("bonestew", "肉汤", "Meaty Stew", "MEAT", (150, 5, 12), 10, 15, 0,
     "tags.meat and tags.meat >= 3 and not tags.inedible",
     hint="肉 ≥3，且不含不可食用；饱食度最高的常规料理之一")
dish("perogies", "波兰饺子", "Pierogi", "MEAT", (37.5, 5, 40), 20, 20, 5,
     "tags.egg and tags.meat and tags.veggie and tags.veggie >= 0.5 and not tags.inedible",
     hint="蛋 ≥1 + 肉 ≥0.5 + 蔬菜 ≥0.5，且不含不可食用")
dish("turkeydinner", "火鸡大餐", "Turkey Dinner", "MEAT", (75, 5, 20), 6, 60, 10,
     "names.drumstick and names.drumstick > 1 and tags.meat and tags.meat > 1 and ((tags.veggie and tags.veggie >= 0.5) or tags.fruit)",
     hint="鸟腿 ×2 + 肉 >1 + 蔬菜 ≥0.5 或水果 ≥0.5", temp="hot", temp_dur=10)
dish("ratatouille", "蔬菜杂烩", "Ratatouille", "VEGGIE", (25, 5, 3), 15, 20, 0,
     "not tags.meat and tags.veggie and tags.veggie >= 0.5 and not tags.inedible",
     hint="蔬菜 ≥0.5，且不含肉与不可食用")
dish("jammypreserves", "果酱", "Fist Full of Jam", "VEGGIE", (37.5, 5, 3), 15, 10, 0,
     "tags.fruit and not tags.meat and not tags.veggie and not tags.inedible",
     hint="水果 ≥0.5，且不含肉、蔬菜、不可食用")
dish("fruitmedley", "水果拼盘", "Fruit Medley", "VEGGIE", (25, 5, 20), 6, 10, 0,
     "tags.fruit and tags.fruit >= 3 and not tags.meat and not tags.veggie",
     hint="水果 ≥3，且不含肉与蔬菜", temp="cold", temp_dur=5)
dish("fishtacos", "鱼肉塔可", "Fish Tacos", "MEAT", (37.5, 5, 20), 6, 10, 10,
     "tags.fish and (names.corn or names.corn_cooked or names.oceanfish_small_5_inv or names.oceanfish_medium_5_inv)",
     hint="鱼 ≥0.5 + 玉米 ×1（爆米花也可）")
dish("waffles", "华夫饼", "Waffles", "VEGGIE", (37.5, 5, 60), 6, 10, 10,
     "names.butter and (names.berries or names.berries_cooked or names.berries_juicy or names.berries_juicy_cooked) and tags.egg",
     hint="黄油 ×1 + 浆果 ×1 + 蛋 ≥1")
dish("monsterlasagna", "怪物千层面", "Monster Lasagna", "MEAT", (37.5, -20, -20), 6, 10, 10,
     "tags.monster and tags.monster >= 2 and not tags.inedible",
     secondary="MONSTER", hint="怪物食物 ≥2，且不含不可食用",
     effects=["食用后理智与生命大幅下降"], tags=["monster"])
dish("powcake", "粉蛋糕", "Powdercake", "VEGGIE", (0, 0, -3), None, 10, 10,
     "names.twigs and names.honey and (names.corn or names.corn_cooked or names.oceanfish_small_5_inv or names.oceanfish_medium_5_inv)",
     hint="树枝 ×1 + 蜂蜜 ×1 + 玉米 ×1",
     effects=["保质期极长（约 18750 天），是常用「永久」食物储备"], tags=["long_shelf"])
dish("unagi", "鳗鱼饭", "Unagi", "MEAT", (37.5, 5, 20), 10, 10, 20,
     "(names.cutlichen or names.kelp or names.kelp_cooked or names.kelp_dried) and (names.eel or names.eel_cooked or names.pondeel)",
     hint="地衣/海带叶 ×1 + 鳗鱼 ×1")
dish("wetgoop", "湿哒哒的糊糊", "Wet Goop", "GENERIC", (0, 0, 0), 6, 5, -10,
     "true", hint="任何组合的兜底产物（优先级最低）",
     effects=["没有任何增益，纯粹浪费食材"])
dish("flowersalad", "花朵沙拉", "Flower Salad", "VEGGIE", (12.5, 5, 40), 6, 10, 10,
     "names.cactus_flower and tags.veggie and tags.veggie >= 2 and not tags.meat and not tags.inedible and not tags.egg and not tags.sweetener and not tags.fruit",
     hint="仙人掌花 ×1 + 蔬菜 ≥2，且不含肉/蛋/甜味剂/水果/不可食用")
dish("icecream", "冰淇淋", "Ice Cream", "GOODIES", (25, 50, 0), 3, 10, 10,
     "tags.frozen and tags.dairy and tags.sweetener and not tags.meat and not tags.veggie and not tags.inedible and not tags.egg",
     hint="冰 ×1 + 乳制品 ≥1 + 甜味剂 ≥1，且不含肉/蔬菜/蛋/不可食用",
     temp="cold", temp_dur=15, notes="韦伯最喜欢的食物")
dish("watermelonicle", "西瓜冰棒", "Melonsicle", "VEGGIE", (12.5, 20, 3), 3, 10, 10,
     "names.watermelon and tags.frozen and names.twigs and not tags.meat and not tags.veggie and not tags.egg",
     hint="西瓜 ×1 + 冰 ×1 + 树枝 ×1，且不含肉/蔬菜/蛋",
     temp="cold", temp_dur=10)
dish("trailmix", "综合坚果", "Trail Mix", "VEGGIE", (12.5, 5, 30), 15, 10, 10,
     "(names.acorn or names.acorn_cooked) and tags.seed and tags.seed >= 1 and (names.berries or names.berries_cooked or names.berries_juicy or names.berries_juicy_cooked) and tags.fruit and tags.fruit >= 1 and not tags.meat and not tags.veggie and not tags.egg and not tags.dairy",
     hint="桦栗果 ×1 + 浆果 ×1 + 水果 ≥1，且不含肉/蔬菜/蛋/乳制品")
dish("hotchili", "辣椒炖肉", "Spicy Chili", "MEAT", (37.5, 0, 20), 10, 10, 10,
     "tags.meat and tags.veggie and tags.meat >= 1.5 and tags.veggie >= 1.5",
     hint="肉 ≥1.5 + 蔬菜 ≥1.5", temp="hot", temp_dur=15,
     notes="薇洛最喜欢的食物")
dish("guacamole", "鳄梨酱", "Guacamole", "MEAT", (37.5, 0, 20), 10, 10, 10,
     "names.mole and (names.rock_avocado_fruit_ripe or names.cactus_meat) and not tags.fruit",
     hint="鼹鼠 ×1 + 熟石果/仙人掌肉 ×1，且不含水果")
dish("jellybean", "彩虹糖豆", "Jellybeans", "GOODIES", (0, 5, 2), None, 50, 12,
     "names.royal_jelly and not tags.inedible and not tags.monster",
     hint="蜂王浆 ×1（蜂后掉落），且不含不可食用与怪物食物",
     effects=["食用后获得持续生命回复（共约 120 点生命，持续 2 分钟）"], tags=["health_regen"],
     notes="典型「持续回血」类食物，与高生命值料理可以互为替代")
dish("potatotornado", "香脆土豆旋风", "Fancy Spiralled Tubers", "VEGGIE", (37.5, 15, 3), 10, 15, 10,
     "(names.potato or names.potato_cooked) and names.twigs and (not tags.monster or tags.monster <= 1) and not tags.meat and (tags.inedible and tags.inedible <= 2)",
     hint="土豆 ×1 + 树枝 ×1，不含肉，怪物食物 ≤1，不可食用 ≤2")
dish("mashedpotatoes", "奶油土豆泥", "Creamy Potato Purée", "VEGGIE", (37.5, 33, 20), 15, 20, 20,
     "((names.potato and names.potato > 1) or (names.potato_cooked and names.potato_cooked > 1) or (names.potato and names.potato_cooked)) and (names.garlic or names.garlic_cooked) and not tags.meat and not tags.inedible",
     hint="土豆 ×2 + 大蒜 ×1，且不含肉与不可食用")
dish("asparagussoup", "芦笋汤", "Asparagus Soup", "VEGGIE", (18.75, 5, 20), 15, 10, 10,
     "(names.asparagus or names.asparagus_cooked) and tags.veggie and tags.veggie > 2 and not tags.meat and not tags.inedible",
     hint="芦笋 ×1 + 蔬菜 >2，且不含肉与不可食用")
dish("vegstinger", "蔬菜鸡尾酒", "Vegetable Stinger", "VEGGIE", (25, 33, 3), 15, 10, 15,
     "(names.asparagus or names.asparagus_cooked or names.tomato or names.tomato_cooked) and tags.veggie and tags.veggie > 2 and tags.frozen and not tags.meat and not tags.inedible and not tags.egg",
     hint="芦笋/番茄 ×1 + 蔬菜 >2 + 冰 ×1，且不含肉/蛋/不可食用",
     notes="薇诺娜最喜欢的食物")
dish("bananapop", "香蕉冰棒", "Banana Pop", "VEGGIE", (12.5, 33, 20), 3, 10, 20,
     "(names.cave_banana or names.cave_banana_cooked) and tags.frozen and names.twigs and not tags.meat and not tags.fish",
     hint="洞穴香蕉 ×1 + 冰 ×1 + 树枝 ×1，且不含肉与鱼",
     temp="cold", temp_dur=10, notes="温蒂最喜欢的食物")
dish("frozenbananadaiquiri", "冰冻香蕉代基里", "Frozen Banana Daiquiri", "GOODIES",
     (18.75, 15, 30), 15, 20, 2,
     "(names.cave_banana or names.cave_banana_cooked) and (tags.frozen and tags.frozen >= 1) and not tags.meat and not tags.fish",
     hint="洞穴香蕉 ×1 + 冰 ≥1，且不含肉与鱼", temp="cold", temp_dur=15)
dish("bananajuice", "香蕉奶昔", "Banana Shake", "VEGGIE", (25, 33, 8), 15, 10, 1,
     "((names.cave_banana or 0) + (names.cave_banana_cooked or 0) >= 2) and not tags.meat and not tags.fish and not tags.monster",
     hint="洞穴香蕉 ×2，且不含肉/鱼/怪物食物")
dish("ceviche", "酸橘汁腌鱼", "Ceviche", "MEAT", (25, 5, 20), 10, 10, 20,
     "tags.fish and tags.fish >= 2 and tags.frozen and not tags.inedible and not tags.egg",
     hint="鱼 ≥2 + 冰 ×1，且不含蛋与不可食用", temp="cold", temp_dur=10)
dish("salsa", "萨尔萨酱", "Salsa Fresca", "VEGGIE", (25, 33, 3), 15, 10, 20,
     "(names.tomato or names.tomato_cooked) and (names.onion or names.onion_cooked) and not tags.meat and not tags.inedible and not tags.egg",
     hint="番茄 ×1 + 洋葱 ×1，且不含肉/蛋/不可食用")
dish("pepperpopper", "填馅辣椒", "Stuffed Pepper Poppers", "MEAT", (25, -5, 30), 15, 40, 20,
     "(names.pepper or names.pepper_cooked) and tags.meat and tags.meat <= 1.5 and not tags.inedible",
     hint="辣椒 ×1 + 肉 ≤1.5，且不含不可食用", temp="hot", temp_dur=15)
dish("californiaroll", "加州卷", "California Roll", "MEAT", (37.5, 10, 20), 10, 10, 20,
     "((names.kelp or 0) + (names.kelp_cooked or 0) + (names.kelp_dried or 0)) == 2 and (tags.fish and tags.fish >= 1)",
     hint="海带叶 ×2 + 鱼 ≥1")
dish("seafoodgumbo", "海鲜浓汤", "Seafood Gumbo", "MEAT", (37.5, 20, 40), 10, 20, 10,
     "tags.fish and tags.fish > 2", hint="鱼 >2")
dish("surfnturf", "海陆大餐", "Surf 'n' Turf", "MEAT", (37.5, 33, 60), 10, 20, 30,
     "tags.meat and tags.meat >= 2.5 and tags.fish and tags.fish >= 1.5 and not tags.frozen",
     hint="肉 ≥2.5 + 鱼 ≥1.5，且不含冰",
     notes="薇克巴顿最喜欢的食物")
dish("lobsterbisque", "龙虾浓汤", "Wobster Bisque", "MEAT", (25, 10, 60), 10, 10, 30,
     "names.wobster_sheller_land and tags.frozen", hint="龙虾 ×1 + 冰 ×1")
dish("lobsterdinner", "龙虾正餐", "Lobster Dinner", "MEAT", (37.5, 50, 60), 15, 20, 25,
     "names.wobster_sheller_land and names.butter and (tags.meat and tags.meat >= 1.0) and (tags.fish and tags.fish >= 1.0) and not tags.frozen",
     hint="龙虾 ×1 + 黄油 ×1，且不含冰",
     notes="麦斯威尔最喜欢的食物")
dish("barnaclepita", "藤壶皮塔饼", "Barnacle Pita", "MEAT", (37.5, 5, 20), 15, 40, 25,
     "(names.barnacle or names.barnacle_cooked) and tags.veggie and tags.veggie >= 0.5",
     hint="藤壶 ×1 + 蔬菜 ≥0.5")
dish("barnaclesushi", "藤壶寿司", "Barnacle Nigiri", "MEAT", (37.5, 15, 40), 10, 10, 30,
     "(names.barnacle or names.barnacle_cooked) and (names.kelp or names.kelp_cooked) and tags.egg and tags.egg >= 1",
     hint="藤壶 ×1 + 海带叶 ×1 + 蛋 ≥1")
dish("barnaclinguine", "藤壶意面", "Barnacle Linguine", "MEAT", (75, 20, 30), 6, 40, 30,
     "((names.barnacle or 0) + (names.barnacle_cooked or 0) >= 2 ) and tags.veggie and tags.veggie >= 2",
     hint="藤壶 ×2 + 蔬菜 ≥2")
dish("barnaclestuffedfishhead", "填馅鱼头", "Stuffed Fish Heads", "MEAT", (75, 0, 20), 3, 40, 26,
     "(names.barnacle or names.barnacle_cooked) and tags.fish and tags.fish >= 1.25",
     hint="藤壶 ×1 + 鱼 ≥1.25")
dish("leafloaf", "树叶肉饼", "Leafy Meatloaf", "MEAT", (37.5, 5, 8), 20, 40, 25,
     "((names.plantmeat or 0) + (names.plantmeat_cooked or 0) >= 2 )",
     hint="树叶肉 ×2")
dish("leafymeatburger", "蔬菜汉堡", "Veggie Burger", "MEAT", (37.5, 33, 30), 6, 40, 26,
     "(names.plantmeat or names.plantmeat_cooked) and (names.onion or names.onion_cooked) and tags.veggie and tags.veggie >= 2",
     hint="树叶肉 ×1 + 洋葱 ×1 + 蔬菜 ≥2")
dish("leafymeatsouffle", "果冻沙拉", "Jelly Salad", "MEAT", (37.5, 50, 0), 6, 40, 50,
     "((names.plantmeat or 0) + (names.plantmeat_cooked or 0) >= 2 ) and tags.sweetener and tags.sweetener >= 2",
     hint="树叶肉 ×2 + 甜味剂 ≥2", notes="理智回复最高的料理之一")
dish("meatysalad", "牛肉沙拉", "Beefy Greens", "MEAT", (75, 5, 40), 6, 40, 25,
     "(names.plantmeat or names.plantmeat_cooked) and tags.veggie and tags.veggie >= 3",
     hint="树叶肉 ×1 + 蔬菜 ≥3")
dish("shroomcake", "蘑菇蛋糕", "Mushy Cake", "GOODIES", (25, 10, 0), 15, 20, 30,
     "names.moon_cap and names.red_cap and names.blue_cap and names.green_cap",
     hint="月亮蘑菇 + 红蘑菇 + 蓝蘑菇 + 绿蘑菇 各 1",
     effects=["食用后清除困倦并短暂抵抗睡眠"], tags=["sleep_resist"])
dish("sweettea", "舒缓茶", "Soothing Tea", "GENERIC", (0, 15, 3), 3, 20, 1,
     "names.forgetmelots and tags.sweetener and tags.frozen and not tags.monster and not tags.veggie and not tags.meat and not tags.fish and not tags.egg and not tags.fat and not tags.dairy and not tags.inedible",
     hint="勿忘我 ×1 + 甜味剂 ×1 + 冰 ×1，且不含肉/鱼/蛋/蔬菜/乳制品/脂肪/不可食用",
     temp="hot", temp_dur=5,
     effects=["持续回复理智（1 分钟内共 +30）"], tags=["sanity_regen"])
dish("koalefig_trunk", "象鼻酿无花果", "Fig-Stuffed Trunk", "MEAT", (150, 15, 60), 15, 40, 40,
     "(names.trunk_summer or names.trunk_cooked or names.trunk_winter) and (names.fig or names.fig_cooked)",
     hint="象鼻 ×1 + 无花果 ×1")
dish("figatoni", "无花果意面", "Figatoni", "VEGGIE", (56.25, 15, 30), 6, 40, 30,
     "(names.fig or names.fig_cooked) and tags.veggie and tags.veggie >= 2  and not tags.meat",
     hint="无花果 ×1 + 蔬菜 ≥2，且不含肉")
dish("figkabab", "无花果串", "Figkabab", "MEAT", (37.5, 10, 20), 15, 20, 30,
     "(names.fig or names.fig_cooked) and names.twigs and tags.meat and tags.meat >= 1 and (not tags.monster or tags.monster <= 1)",
     hint="无花果 ×1 + 树枝 ×1 + 肉 ≥1，怪物食物 ≤1", temp="hot", temp_dur=15)
dish("frognewton", "无花果蛙腿三明治", "Figgy Frogwich", "MEAT", (25, 5, 20), 15, 20, 1,
     "(names.fig or names.fig_cooked) and (names.froglegs or names.froglegs_cooked)",
     hint="无花果 ×1 + 蛙腿 ×1", temp="hot", temp_dur=15)
dish("bunnystew", "兔肉煲", "Bunny Stew", "MEAT", (37.5, 5, 20), 10, 10, 1,
     "(tags.meat and tags.meat < 1) and (tags.frozen and tags.frozen >= 2) and (not tags.inedible)",
     hint="肉 <1 + 冰 ≥2，且不含不可食用", temp="hot", temp_dur=5)
dish("justeggs", "纯蛋煎蛋", "Plain Omelette", "MEAT", (50, 5, 3), 10, 10, 0,
     "tags.egg and tags.egg >= 3", hint="蛋 ≥3")
dish("veggieomlet", "早餐煎锅", "Breakfast Skillet", "MEAT", (37.5, 5, 20), 20, 20, 1,
     "tags.egg and tags.egg >= 1 and tags.veggie and tags.veggie >= 1 and not tags.meat and not tags.dairy",
     hint="蛋 ≥1 + 蔬菜 ≥1，且不含肉与乳制品")
dish("talleggs", "苏格兰蛋", "Tall Scotch Eggs", "MEAT", (150, 5, 60), 15, 40, 10,
     "names.tallbirdegg and tags.veggie and tags.veggie >= 1",
     hint="高鸟蛋 ×1 + 蔬菜 ≥1")
dish("beefalofeed", "蒸树枝", "Steamed Twigs", "ROUGHAGE", (100, 0, 15), 20, 10, -5,
     "tags.inedible and not tags.monster and not tags.meat and not tags.fish and not tags.egg and not tags.fat and not tags.dairy and not tags.magic",
     hint="全部为不可食用材料（如 4 树枝），且不含肉/鱼/蛋/乳/脂肪/魔法",
     secondary="WOOD", effects=["主要作为野兽牛饲料"], tags=["beast_feed"])
dish("beefalotreat", "牛肉零食", "Beefalo Treats", "ROUGHAGE", (25, 0, 75), 20, 40, -4,
     "tags.inedible and tags.seed and names.forgetmelots and not tags.monster and not tags.meat and not tags.fish and not tags.egg and not tags.fat and not tags.dairy and not tags.magic",
     hint="树枝(不可食用) + 桦栗果(种子) + 勿忘我",
     effects=["主要作为野兽牛饲料"], tags=["beast_feed"])
dish("shroombait", "填馅夜帽菇", "Stuffed Night Cap", "MEAT", (18.75, -15, -20), 15, 20, 30,
     "((names.moon_cap or 0) >= 2 ) and names.monstermeat",
     hint="月亮蘑菇 ×2 + 怪物肉 ×1",
     effects=["食用后强制陷入沉睡/重度困倦"], tags=["monster", "sleep"])
dish("dustmeringue", "琥珀蜜", "Amberosia", "ELEMENTAL", (12.5, 0, 0), None, 40, 100,
     "names.refined_dust", hint="收集的尘埃 ×1",
     effects=["永不腐烂"], tags=["long_shelf"],
     src="scripts/preparednonfoods.lua",
     notes="优先级 100，是最容易判定的配方之一")

# --- 便携烹饪锅（沃利专属） ----------------------------------------------
dish("nightmarepie", "噩梦派", "Nightmare Pie", "VEGGIE", (25, 5, 1), 10, 40, 30,
     "names.nightmarefuel and names.nightmarefuel == 2 and (names.potato or names.potato_cooked) and (names.onion or names.onion_cooked)",
     station="portablecookpot",
     hint="梦魇燃料 ×2 + 土豆 ×1 + 洋葱 ×1",
     effects=["食用后生命与理智的百分比互换"], tags=["swap_hp_sanity"],
     notes="仅沃利可用便携烹饪锅制作")
dish("voltgoatjelly", "电羊羊羹", "Volt Goat Chaud-Froid", "GOODIES", (37.5, 10, 3), 10, 40, 30,
     "(names.lightninggoathorn) and (tags.sweetener and tags.sweetener >= 2) and not tags.meat",
     station="portablecookpot",
     hint="闪电羊角 ×1 + 甜味剂 ≥2，且不含肉",
     effects=["食用后攻击附带闪电伤害"], tags=["electric_attack"],
     notes="仅沃利可用便携烹饪锅制作")
dish("glowberrymousse", "发光浆果慕斯", "Glow Berry Mousse", "VEGGIE", (37.5, 10, 3), 8, 20, 30,
     "(names.wormlight or (names.wormlight_lesser and names.wormlight_lesser >= 2)) and (tags.fruit and tags.fruit >= 2) and not tags.meat and not tags.inedible",
     station="portablecookpot",
     hint="荧光浆果 ×1（或小型荧光浆果 ×2）+ 水果 ≥2，且不含肉与不可食用",
     effects=["食用后获得更强的照明效果"], tags=["light"],
     notes="仅沃利可用便携烹饪锅制作")
dish("frogfishbowl", "蓝带鱼排", "Fish Cordon Bleu", "MEAT", (37.5, -10, 20), 8, 40, 30,
     "((names.froglegs and names.froglegs >= 2) or (names.froglegs_cooked and names.froglegs_cooked >= 2 ) or (names.froglegs and names.froglegs_cooked)) and tags.fish and tags.fish >= 1 and not tags.inedible",
     station="portablecookpot",
     hint="蛙腿 ×2 + 鱼 ≥1，且不含不可食用",
     effects=["食用后一段时间内不潮湿/免疫雨水"], tags=["dry"],
     notes="仅沃利可用便携烹饪锅制作")
dish("dragonchilisalad", "火龙辣椒沙拉", "Hot Dragon Chili Salad", "VEGGIE", (25, 10, -3), 15, 15, 30,
     "(names.dragonfruit or names.dragonfruit_cooked) and (names.pepper or names.pepper_cooked) and not tags.meat and not tags.inedible and not tags.egg",
     station="portablecookpot",
     hint="火龙果 ×1 + 辣椒 ×1，且不含肉/蛋/不可食用",
     temp="hot", temp_dur=240,
     effects=["长时间免疫冰冻（240 秒内不会感到寒冷）"], tags=["warm", "nochill"],
     notes="仅沃利可用便携烹饪锅制作")
dish("gazpacho", "西班牙冷汤", "Gazpacho", "VEGGIE", (25, 10, 3), 15, 10, 30,
     "((names.asparagus and names.asparagus >= 2) or (names.asparagus_cooked and names.asparagus_cooked >= 2) or (names.asparagus and names.asparagus_cooked)) and (tags.frozen and tags.frozen >= 2)",
     station="portablecookpot",
     hint="芦笋 ×2 + 冰 ≥2", temp="cold", temp_dur=240,
     effects=["长时间免疫过热（240 秒内不会过热）"], tags=["cold"],
     notes="仅沃利可用便携烹饪锅制作")
dish("potatosouffle", "土豆舒芙蕾", "Puffed Potato Soufflé", "VEGGIE", (37.5, 15, 20), 10, 40, 30,
     "((names.potato and names.potato >= 2) or (names.potato_cooked and names.potato_cooked >= 2) or (names.potato and names.potato_cooked)) and tags.egg and not tags.meat and not tags.inedible",
     station="portablecookpot",
     hint="土豆 ×2 + 蛋 ≥1，且不含肉与不可食用",
     notes="仅沃利可用便携烹饪锅制作")
dish("monstertartare", "怪物塔塔", "Monster Tartare", "MEAT", (62.5, -20, -20), 10, 10, 30,
     "tags.monster and tags.monster >= 2 and not tags.inedible",
     secondary="MONSTER", station="portablecookpot",
     hint="怪物食物 ≥2，且不含不可食用",
     effects=["食用后理智与生命大幅下降"], tags=["monster"],
     notes="仅沃利可用便携烹饪锅制作")
dish("freshfruitcrepes", "鲜果可丽饼", "Fresh Fruit Crepes", "VEGGIE", (150, 15, 60), 10, 40, 30,
     "tags.fruit and tags.fruit >= 1.5 and names.butter and names.honey",
     station="portablecookpot",
     hint="水果 ≥1.5 + 黄油 ×1 + 蜂蜜 ×1",
     notes="仅沃利可用便携烹饪锅制作；韦斯最喜欢的食物")
dish("bonesoup", "骨头清汤", "Bone Bouillon", "MEAT", (150, 5, 32), 10, 40, 30,
     "names.boneshard and names.boneshard == 2 and (names.onion or names.onion_cooked) and (tags.inedible and tags.inedible < 3)",
     station="portablecookpot",
     hint="骨头碎片 ×2 + 洋葱 ×1，且不可食用 <3",
     notes="仅沃利可用便携烹饪锅制作")
dish("moqueca", "巴西炖鱼", "Moqueca", "MEAT", (112.5, 33, 60), 8, 40, 30,
     "tags.fish and (names.onion or names.onion_cooked) and (names.tomato or names.tomato_cooked) and not tags.inedible",
     station="portablecookpot",
     hint="鱼 ≥0.5 + 洋葱 ×1 + 番茄 ×1，且不含不可食用",
     notes="仅沃利可用便携烹饪锅制作")


# ---------------------------------------------------------------------------
# 角色
# ---------------------------------------------------------------------------

# (id, 中文, 英文, 最喜欢的食物 id, 饮食限制, 备注)
CHARACTERS = [
    ("wilson", "威尔逊", "Wilson", "baconeggs", [], "标准角色，没有饮食限制"),
    ("willow", "薇洛", "Willow", "hotchili", [], "免疫火焰伤害"),
    ("wolfgang", "沃尔夫冈", "Wolfgang", "potato_cooked", [],
     "饱食度上限 200，强壮状态伤害更高、掉饱食更快"),
    ("wendy", "温蒂", "Wendy", "bananapop", [], "攻击力 0.75x，理智上限 200"),
    ("wx78", "WX-78", "WX-78", "butterflymuffin", [],
     "不吃腐烂食物也不会受到惩罚；可用齿轮提升三围上限"),
    ("wickerbottom", "薇克巴顿", "Wickerbottom", "surfnturf", [],
     "过期食物收益更低（剩饭剩菜惩罚更重）"),
    ("woodie", "伍迪", "Woodie", "honeynuggets", [], "变身河狸时不能吃普通食物"),
    ("wes", "韦斯", "Wes", "freshfruitcrepes", [], "三围上限低（生命 75/饱食 75/理智 75）"),
    ("maxwell", "麦斯威尔", "Maxwell", "lobsterdinner", [], "生命上限仅 75"),
    ("wigfrid", "薇格弗德", "Wigfrid", "turkeydinner", ["meat_only"],
     "只能吃肉食（含鱼、怪物肉）与甜点类食物"),
    ("webber", "韦伯", "Webber", "icecream", [], "可以吃怪物食物且不受伤害惩罚"),
    ("winona", "薇诺娜", "Winona", "vegstinger", [], "制作速度更快"),
    ("wortox", "沃拓克斯", "Wortox", "pomegranate", [],
     "吃食物只获得一半饱食度，但可从灵魂获取饱食"),
    ("wormwood", "沃姆伍德", "Wormwood", "cave_banana_cooked", [],
     "吃食物不回复生命，需要靠肥料/阳光回血"),
    ("warly", "沃利", "Warly", None, [],
     "没有最喜欢的食物；只能吃自己用便携烹饪锅做的料理，重复吃同一种料理收益递减"),
    ("wurt", "沃特", "Wurt", "durian", ["no_meat"], "素食者，不能吃肉类（含鱼、怪物食物）"),
    ("walter", "沃尔特", "Walter", "trailmix", [], "理智受伤害/夜晚影响的方式与其他角色不同"),
    ("wanda", "旺达", "Wanda", "taffy", [], "用年龄代替生命，越老伤害越高"),
    ("wonkey", "温奇", "Wonkey", "cave_banana", [], "诅咒形态，只能吃香蕉类食物"),
]

DIET_RULES = {
    "meat_only": {
        "name_zh": "只吃肉食与甜点",
        "allowed_food_types": ["MEAT", "GOODIES"],
        "description": "薇格弗德只吃「肉类（含鱼、怪物）」与「甜点」类食物，蔬菜水果一律不吃。",
    },
    "no_meat": {
        "name_zh": "素食",
        "forbidden_food_types": ["MEAT"],
        "description": "沃特是素食者，不能吃「肉类」类型的食物（鱼类、怪物食物按肉类处理）。",
    },
}


# ---------------------------------------------------------------------------
# 需求 / 效果映射
# ---------------------------------------------------------------------------

EFFECTS = [
    ("health_value", "直接回复生命", "吃下去立刻回复的生命值"),
    ("hunger_value", "回复饥饿", "吃下去立刻回复的饱食度"),
    ("sanity_value", "回复理智", "吃下去立刻回复的理智值"),
    ("health_regen", "持续回复生命", "一段时间内不断回复生命（如彩虹糖豆）"),
    ("sanity_regen", "持续回复理智", "一段时间内不断回复理智（如舒缓茶）"),
    ("hunger_regen", "持续回复饥饿", "一段时间内不断回复饱食度"),
    ("warm", "升温 / 保暖", "食用后体温 +40，用于防冻伤"),
    ("cold", "降温 / 防过热", "食用后体温 -40，用于防过热"),
    ("light", "发光", "食用后角色自身发光"),
    ("sleep_resist", "抵抗困倦", "清除或免疫睡眠/困倦状态"),
    ("electric_attack", "电击攻击", "攻击附带闪电伤害"),
    ("dry", "防潮 / 防水", "免疫潮湿与雨水"),
    ("nochill", "免疫寒冷", "一段时间内不会感到寒冷"),
    ("sleep", "强制入睡", "食用后立刻入睡（可用来脱离危险）"),
    ("long_shelf", "超长保质", "几乎不会腐烂，适合长期储备"),
    ("no_monster", "非怪物食物", "不含怪物食物成分，不会掉理智/生命"),
    ("cheap", "材料廉价", "所需食材常见、容易获得"),
]

# (id, 中文名, 别名, 满足它的效果与权重)
NEEDS = [
    ("heal", "回复生命", ["回血", "生命", "血量", "治疗", "奶血", "hp"],
     [("health_value", 1.0), ("health_regen", 0.95)]),
    ("hunger", "回复饥饿", ["饱食", "饱食度", "吃饱", "饥饿", "填肚子", "hunger"],
     [("hunger_value", 1.0), ("hunger_regen", 0.8)]),
    ("sanity", "回复理智", ["理智", "san", "san值", "理智值", "心理健康"],
     [("sanity_value", 1.0), ("sanity_regen", 0.9)]),
    ("cooling", "降温 / 防过热", ["降温", "凉爽", "解暑", "防中暑", "过热", "夏天"],
     [("cold", 1.0)]),
    ("warming", "保暖 / 防冻伤", ["保暖", "热食", "防冷", "冻伤", "冬天"],
     [("warm", 1.0)]),
    ("light", "照明", ["发光", "照明", "夜视", "光源", "照亮"],
     [("light", 1.0)]),
    ("sleep_resist", "抵抗困倦", ["失眠", "困", "睡眠", "醒脑", "抗催眠"],
     [("sleep_resist", 1.0)]),
    ("combat", "战斗增益", ["战斗力", "电击", "打架", "输出", "buff"],
     [("electric_attack", 1.0)]),
    ("dry", "防潮 / 防水", ["防潮", "防水", "下雨", "潮湿", "湿透"],
     [("dry", 1.0)]),
    ("shelf", "长期保存", ["保存", "储存", "耐放", "保质期", "不腐烂", "囤货"],
     [("long_shelf", 1.0)]),
    ("efficiency", "性价比 / 省食材", ["性价比", "省", "便宜", "划算", "高效", "低消耗"], None),
    ("safe", "无负面效果", ["副作用", "不掉理智", "安全", "不扣血", "无毒"], None),
]


# ---------------------------------------------------------------------------
# 中文别名 / 常见叫法（用于名称检索）
# ---------------------------------------------------------------------------

ALIASES = {
    "肉丸": "meatballs", "肉球": "meatballs", "丸子": "meatballs",
    "炖肉": "bonestew", "肉汤": "bonestew", "大肉汤": "bonestew",
    "饺子": "perogies", "波兰饺子": "perogies",
    "培根蛋": "baconeggs", "培根煎蛋": "baconeggs",
    "蜂蜜火腿": "honeyham", "蜜汁火腿": "honeyham",
    "火龙果派": "dragonpie", "龙果派": "dragonpie",
    "华夫": "waffles", "华夫饼": "waffles",
    "太妃": "taffy", "糖果": "taffy",
    "冰淇淋": "icecream", "冰激凌": "icecream",
    "彩虹糖": "jellybean", "糖豆": "jellybean", "彩虹豆": "jellybean",
    "土豆泥": "mashedpotatoes", "奶油土豆泥": "mashedpotatoes",
    "芦笋汤": "asparagussoup",
    "鸡尾酒": "vegstinger", "蔬菜鸡尾酒": "vegstinger",
    "香蕉冰": "bananapop", "冰棒": "bananapop",
    "西瓜冰": "watermelonicle",
    "坚果": "trailmix", "综合坚果": "trailmix",
    "辣椒炖肉": "hotchili", "辣炖肉": "hotchili",
    "海鲜": "seafoodgumbo", "海鲜浓汤": "seafoodgumbo",
    "海陆": "surfnturf", "海陆大餐": "surfnturf", "牛排与龙虾": "surfnturf",
    "龙虾": "wobster_sheller_land", "龙虾正餐": "lobsterdinner",
    "龙虾浓汤": "lobsterbisque",
    "加州卷": "californiaroll", "寿司": "barnaclesushi",
    "果冻沙拉": "leafymeatsouffle",
    "蘑菇蛋糕": "shroomcake",
    "舒缓茶": "sweettea", "茶": "sweettea",
    "琥珀蜜": "dustmeringue",
    "噩梦派": "nightmarepie",
    "骨头汤": "bonesoup", "骨头清汤": "bonesoup",
    "蒸树枝": "beefalofeed",
    "牛肉零食": "beefalotreat",
    "大肉": "meat", "肉": "meat",
    "怪物肉": "monstermeat", "怪肉": "monstermeat",
    "小肉": "smallmeat", "肉块": "smallmeat",
    "鸡腿": "drumstick", "鸟腿": "drumstick",
    "蛙腿": "froglegs",
    "鱼肉": "fishmeat", "鱼": "fishmeat",
    "胡萝卜": "carrot", "萝卜": "carrot",
    "土豆": "potato", "马铃薯": "potato",
    "番茄": "tomato", "西红柿": "tomato",
    "洋葱": "onion", "大蒜": "garlic", "蒜": "garlic",
    "辣椒": "pepper", "彩椒": "pepper",
    "玉米": "corn", "爆米花": "corn_cooked",
    "南瓜": "pumpkin", "茄子": "eggplant", "芦笋": "asparagus",
    "浆果": "berries", "莓": "berries",
    "多汁浆果": "berries_juicy",
    "香蕉": "cave_banana", "洞穴香蕉": "cave_banana",
    "榴莲": "durian", "石榴": "pomegranate", "西瓜": "watermelon",
    "火龙果": "dragonfruit", "无花果": "fig",
    "红蘑菇": "red_cap", "绿蘑菇": "green_cap", "蓝蘑菇": "blue_cap",
    "月亮蘑菇": "moon_cap", "蘑菇": "red_cap",
    "蜂蜜": "honey", "蜂王浆": "royal_jelly",
    "黄油": "butter", "冰": "ice",
    "蛋": "bird_egg", "鸟蛋": "bird_egg", "鸡蛋": "bird_egg",
    "高鸟蛋": "tallbirdegg",
    "树枝": "twigs", "小树枝": "twigs",
    "曼德拉草": "mandrake", "曼德拉": "mandrake",
    "海带": "kelp", "海带叶": "kelp",
    "仙人掌": "cactus_meat", "仙人掌肉": "cactus_meat",
    "藤壶": "barnacle",
    "荧光浆果": "wormlight", "荧光果": "wormlight",
    "地衣": "lichen",
    "大树肉": "plantmeat", "树叶肉": "plantmeat",
    "象鼻": "trunk_summer",
    "梦魇燃料": "nightmarefuel", "噩梦燃料": "nightmarefuel",
    "蜂巢": "honeycomb",
    "勿忘我": "forgetmelots",
    "桦栗果": "acorn",
}


# ---------------------------------------------------------------------------
# 烹饪食材数值表（cooking.lua 的 AddIngredientValues 逐条转写）
# cooking=None 表示不可上锅；True 表示可烤
# ---------------------------------------------------------------------------

def build_cooking_values() -> dict:
    """返回 {prefab: {tag: value}}，与 cooking.lua 的 ingredients 表等价。"""
    table: dict[str, dict[str, float]] = {}
    cooked: set[str] = set()
    dried: set[str] = set()

    def add(names, tags, cancook=False, candry=False):
        for n in names:
            table[n] = dict(tags)
            if cancook:
                cooked.add(n)
                table[n + "_cooked"] = dict(tags, precook=1)
            if candry:
                dried.add(n)
                table[n + "_dried"] = dict(tags, dried=1)

    add(["pomegranate", "dragonfruit", "cave_banana"], {"fruit": 1}, True)
    add(["wormlight"], {"fruit": 1})
    add(["wormlight_lesser"], {"fruit": 0.5})
    add(["berries"], {"fruit": 0.5}, True)
    add(["berries_juicy"], {"fruit": 0.5}, True)
    add(["fig"], {"fruit": 0.5}, True)
    add(["durian"], {"fruit": 1, "monster": 1}, True)
    add(["honey", "honeycomb"], {"sweetener": 1}, True)
    add(["royal_jelly"], {"sweetener": 3}, True)
    add(
        ["carrot", "corn", "pumpkin", "eggplant", "cutlichen", "asparagus",
         "onion", "garlic", "tomato", "potato", "pepper"],
        {"veggie": 1},
        True,
    )
    add(["red_cap", "green_cap", "blue_cap", "moon_cap"], {"veggie": 0.5}, True)
    add(["meat"], {"meat": 1}, True, True)
    add(["monstermeat"], {"meat": 1, "monster": 1}, True, True)
    add(["froglegs", "drumstick", "batwing"], {"meat": 0.5}, True)
    add(["smallmeat", "batnose"], {"meat": 0.5}, True, True)
    add(["eel"], {"meat": 0.5, "fish": 1}, True)
    add(["fish"], {"meat": 1, "fish": 1}, True)
    add(["pondeel"], {"meat": 0.5, "fish": 1}, True)
    add(["pondfish"], {"meat": 0.5, "fish": 0.5})
    add(["fishmeat_small"], {"meat": 0.5, "fish": 0.5}, True)
    add(["fishmeat"], {"meat": 1, "fish": 1}, True)
    add(["kelp"], {"veggie": 0.5}, True, True)
    add(["mandrake"], {"veggie": 1, "magic": 1}, True)
    add(["egg"], {"egg": 1}, True)
    add(["tallbirdegg"], {"egg": 4}, True)
    add(["bird_egg"], {"egg": 1}, True)
    add(["butterflywings"], {"decoration": 2})
    add(["moonbutterflywings"], {"decoration": 2})
    add(["butter"], {"fat": 1, "dairy": 1})
    add(["twigs"], {"inedible": 1})
    add(["lightninggoathorn"], {"inedible": 1})
    add(["ice"], {"frozen": 1})
    add(["mole"], {"meat": 0.5})
    add(["cactus_meat"], {"veggie": 1}, True)
    add(["rock_avocado_fruit_ripe"], {"veggie": 1}, True)
    add(["watermelon"], {"fruit": 1}, True)
    add(["cactus_flower"], {"veggie": 0.5})
    add(["acorn"], {"seed": 1})
    add(["acorn_cooked"], {"seed": 1})
    add(["goatmilk"], {"dairy": 1})
    add(["milkywhites"], {"dairy": 1})
    add(["nightmarefuel"], {"inedible": 1, "magic": 1})
    add(["boneshard"], {"inedible": 1})
    add(["wobster_sheller_land"], {"meat": 1.0, "fish": 1.0})
    add(["barnacle", "barnacle_cooked"], {"meat": 0.25, "fish": 0.25})
    add(["plantmeat", "plantmeat_cooked"], {"meat": 1})
    add(["refined_dust"], {"decoration": 2})
    add(["forgetmelots"], {"decoration": 1})
    add(["trunk_summer", "trunk_winter", "trunk_cooked"], {"meat": 1})
    add(["ancientfruit_nightvision"], {"fruit": 1}, True)
    return table


# ---------------------------------------------------------------------------
# 组装
# ---------------------------------------------------------------------------

GENERIC_TAGS = {"health_value", "hunger_value", "sanity_value", "long_shelf"}

# 获取难度（1 随处可见 ~ 5 需要打 Boss/稀有事件），用于「性价比」排序
RARITY = {
    # 1 - 随处可见
    "berries": 1, "berries_juicy": 1, "carrot": 1, "twigs": 1, "seeds": 1,
    "lichen": 1, "kelp": 1, "kelp_cooked": 1, "kelp_dried": 1,
    "cactus_meat": 1, "cactus_meat_cooked": 1, "cactus_flower": 1,
    "corn": 1, "corn_cooked": 1, "potato": 1, "potato_cooked": 1,
    "tomato": 1, "tomato_cooked": 1, "garlic": 1, "garlic_cooked": 1,
    "onion": 1, "onion_cooked": 1, "pepper": 1, "pepper_cooked": 1,
    "asparagus": 1, "asparagus_cooked": 1, "pumpkin": 1, "pumpkin_cooked": 1,
    "eggplant": 1, "eggplant_cooked": 1,
    "smallmeat": 1, "smallmeat_cooked": 1, "smallmeat_dried": 1,
    "froglegs": 1, "froglegs_cooked": 1, "drumstick": 1, "drumstick_cooked": 1,
    "egg": 1, "egg_cooked": 1, "fishmeat_small": 1, "fishmeat_small_cooked": 1,
    "red_cap": 1, "red_cap_cooked": 1, "green_cap": 1, "green_cap_cooked": 1,
    "blue_cap": 1, "blue_cap_cooked": 1,
    "acorn": 1, "acorn_cooked": 1, "monstermeat": 1, "monstermeat_cooked": 1,
    "monstermeat_dried": 1, "butterflywings": 1, "eel": 3,
    # 2 - 常见
    "meat": 2, "meat_cooked": 2, "meat_dried": 2, "fishmeat": 2,
    "fishmeat_cooked": 2, "batwing": 2, "batwing_cooked": 2,
    "batnose": 2, "batnose_cooked": 2, "plantmeat": 2, "plantmeat_cooked": 2,
    "honey": 2, "honeycomb": 2, "ice": 2, "goatmilk": 2, "mole": 2,
    "watermelon": 2, "watermelon_cooked": 2, "forgetmelots": 2,
    "nightmarefuel": 2, "boneshard": 2, "rock_avocado_fruit_ripe": 2,
    "butter": 3, "wormlight_lesser": 3,
    # 3 - 少见
    "cave_banana": 3, "cave_banana_cooked": 3, "fig": 3, "fig_cooked": 3,
    "durian": 3, "durian_cooked": 3, "pomegranate": 3, "pomegranate_cooked": 3,
    "dragonfruit": 3, "dragonfruit_cooked": 3, "barnacle": 3,
    "barnacle_cooked": 3, "wobster_sheller_land": 3, "moon_cap": 3,
    "moon_cap_cooked": 3, "wormlight": 3, "glowberry_dried": 3,
    "trunk_summer": 3, "trunk_winter": 3, "trunk_cooked": 3,
    "tallbirdegg": 3, "tallbirdegg_cooked": 3, "refined_dust": 3,
    "moonbutterflywings": 3, "lightninggoathorn": 4,
    # 4 - 稀有
    "mandrake": 4, "mandrake_cooked": 4, "lightninggoathorn": 4,
    # 5 - Boss / 需要长时间积累
    "royal_jelly": 5,
}

DISH_TYPE_TAGS = {
    "MEAT": ["meat"],
    "FISH": ["fish"],
    "VEGGIE": ["veggie"],
    "GOODIES": ["sweet"],
    "FRUIT": ["fruit"],
    "EGG": ["egg"],
    "DAIRY": ["dairy"],
    "FAT": ["fat"],
    "GENERIC": ["plain"],
    "ROUGHAGE": ["roughage"],
    "ELEMENTAL": ["elemental"],
}


def auto_tags(rec: dict) -> list[str]:
    tags = set()
    st = rec["stats"]
    if st["health"] > 0:
        tags.add("health_value")
    if st["hunger"] > 0:
        tags.add("hunger_value")
    if st["sanity"] > 0:
        tags.add("sanity_value")
    if st["health"] < 0 or st["sanity"] < 0:
        tags.add("has_penalty")
    perish = rec["perish_days"]
    if perish is None or (perish is not None and perish >= 20):
        tags.add("long_shelf")
    if rec.get("temperature") == "hot":
        tags.add("warm")
    if rec.get("temperature") == "cold":
        tags.add("cold")
    if rec["kind"] == "dish":
        for t in DISH_TYPE_TAGS.get(rec["food_type"], []):
            tags.add(t)
        if rec.get("secondary_food_type") == "MONSTER":
            tags.add("monster")
        if "monster" in tags and st["sanity"] < 0:
            tags.add("monster_risk")
    tags.update(rec.get("extra_tags") or [])
    return sorted(tags)


# ---------------------------------------------------------------------------
# 用户叠加层：data/custom/*.json
#
# 用户在 ``data/custom/`` 里放的文件会在构建时合并进数据库，因此本脚本可以
# 反复重跑而不会冲掉自己录的条目。文件名以 ``_`` 或 ``.`` 开头的会被忽略
# （模板 ``_TEMPLATE.json`` 就是靠这个规则不被导入的）。
# ---------------------------------------------------------------------------

CUSTOM_DIR = "custom"


def _read_custom_files(data_dir: Path) -> dict:
    payload = {"ingredients": [], "dishes": [], "characters": [], "aliases": {}}
    folder = data_dir / CUSTOM_DIR
    if not folder.is_dir():
        return payload

    for path in sorted(folder.glob("*.json")):
        if path.name.startswith(("_", ".")):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"用户条目文件 {path.name} 不是合法 JSON：{exc}") from exc
        if not isinstance(data, dict):
            raise SystemExit(f"用户条目文件 {path.name} 顶层必须是对象")
        for key in ("ingredients", "dishes", "characters"):
            items = data.get(key) or []
            if not isinstance(items, list):
                raise SystemExit(f"{path.name} 的 {key} 必须是数组")
            payload[key].extend(items)
        aliases = data.get("aliases") or {}
        if isinstance(aliases, dict):
            payload["aliases"].update(aliases)
    return payload


def _merge_entities(target: list[dict], records: list[dict], kind: str) -> dict[str, dict]:
    """把用户条目并入内置条目；同 id 时用户条目覆盖内置条目。"""
    index = {rec["id"]: i for i, rec in enumerate(target)}
    cook_overrides: dict[str, dict] = {}
    for raw in records:
        rec = dict(raw)
        rec["kind"] = kind
        rec.setdefault("favorite_of", [])
        rec.setdefault("effect_tags", [])
        if "cook_values" in rec:
            cook_overrides[rec["id"]] = dict(rec["cook_values"])
        if rec["id"] in index:
            target[index[rec["id"]]] = rec
        else:
            index[rec["id"]] = len(target)
            target.append(rec)
    return cook_overrides


def load_custom_entries(data_dir: Path) -> dict:
    """读取并合并用户条目，返回给 main 用的附加信息。"""
    payload = _read_custom_files(data_dir)
    cook_overrides = _merge_entities(INGREDIENTS, payload["ingredients"], "ingredient")
    # 料理不是锅料，它的 cook_values 不参与 cooking_values 表
    _merge_entities(DISHES, payload["dishes"], "dish")

    existing_chars = {c[0] for c in CHARACTERS}
    for ch in payload["characters"]:
        cid = ch.get("id")
        if not cid or cid in existing_chars:
            continue
        CHARACTERS.append((
            cid, ch.get("name_zh") or cid, ch.get("name_en") or cid,
            ch.get("favorite_food"), ch.get("diet_rules") or [],
            ch.get("notes") or "",
        ))
        existing_chars.add(cid)

    for alias, eid in payload["aliases"].items():
        ALIASES.setdefault(alias, eid)

    count = len(payload["ingredients"]) + len(payload["dishes"]) + len(payload["characters"])
    return {"count": count, "cook_overrides": cook_overrides}


def main(argv: list[str] | None = None) -> int:
    global DATA

    parser = argparse.ArgumentParser(
        description="构建 data/*.json（会合并 data/custom/ 里的用户条目）")
    parser.add_argument("--data-dir", type=Path, default=DATA,
                        help="数据目录，默认仓库根目录下的 data/")
    args = parser.parse_args(argv)
    DATA = args.data_dir

    DATA.mkdir(parents=True, exist_ok=True)

    custom = load_custom_entries(DATA)
    if custom["count"]:
        print(f"合并用户条目：{custom['count']} 条（来自 {DATA / CUSTOM_DIR}）")

    # 食物类型（12 类 + 扩展）
    core = ["MEAT", "FISH", "VEGGIE", "FRUIT", "EGG", "DAIRY",
            "SWEETENER", "FAT", "MONSTER", "DECORATION", "MAGIC", "INEDIBLE"]
    extended = ["GOODIES", "GENERIC", "ROUGHAGE", "ELEMENTAL", "BERRY", "SEED"]
    food_types = {
        "note": (
            "《饥荒：联机版》的食物类型共 12 种核心类别（前 12 项），"
            "是烹饪锅配方判定的分类基础；另有若干扩展类别用于描述无法直接下锅的食物。"
        ),
        "core": [
            {
                "id": t,
                "name_zh": FOODTYPE_ZH[t],
                "used_in_cooking_pot": t in {
                    "MEAT", "FISH", "VEGGIE", "FRUIT", "EGG", "DAIRY",
                    "SWEETENER", "FAT", "MONSTER", "DECORATION", "MAGIC", "INEDIBLE",
                },
            }
            for t in core
        ],
        "extended": [{"id": t, "name_zh": FOODTYPE_ZH[t]} for t in extended],
        "cooking_tags": [
            {"id": "meat", "name_zh": "肉"}, {"id": "fish", "name_zh": "鱼"},
            {"id": "veggie", "name_zh": "蔬菜"}, {"id": "fruit", "name_zh": "水果"},
            {"id": "egg", "name_zh": "蛋"}, {"id": "dairy", "name_zh": "乳制品"},
            {"id": "sweetener", "name_zh": "甜味剂"}, {"id": "fat", "name_zh": "脂肪"},
            {"id": "monster", "name_zh": "怪物食物"}, {"id": "decoration", "name_zh": "装饰"},
            {"id": "magic", "name_zh": "魔法"}, {"id": "inedible", "name_zh": "不可食用"},
            {"id": "frozen", "name_zh": "冰（辅助）"}, {"id": "seed", "name_zh": "种子（辅助）"},
        ],
    }
    (DATA / "food_types.json").write_text(
        json.dumps(food_types, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 角色
    fav_map: dict[str, list[dict]] = {}
    characters = []
    for cid, zh, en, fav, diet, note in CHARACTERS:
        rec = {
            "id": cid,
            "name_zh": zh,
            "name_en": en,
            "favorite_food": fav,
            "diet_rules": diet,
            "notes": note,
        }
        if fav:
            foods = [e for e in DISHES + INGREDIENTS if e["id"] == fav]
            if foods:
                hunger = foods[0]["stats"]["hunger"]
                mult, tier = affinity_for(hunger)
                rec["affinity_multiplier"] = mult
                rec["affinity_tier"] = tier
                rec["affinity_bonus_hunger"] = 15
                rec["affinity_description"] = (
                    f"食用该食物时饱食度按 {mult}× 结算（即额外 +15 饱食），"
                    "额外部分同样受新鲜度影响"
                )
                fav_map.setdefault(fav, []).append(
                    {"character": cid, "name_zh": zh, "multiplier": mult,
                     "bonus_hunger": 15}
                )
        characters.append(rec)
    (DATA / "characters.json").write_text(
        json.dumps(
            {"characters": characters, "diet_rules": DIET_RULES},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # 把 favorite_of / effect_tags / rarity 回填到实体
    for e in DISHES + INGREDIENTS:
        e["favorite_of"] = fav_map.get(e["id"], [])
        e["effect_tags"] = auto_tags(e)
        if e["kind"] == "ingredient":
            # 用户条目可以自带 rarity，没有才查内置表
            e["rarity"] = e.get("rarity") or RARITY.get(e["id"], 3)

    cooking_values = build_cooking_values()
    # 用户条目的食物值优先于内置表
    for cid, values in custom["cook_overrides"].items():
        cooking_values[cid] = dict(values)
    (DATA / "cooking_values.json").write_text(
        json.dumps(cooking_values, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    # 数值都从 cooking_values 兜底（食材条目里手写的值以表为准校验）
    for e in INGREDIENTS:
        ref = cooking_values.get(e["id"])
        if ref is not None:
            e["cook_values"] = dict(ref)

    # 效果 / 需求
    (DATA / "effects.json").write_text(
        json.dumps(
            {
                "effects": [
                    {"id": i, "name_zh": n, "description": d} for i, n, d in EFFECTS
                ],
                "needs": [
                    {
                        "id": nid,
                        "name_zh": zh,
                        "aliases": aliases,
                        "satisfying_effects": (
                            None if eff is None
                            else [{"effect": e, "weight": w} for e, w in eff]
                        ),
                        "derived": eff is None,
                    }
                    for nid, zh, aliases, eff in NEEDS
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    (DATA / "aliases.json").write_text(
        json.dumps(ALIASES, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    entities = INGREDIENTS
    (DATA / "entities.json").write_text(
        json.dumps(
            {
                "meta": {
                    "game": "Don't Starve Together",
                    "scope": "食材与生食实体（含烹饪锅可用材料）",
                    "count": len(entities),
                },
                "entities": entities,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    (DATA / "dishes.json").write_text(
        json.dumps(
            {
                "meta": {
                    "game": "Don't Starve Together",
                    "scope": "烹饪锅 / 便携烹饪锅料理",
                    "count": len(DISHES),
                    "cook_time_formula": "游戏内烹饪时长 = cooktime × 20 秒",
                },
                "dishes": DISHES,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"entities={len(entities)} dishes={len(DISHES)} characters={len(characters)}")
    print(f"cooking ingredient entries = {len(cooking_values)}")
    missing = [e['id'] for e in INGREDIENTS
               if e['kind'] == 'ingredient' and e['cook_values'] == {}
               and e['id'] not in {'honeycomb', 'seeds'}]
    print("ingredients without cook values:", missing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
