# 饥荒：联机版 · 食谱管理工具（dst-food）

一个为《饥荒：联机版》（*Don't Starve Together*）玩家设计的综合性食谱管理工具：
**完整的食材/料理数据库 + 与游戏脚本一致的烹饪锅判定 + 智能检索与组合推荐**。

* 同时提供 **图形界面**（本地网页 / 桌面窗口）与 **命令行 / 交互模式**。
* 纯 **Python 3.8+ 标准库**实现，零第三方依赖；数据库是纯 JSON 文件。
* 烹饪判定不是"查表近似"，而是把游戏里 `preparedfoods.lua` 的 `test` 判定
  表达式**逐字转译**过来执行，优先级 / 并列随机 / 兜底湿糊糊全部还原。
* 推荐系统按「需求 → 效果」映射打分，**一种需求可以由多种效果满足**
  （例如"回复生命"既能由高生命料理满足，也能由彩虹糖豆的持续回血满足）。

---

## 图形界面

```bash
python main.py web        # 启动本地网页界面并自动打开浏览器（推荐）
python main.py gui        # 启动桌面窗口界面（tkinter）
```

![检索页](docs/screenshots/01-search.png)

网页版有 7 个页面：**检索 / 烹饪锅 / 推荐 / 组合 / 数据库 / 角色 / 机制**，支持深色与浅色主题（右上角切换）。

每个条目都带一个指向**中文 Wiki** 的链接：检索卡片上是 `中文 Wiki ↗` 徽章，详情面板底部是对应按钮；
该 wiki 暂无独立页面的条目会显示 `Wiki 搜索 ↗` 并跳到站内搜索（190 条中 154 条有独立页面）。

桌面窗口版（`python main.py gui`）的四个标签页：

| | |
| --- | --- |
| ![桌面-推荐](docs/screenshots/09-tk-recommend.png) | ![桌面-数据库](docs/screenshots/10-tk-database.png) |
| **推荐**：需求 / 现有食材都是"点一下就勾选"的多选列表，两个列表都能打字筛选 | **数据库**：搜索框 + 类别 / 饮食 / 特殊效果 / 排序 |
| ![桌面-烹饪锅](docs/screenshots/11-tk-cook.png) | |
| **烹饪锅**：4 个食材框可直接输入筛选（中文 / 英文 / id 都行） | |

> 推荐里的「还差」按**需求**给出而不是点名某几样食材：需要 1.5 单位蔬菜时写
> `蔬菜 ≥1.5`；只有配方真的点名要某种食材（如 `曼德拉草`）时才写具体名字，
> 并标出你手上已有多少（`肉 ≥2.5（现有 1）`）。


|  |  |
| --- | --- |
| ![烹饪锅判定](docs/screenshots/02-cook.png) | ![需求推荐](docs/screenshots/03-recommend.png) |
| **烹饪锅**：4 格放入食材，显示食物值合计与产物，优先级并列会明确提示 | **推荐**：选角色 / 需求 / 现有食材，结果带评分条与理由分解 |
| ![组合推荐](docs/screenshots/06-combos.png) | ![数据库](docs/screenshots/04-database.png) |
| **组合**：现有食材按真实 4 格枚举，给出产物与占比 | **数据库**：190 条可排序筛选，点行看详情 |
| ![条目详情](docs/screenshots/07-detail.png) | ![角色](docs/screenshots/05-characters.png) |
| **详情**：三围 / 保质 / 堆叠 / 配方判定式 / 示例配方 | **角色**：最喜欢的食物、亲和倍率、饮食限制 |

![浅色主题](docs/screenshots/08-light.png)

界面参数：

```bash
python main.py web --port 9000      # 换端口（被占用会自动顺延）
python main.py web --no-browser     # 只启动服务，不自动开浏览器
python main.py web --verbose        # 打印每个 HTTP 请求，便于排查
python main.py web --host 0.0.0.0   # 让局域网内其它设备也能访问
```

网页版支持**可分享的深链接**（会自动打开对应页面并跑一次）：

