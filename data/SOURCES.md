# 数据来源与核对方法

本项目所有数值都来自**可追溯的公开来源**，没有手写臆测的数值。

## 一手来源（权威）：游戏脚本

《饥荒：联机版》的 Lua 脚本是游戏逻辑的最终依据。本项目使用社区整理的脚本快照：

<https://github.com/taichunmin/dont-starve-together-game-scripts>

| 文件 | 用途 |
| --- | --- |
| `scripts/tuning.lua` | 所有数值档位常量：`HEALING_*` / `CALORIES_*` / `SANITY_*` / `PERISH_*` / `STACK_SIZE_*` / `FOOD_TEMP_*` / `AFFINITY_15_CALORIES_*` |
| `scripts/cooking.lua` | 每个食材的**烹饪食物值**（`AddIngredientValues`）、命名别名、可烤/可晒标记 |
| `scripts/preparedfoods.lua` | 烹饪锅配方的判定函数 `test`、优先级、三围、保质期、烹饪时长 |
| `scripts/preparedfoods_warly.lua` | 11 条沃利便携烹饪锅专属配方 |
| `scripts/preparednonfoods.lua` | 琥珀蜜（Amberosia）等非食物产物 |
| `scripts/prefabs/preparedfoods.lua` | 料理的堆叠上限（`STACK_SIZE_SMALLITEM` = 40）与属性装配方式 |
| `scripts/prefabs/meats.lua` | 各类肉的属性与堆叠上限 |
| `scripts/prefabs/veggies.lua` | 农作作物（土豆/番茄/洋葱/大蒜/辣椒/芦笋/无花果/海带等）的生熟属性与堆叠上限 |
| `scripts/components/stackable.lua` | 堆叠上限的**默认值**（`STACK_SIZE_MEDITEM` = 20） |

## 二手来源（核对）：Don't Starve Wiki（wiki.gg）

通过 MediaWiki API 直接取页面 wikitext，便于结构化解析：

| 页面 | 用途 |
| --- | --- |
| `Dishes` / `Crock Pot/Recipe Table` | 配方总表、优先级、常见组合的交叉核对 |
| `Food/Table` | 食材三围与保质期（用 `tools/parse_wiki_food_table.py` 解析） |
| `Food Value/DST` | 食物值分类（肉/鱼/水果/蔬菜/蛋/甜味剂/乳制品/冰/不可食用/装饰/魔法/种子） |
| `Food Type/DST` | 食物类型（12 类核心类别）与角色饮食限制（薇格弗德只吃肉与甜点、沃特素食） |
| `Food/DST`（`#Favorite Food` 一节） | 18+1 个角色最喜欢的食物 |
| `最喜欢的食物`（中文站） | 最喜欢食物的效果描述交叉核对 |

API 端点示例：

```
https://dontstarve.wiki.gg/api.php?action=parse&page=Food%20Value/DST&prop=wikitext&format=json&formatversion=2
```

## 关键机制的处理方式

### 1. 只收《联机版》的数据

wiki 的表格混有《饥荒》本体、巨人国、海难、哈姆雷特的内容。本项目**只收录
《联机版》存在且可用的条目**（凡是以 `Shipwrecked` / `Hamlet` 独占标记出现的，
一律不进入数据库）。

### 2. 「食物类型 12」的含义

游戏里 `FOODTYPE` 的 12 个烹饪分类是配方判定的基础：

`肉 meat`、`鱼 fish`、`蔬菜 veggie`、`水果 fruit`、`蛋 egg`、`乳制品 dairy`、
`甜味剂 sweetener`、`脂肪 fat`、`怪物食物 monster`、`装饰 decoration`、
`魔法 magic`、`不可食用 inedible`

数据库里每条实体都有 `food_type`（枚举值 + 中文名），食材另有 `cook_values`
记录它在锅里贡献的**数值**（例如大肉是 `{"meat": 1.0}`，蛙腿是 `{"meat": 0.5}`）。
此外还有 `frozen`（冰）与 `seed`（种子）两个辅助值，以及
`GOODIES / GENERIC / ROUGHAGE / ELEMENTAL / BERRY / SEED` 等无法直接下锅的扩展类别。

### 3. 堆叠上限

游戏里的堆叠上限由 `stackable.maxsize` 决定，默认值是
`STACK_SIZE_MEDITEM = 20`；显式设置了 `STACK_SIZE_SMALLITEM = 40` 的是 40；
南瓜/茄子/榴莲/西瓜这类体积大的作物不设置，因此是 20。数据库按这套规则落值。

### 4. 烹饪时长

配方里的 `cooktime` 是「烹饪节奏数」，游戏内时长 = `cooktime × 20 秒`。
例如肉丸 `0.75 → 15 秒`，曼德拉草汤 `3 → 60 秒`。数据库存的是**秒**。

### 5. 最喜欢的食物与亲和倍率

《联机版》里每个角色有 1 个最喜欢的食物，吃它时**额外回复 15 点饱食**。
实现上游戏给每种食物配了一个倍率常量（`AFFINITY_15_CALORIES_*`），使
`饱食度 × 倍率 = 原值 + 15`：

| 食物原饱食 | 倍率常量 | 结算后 |
| --- | --- | --- |
| 9.375 | `AFFINITY_15_CALORIES_TINY` = 2.6 | 24.375 |
| 12.5 | `AFFINITY_15_CALORIES_SMALL` = 2.2 | 27.5 |
| 25 | `AFFINITY_15_CALORIES_MED` = 1.6 | 40 |
| 37.5 | `AFFINITY_15_CALORIES_LARGE` = 1.4 | 52.5 |
| 75 | `AFFINITY_15_CALORIES_HUGE` = 1.2 | 90 |
| 150 | `AFFINITY_15_CALORIES_SUPERHUGE` = 1.1 | 165 |

数据库的 `characters.json` 里直接给出了每个角色对应的倍率，`tools/build_data.py`
用上表自动推导，因此不会出现手抄错误。

## 中文 Wiki 页面链接（`wiki_links.json`）

界面上每个条目都带一个中文 wiki 链接，数据来自 `tools/build_wiki_links.py`：

* 目标站点：<https://dontstarve.wiki.gg/zh/>（中文站，有 MediaWiki API 可核对）。
* 未采用 huijiwiki：它对自动化访问返回 403，无法验证链接是否存在，
  不验证就写死 190 个 URL 会有大量 404 风险。
* 解析方式：英文名 → 中文名 → 全站标题精确匹配 → 站内搜索，四级漏斗。
  匹配规则很严（完全同名或相似度 ≥0.9），**宁可没有链接也不链错**。
* 结果：190 条中 **154 条**有独立页面；其余 36 条在中文站确实没有页面
  （已用 API 确认，例如 `Garlic` 重定向到「大蒜」，而「大蒜」是红链），
  界面退回站内搜索页并明确提示。

重新生成：

```bash
python tools/build_wiki_links.py --refresh
```

## 数据可能存在的偏差

* 脚本快照的时间点略早于最新补丁，因此**补丁新增的内容可能缺失**；
  目前已知缺失的有「花瓣茶」系列、「八宝泥饼」、「鱼头串」等 2025 年新增条目。
  自行更新方式见 README 的「更新数据」一节。
* 少数条目的三围来自 wiki 且在 `data_source` 字段里标注为 `wiki+est`
  （如月亮蘑菇的生熟数值、月蛾翅膀、蜂王浆），属于「wiki 有、脚本未直接给出」的情况。
* 中文名采用玩家社群通用译名；官方译名变动不影响 `id` 的稳定性。
