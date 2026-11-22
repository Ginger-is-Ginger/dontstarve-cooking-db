# -*- coding: utf-8 -*-
"""桌面界面冒烟测试：建窗口 → 跑一遍各页操作 → 关掉。

用法：``python tools/smoke_tk.py``
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dstfood.registry import load_registry  # noqa: E402
from dstfood.tkui import App  # noqa: E402


class _KeyEvent:
    """伪造成键盘事件，用来触发 SearchCombo 的筛选逻辑。"""

    def __init__(self, keysym: str = "x"):
        self.keysym = keysym


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    reg = load_registry()
    app = App(reg)
    app.update()
    print("窗口创建成功，字体：", app.family)

    # ---- 检索页 ---------------------------------------------------------
    app.search_var.set("肉丸")
    app.do_search()
    app.update()
    rows = app.search_tree.get_children()
    print(f"检索「肉丸」→ {len(rows)} 行，首行 {rows[0] if rows else '-'}")
    detail = app.detail_text.get("1.0", "end").strip()
    print("详情末尾：", detail.splitlines()[-1])
    print("Wiki 按钮状态：", app.wiki_btn["state"])

    # ---- 烹饪锅页 -------------------------------------------------------
    for combo, value in zip(app._cook_slots, ["肉", "肉", "肉", "肉"]):
        combo.set(value)
    app.do_cook()
    app.update()
    print("烹饪结果：", app.cook_text.get("1.0", "end").strip().splitlines()[0])

    # 搜索式下拉框：输入「蜂」应只剩名字里带蜂的候选
    slot = app._cook_slots[0]
    slot.set("蜂")
    slot._on_key(_KeyEvent())
    print(f"输入「蜂」后候选 {len(list(slot.combo['values']))} 项：{list(slot.combo['values'])[:5]}")
    slot.set("蜂蜜")
    print("resolve('蜂蜜') ->", slot.resolve())
    slot.set("honey")
    slot._on_key(_KeyEvent())
    print("按英文 honey 筛选：", list(slot.combo["values"])[:3])
    slot.set("蜂王")
    print("resolve('蜂王') ->", slot.resolve())

    # ---- 推荐页：点击即多选 ---------------------------------------------
    app.nb.select(2)
    app.update()
    app.rec_needs.select_labels(["回复生命", "回复理智"])
    app.rec_have.select_labels(["大肉", "蜂蜜"])
    print("需求已选：", app.rec_needs.selected_labels())
    print("食材已选：", app.rec_have.selected_labels())

    # 模拟再点一次同一项 → 应该取消
    idx = app.rec_needs.labels.index("回复理智")
    pos = app.rec_needs._visible.index(idx)
    bbox = app.rec_needs.listbox.bbox(pos)

    class _Click:
        y = bbox[1] + 2 if bbox else -1

    if bbox:
        app.rec_needs._on_click(_Click())
    print("再点「回复理智」后：", app.rec_needs.selected_labels())

    app.do_recommend()
    app.update()
    rec_lines = app.rec_text.get("1.0", "end").strip().splitlines()
    print("推荐结果前 4 行：")
    for line in rec_lines[:4]:
        print("   ", line)

    # 搜索式筛选：现有食材里筛「蜂」
    app.rec_have.filter_var.set("蜂")
    app.update()
    print("现有食材筛「蜂」→", list(app.rec_have.listbox.get(0, "end"))[:5])
    app.rec_have.filter_var.set("")

    # ---- 数据库页：搜索 + 两个筛选 --------------------------------------
    app.db_sort.current(1)
    app.load_database()
    total_all = len(app.db_tree.get_children())
    app.db_query.set("蜂蜜")
    app.update()
    total_q = len(app.db_tree.get_children())
    app.db_query.set("")
    app.db_diet.current(1)   # 素食可用
    app.load_database()
    total_veg = len(app.db_tree.get_children())
    app.db_diet.current(0)
    app.db_effect.current(1)  # 有特殊效果
    app.load_database()
    total_eff = len(app.db_tree.get_children())
    print(f"数据库：全部={total_all}  搜「蜂蜜」={total_q}  "
          f"素食可用={total_veg}  有特殊效果={total_eff}")
    print("计数行：", app.db_count.get())

    app.destroy()
    print("\n冒烟测试通过 ✅")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