```
http://127.0.0.1:8765/#cook/meat,berries,honey,twigs     # 打开烹饪锅并判定
http://127.0.0.1:8765/#recommend/heal,sanity            # 打开推荐并生成结果
http://127.0.0.1:8765/#combos/meat,meat,meat,berries     # 打开组合并枚举
http://127.0.0.1:8765/#detail/dragonpie                  # 直接看某条资料
http://127.0.0.1:8765/#database                          # 数据库
```

> 界面只监听回环地址、不提供任何写操作，可以放心开在后台。
> 桌面窗口版与网页版共用同一套判定/推荐代码（`dstfood/service.py`），结果完全一致。

## 命令行 / 交互模式

```bash
python main.py                       # 查看帮助
python main.py repl                  # 进入交互模式

# 名称检索：支持中文名、英文名、英文 id、常见别名、错别字
python main.py search 肉丸
python main.py search dragonpi       # 打错也能匹配到 Dragonpie
python main.py search 回血           # 提示这是一个"需求"，转去推荐

# 查看条目全部字段
python main.py show 蜂蜜火腿

# 烹饪锅判定：给 1~4 个食材，算出会出什么（真·游戏判定）
python main.py cook 肉 肉 肉 肉          # → 肉汤
python main.py cook 肉 浆果 蜂蜜 树枝     # → 烤肉串
python main.py cook --portable 梦魇燃料 梦魇燃料 土豆 洋葱

# 反解料理配方：这道菜到底怎么配
python main.py recipe 火龙果派

# 组合推荐
python main.py recommend --character 威尔逊 --need 回复生命 --need 回复理智 --top 8
python main.py recommend --need 回复生命 --have 浆果 --have 蜂蜜 --have 肉
python main.py combos --have 肉,浆果,蜂蜜,树枝,冰,蛋      # 这堆食材怎么配最划算

# 数据浏览
python main.py list --kind dish --sort health
python main.py characters
python main.py needs
python main.py mechanics             # 烹饪锅机制速查
```

交互模式里可以直接输入名字查看详情，也可以用 `/做 肉 肉 肉 树枝` 之类的快捷命令：

```
dst> 肉丸
dst> /做 肉 浆果 蜂蜜 树枝
dst> /荐 --need 保暖 --have 辣椒
dst> /配 肉,浆果,蜂蜜,树枝
dst> /help
```

## 数据库规模

| 内容 | 数量 |
| --- | --- |
| 食材 / 生食实体 | 110 |
| 烹饪锅 + 便携锅料理 | 80（其中沃利专属 11） |
| 角色（含最喜欢的食物与亲和倍率） | 19 |
| 烹饪锅食材数值条目（含生熟变体） | 124 |
| 中文别名 / 口语叫法 | 125 |
| 预计算示例配方 | 80 道菜 × 最多 16 套组合 |
| 中文 Wiki 链接 | 190 条全部可点（154 条直达条目页，36 条回落站内搜索） |

每条实体都包含需求书要求的全部词条：

`中文名`、`英文名`、`代码英文 id`、`食物类型（12 类）`、`回复生命/理智/饥饿`、
`保质期`、`堆叠上限`、`食用类型`、`食材类型`、`获取方式`、`烹饪工具与时长`、
`特殊食用效果`、`对应最喜欢的食物角色与亲和倍率`，另外补充了
`烹饪锅食物值`、`烹饪优先级`、`配方判定式`、`示例配方`、`获取难度`、`数据来源`。

## 命令一览

| 命令 | 作用 |
| --- | --- |
| `web` | 启动本地网页图形界面（`--port` `--host` `--no-browser` `--verbose`） |
| `gui` | 启动桌面窗口界面（tkinter） |
| `search <词>` | 名称/别名/错别字检索，`--kind` `--type` `--category` 过滤，`--links` 附加中文 Wiki 链接列 |
| `show <名>` | 条目详情（含中文 Wiki 链接；加全局 `--json` 输出原始记录） |
| `cook <食材…>` | 烹饪锅判定，`--portable` 走便携烹饪锅 |
| `recipe <料理>` | 反解 4 格食材组合（按稀有度从省到贵） |
| `recommend` | 按 `--character` / `--need` / `--have` 推荐，`--detail` 展开理由 |
| `combos` | 把现有食材按 4 格枚举，算出最值得做的菜 |
| `list` | 列表，`--kind` `--type` `--category` `--sort` |
| `characters` | 角色、最喜欢的食物、亲和倍率、饮食限制 |
| `needs` | 推荐系统支持的需求与别名 |
| `mechanics` | 烹饪锅机制速查 |
| `repl` | 终端交互模式 |

全局参数：`--json`（结构化输出）、`--data-dir`（指定数据目录）、`--version`。

## 目录结构

```
.
├── main.py                 入口脚本
├── dstfood/                核心包（纯标准库）
│   ├── registry.py         数据加载、索引、实体模型
│   ├── luaexpr.py          Lua 配方表达式 → Python 可执行判定
│   ├── cooking.py          烹饪锅判定器 + 配方反解
│   ├── search.py           名称检索（精确/别名/前缀/子串/相似度/文本）
│   ├── recommend.py        需求→效果映射与推荐打分、组合枚举
│   ├── formatting.py       中文等宽表格与详情卡片
│   ├── service.py          UI 无关的服务层（界面与 CLI 共用）
│   ├── webui.py            网页版后端（http.server + /api）
│   ├── tkui.py             桌面窗口版（tkinter）
│   └── cli.py              命令行与交互模式
├── web/                    网页版前端（原生 HTML/CSS/JS，无框架）
│   ├── index.html
│   ├── style.css
│   └── app.js
├── data/                   纯 JSON 数据库
│   ├── entities.json       食材 / 生食
│   ├── dishes.json         料理（含 Lua 判定式）
│   ├── characters.json     角色、最喜欢的食物、饮食限制
│   ├── cooking_values.json 烹饪食物值表
│   ├── recipes.json        预计算示例配方
│   ├── wiki_links.json     中文 Wiki 页面标题与链接
│   ├── effects.json        效果与需求映射
│   ├── food_types.json     12 类食物类型定义
│   ├── aliases.json        中文别名
│   ├── custom/             用户录入的条目（叠加层，重跑构建不会丢）
│   │   ├── README.md
│   │   └── _TEMPLATE.json  录入模板（下划线开头的文件不会被导入）
│   └── SOURCES.md          数据来源与核对方法
├── tools/                  构建与自检脚本（运行期不需要）
│   ├── import_entries.py   ★ 录入脚本：校验模板 JSON 并导入
│   ├── build_data.py       生成 data/*.json（合并 data/custom/）
│   ├── build_recipes.py    生成 data/recipes.json
│   ├── build_wiki_links.py 解析中文 Wiki 页面标题
│   ├── selfcheck_recipes.py 全料理反解自检
│   ├── smoke_web.py        网页接口自检
│   ├── smoke_tk.py         桌面界面冒烟测试
│   ├── smoke_repl.py       交互模式冒烟测试
│   ├── check_web_wiring.py 前端 DOM 接线检查
│   └── parse_wiki_food_table.py  wiki 表格解析（数据核对）
├── docs/
│   ├── 技术总结.md
│   ├── 录入条目指南.md      录入字段逐条说明
│   └── screenshots/        界面截图
└── tests/test_dstfood.py   69 项单元测试
```

## 数据准确性

* 数值来源见 [data/SOURCES.md](data/SOURCES.md)：以**游戏脚本**为一手权威来源，
  用 wiki 表格交叉核对。
* 13 组玩家公认的配方结果写成了回归测试（4 大肉=肉汤、4 怪物肉=怪物千层面、
  4 树枝=蒸树枝、2 蛋 2 肉=培根煎蛋、4 蜂蜜=太妃糖……）。
* `python tools/selfcheck_recipes.py` 会把 80 道料理全部反解一遍，并回代验证
  组合确实产出该料理，当前 **80/80 通过**。
* 中文 Wiki 链接由 `tools/build_wiki_links.py` 通过 MediaWiki API 逐条解析并核对，
  **不手写 URL**；匹配不到独立页面的条目宁可退回站内搜索，也不链到不相干的页面
  （早期版本用宽松模糊匹配，曾把「蝙蝠鼻子」链到「蝙蝠」，已改为"完全同名或相似度 ≥0.9"）。

运行测试与自检：

```bash
python -m unittest discover -s tests -v   # 69 项单元测试（含 HTTP 接口与录入流程）
python tools\selfcheck_recipes.py         # 80 道料理反解 + 回代验证
python tools\smoke_web.py                 # 需要先 python main.py web --no-browser
python tools\smoke_tk.py                  # 桌面界面冒烟测试
python tools\check_web_wiring.py          # 前端 DOM 接线检查
```

## 录入新条目（游戏更新后）

不必改代码：按模板编辑一个 JSON，用脚本导入即可。**三步**：

```bash
# 1. 生成模板
python tools/import_entries.py --template 2026-02更新.json

# 2. 照模板填好新食材 / 新料理，先校验预览（不会写入）
python tools/import_entries.py 2026-02更新.json

# 3. 确认无误后正式导入：写入 data/custom/ 并自动重建数据库
python tools/import_entries.py 2026-02更新.json --apply
```

脚本会打印一张「要新增什么」的表，以及**警告**（数值超范围、配方引用了不存在的食材、
缺配方速记……）和**错误**（id 非法、食物类型不在枚举里、`test` 编译不过、
同 id 冲突……）。有错误就一条都不写。

| 参数 | 作用 |
| --- | --- |
| `--apply` | 真正写入并重建（不加就是纯预览） |
| `--overwrite` | 允许覆盖库里已存在的同 id 条目（官方改数值时用） |
| `--name FILE` | 指定保存到 `data/custom/` 的文件名 |
| `--no-build` | 只写文件，不重建 |
| `--strict` | 把警告也当错误 |

导入的内容落在 `data/custom/*.json`，是**叠加层**：重跑 `build_data.py` 不会丢，
想撤销就删掉对应文件再重建。字段逐条说明见 **[docs/录入条目指南.md](docs/录入条目指南.md)**。

`test` 字段直接抄游戏 `preparedfoods.lua` 里的判定式即可，例如
`names.honey and tags.meat and tags.meat > 1.5 and not tags.inedible` ——
脚本会原样编译执行，所以新料理的烹饪判定和游戏完全一致。

## 重建数据库

```bash
python tools/build_data.py                    # 重新生成 data/*.json（含 data/custom/ 合并）
python tools/build_recipes.py                 # 重新生成 data/recipes.json
python tools/build_wiki_links.py --refresh    # 重新解析中文 Wiki 链接（约 2 分钟，需联网）
python tools/selfcheck_recipes.py
```

内置数据（110 食材 / 80 料理）写在 `tools/build_data.py` 里，改对应的 `ing()` /
`dish(...)` 调用后重跑即可；数值常量（档位换算、堆叠上限、亲和倍率）都集中在文件顶部。
中文 Wiki 补了新页面时，重跑 `build_wiki_links.py` 即可让对应条目从「站内搜索」升级为直达页面。

## 已知边界

* 数据快照略早于最新补丁，2025 年后新增的少数条目（花瓣茶系列、八宝泥饼等）尚未收录。
* 未收录「香料（Spices）」系统：那是沃利便携研磨器的独立增益层，不在烹饪锅判定范围内。
* 不处理「沃利重复吃同一道菜收益递减」这类角色专属状态（只在角色备注里说明）。
* 推荐是基于规则的启发式打分，不是机器学习模型；排序理由会随结果一起输出，可自行判断。

## 参考

* 游戏脚本快照：<https://github.com/taichunmin/dont-starve-together-game-scripts>
* Don't Starve Wiki（wiki.gg）：<https://dontstarve.wiki.gg/>
* 需求文档：[软件设计要求.md](软件设计要求.md)
* 技术总结：[docs/技术总结.md](docs/技术总结.md)

## 许可

见 [LICENSE](LICENSE)。游戏数据版权归 Klei Entertainment 所有，本项目仅作学习与研究用途。
