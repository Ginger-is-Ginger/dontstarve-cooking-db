# -*- coding: utf-8 -*-
"""桌面窗口界面（tkinter，Python 标准库自带）。

用法::

    python main.py gui

与浏览器版界面共用 :mod:`dstfood.service`，因此两者的判定与推荐结果完全一致。
如果你所在的环境没有图形界面，请用 ``python main.py web``。

界面里两个自定义控件解决了 ttk 原生控件的短板：

* :class:`SearchCombo` —— 可输入筛选的下拉框（原生 ttk.Combobox 只能滚动选，
  食材有一百多种时非常难找）。
* :class:`CheckList`  —— 点击即勾选/取消的多选列表（原生 Listbox 的
  ``extended`` 模式要按住 Ctrl 才能多选，几乎没人猜得到）。
"""

from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from tkinter import messagebox, ttk
from typing import Any, Callable, Sequence

from .registry import Registry, load_registry
from .service import Service

__all__ = ["run", "App", "SearchCombo", "CheckList"]

FONT_FAMILY = "Microsoft YaHei UI"
BG = "#17130f"
BG_2 = "#1f1a15"
FIELD = "#241d17"
FIELD_ACTIVE = "#2c241c"
LIST_BG = "#1c1713"
LIST_SEL = "#3a2c1a"
FG = "#ece3d6"
DIM = "#c0b1a0"
FAINT = "#9a8c7d"
ACCENT = "#d8a24a"
ACCENT_2 = "#f0c37a"


def _pick_family(root: tk.Misc) -> str:
    try:
        families = set(tkfont.families(root))
    except Exception:  # pragma: no cover
        return "TkDefaultFont"
    for name in (FONT_FAMILY, "Microsoft YaHei", "PingFang SC",
                 "Noto Sans CJK SC", "SimHei", "WenQuanYi Micro Hei"):
        if name in families:
            return name
    return "TkDefaultFont"


# ---------------------------------------------------------------------------
# 自定义控件
# ---------------------------------------------------------------------------

class SearchCombo(ttk.Frame):
    """可就地输入筛选的下拉框。

    下拉列表里放的是中文名，输入中文/英文/id 都能筛出来；
    ``resolve()`` 会把输入内容规范成某个具体选项。
    """

    NAV_KEYS = {"Up", "Down", "Return", "Escape", "Tab",
                "Left", "Right", "Home", "End", "Prior", "Next"}

    def __init__(self, master: tk.Misc, *, values: Sequence[str],
                 haystacks: Sequence[str] | None = None,
                 width: int = 16, font_family: str | None = None):
        super().__init__(master)
        self.values = list(values)
        self.haystacks = (
            [h.lower() for h in haystacks] if haystacks
            else [v.lower() for v in self.values]
        )
        self.var = tk.StringVar()
        self.combo = ttk.Combobox(self, textvariable=self.var,
                                  values=self.values, width=width)
        if font_family:
            self.combo.configure(font=(font_family, 10))
        self.combo.grid(row=0, column=0, sticky="ew")
        self.columnconfigure(0, weight=1)
        self.combo.bind("<KeyRelease>", self._on_key)
        self.combo.bind("<<ComboboxSelected>>", lambda _e: self._reset_values())
        self.combo.bind("<Return>", lambda _e: self.resolve())

    # -- 行为 --------------------------------------------------------------
    def _reset_values(self) -> None:
        self.combo["values"] = self.values

    def _on_key(self, event: Any) -> None:
        if event.keysym in self.NAV_KEYS:
            return
        typed = self.var.get().strip().lower()
        if not typed:
            self._reset_values()
            return
        hits = [v for v, h in zip(self.values, self.haystacks) if typed in h]
        self.combo["values"] = hits or self.values

    def resolve(self) -> str:
        """把输入内容规范成具体选项（支持打了一半的名字、英文名）。"""
        text = self.var.get().strip()
        if not text or text in self.values:
            return text
        lowered = text.lower()
        hits = [v for v, h in zip(self.values, self.haystacks)
                if h.startswith(lowered) or lowered in h]
        if len(hits) == 1:
            self.var.set(hits[0])
            return hits[0]
        return text

    def get(self) -> str:
        return self.var.get().strip()

    def set(self, value: str) -> None:  # noqa: A003 - 与 tk 的命名习惯一致
        self.var.set(value)

    def clear(self) -> None:
        self.var.set("")


class CheckList(ttk.Frame):
    """点击即勾选的多选列表（可带搜索框）。

    ``items`` 是内部值（如实体 id），``labels`` 是显示文本，
    ``haystacks`` 用于搜索匹配（可以比显示文本更丰富）。
    """

    def __init__(self, master: tk.Misc, *, items: Sequence[str],
                 labels: Sequence[str], haystacks: Sequence[str] | None = None,
                 height: int = 8, searchable: bool = False,
                 font_family: str = "TkDefaultFont"):
        super().__init__(master)
        self.items = list(items)
        self.labels = list(labels)
        self.haystacks = (
            [h.lower() for h in haystacks] if haystacks
            else [s.lower() for s in self.labels]
        )
        self._selected: set[int] = set()
        self._visible: list[int] = list(range(len(self.items)))

        row = 0
        self.filter_var = tk.StringVar()
        if searchable:
            box = ttk.Frame(self)
            box.grid(row=0, column=0, sticky="ew", pady=(0, 4))
            box.columnconfigure(0, weight=1)
            self.filter_entry = ttk.Entry(box, textvariable=self.filter_var)
            self.filter_entry.grid(row=0, column=0, sticky="ew")
            ttk.Label(box, text="筛选", style="Dim.TLabel").grid(
                row=0, column=1, padx=(6, 0))
            self.filter_var.trace_add("write", lambda *_: self._apply_filter())
            row = 1

        body = ttk.Frame(self)
        body.grid(row=row, column=0, sticky="nsew")
        self.rowconfigure(row, weight=1)
        self.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        # 列表框统一走「暗色底 + 浅色字」，避免出现浅底白字看不见内容
        self.listbox = tk.Listbox(
            body, selectmode="multiple", height=height, width=14, exportselection=False,
            bg=LIST_BG, fg=FG, selectbackground=LIST_SEL, selectforeground=ACCENT_2,
            highlightthickness=1, highlightbackground=FIELD_ACTIVE,
            highlightcolor=ACCENT, borderwidth=0, activestyle="none",
            font=(font_family, 10),
        )
        vsb = ttk.Scrollbar(body, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=vsb.set)
        self.listbox.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self.listbox.bind("<Button-1>", self._on_click)
        self.listbox.bind("<B1-Motion>", lambda _e: "break")
        self._refresh()

    # -- 内部 --------------------------------------------------------------
    def _refresh(self) -> None:
        self.listbox.delete(0, "end")
        for idx in self._visible:
            self.listbox.insert("end", self.labels[idx])
        self._apply_selection()

    def _apply_selection(self) -> None:
        self.listbox.selection_clear(0, "end")
        for pos, idx in enumerate(self._visible):
            if idx in self._selected:
                self.listbox.selection_set(pos)

    def _on_click(self, event: Any) -> str:
        pos = self.listbox.nearest(event.y)
        if pos < 0 or pos >= len(self._visible):
            return "break"
        if not self.listbox.bbox(pos):
            return "break"
        idx = self._visible[pos]
        if idx in self._selected:
            self._selected.discard(idx)
        else:
            self._selected.add(idx)
        self._apply_selection()
        return "break"          # 阻止 Listbox 自带的单选行为

    def _apply_filter(self) -> None:
        needle = self.filter_var.get().strip().lower()
        if needle:
            self._visible = [i for i, h in enumerate(self.haystacks) if needle in h]
        else:
            self._visible = list(range(len(self.items)))
        self._refresh()

    # -- 对外 --------------------------------------------------------------
    def selected_items(self) -> list[str]:
        return [self.items[i] for i in sorted(self._selected)]

    def selected_labels(self) -> list[str]:
        return [self.labels[i] for i in sorted(self._selected)]

    def select_labels(self, labels: Sequence[str]) -> None:
        wanted = set(labels)
        self._selected = {i for i, label in enumerate(self.labels) if label in wanted}
        self._apply_selection()

    def clear(self) -> None:
        self._selected.clear()
        self._apply_selection()


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------

class App(tk.Tk):
    """主窗口。"""

    def __init__(self, registry: Registry | None = None):
        super().__init__()
        self.service = Service(registry or load_registry())
        self.reg = self.service.reg
        self.family = _pick_family(self)
        self._current_wiki: dict[str, str] | None = None
        self._meta = self.service.meta()
        self._build_window()
        self._build_style()
        self._build_header()
        self._build_body()

    # -- 外观 --------------------------------------------------------------
    def _build_window(self) -> None:
        self.title("饥荒：联机版 · 食谱管理工具")
        self.geometry("1280x820")
        self.minsize(1000, 640)
        self.configure(bg=BG)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

    def _build_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:  # pragma: no cover
            pass
        base = (self.family, 10)
        style.configure(".", font=base, background=BG, foreground=FG)
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=FG)
        style.configure("Dim.TLabel", background=BG, foreground=FAINT)
        style.configure("Title.TLabel", background=BG, foreground=ACCENT,
                        font=(self.family, 15, "bold"))
        style.configure("TButton", font=base, padding=(10, 5))
        style.map("TButton",
                  background=[("active", FIELD_ACTIVE)],
                  foreground=[("active", ACCENT)])
        style.configure("Accent.TButton", background=ACCENT, foreground="#241a0b",
                        font=(self.family, 10, "bold"))
        style.map("Accent.TButton", background=[("active", ACCENT_2)])
        style.configure("TCheckbutton", background=BG, foreground=DIM,
                        font=(self.family, 10))
        style.map("TCheckbutton", background=[("active", BG)],
                  foreground=[("active", ACCENT)])
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", font=base, padding=(16, 7),
                        background=BG_2, foreground=DIM)
        style.map("TNotebook.Tab",
                  background=[("selected", FIELD_ACTIVE)],
                  foreground=[("selected", ACCENT)])
        style.configure("Treeview", background=LIST_BG, fieldbackground=LIST_BG,
                        foreground=FG, rowheight=25, borderwidth=0)
        style.configure("Treeview.Heading", background=FIELD, foreground=DIM,
                        font=(self.family, 10, "bold"))
        style.map("Treeview", background=[("selected", LIST_SEL)],
                  foreground=[("selected", ACCENT_2)])
        style.configure("TLabelframe", background=BG, foreground=FAINT,
                        bordercolor=FIELD_ACTIVE)
        style.configure("TLabelframe.Label", background=BG, foreground=FAINT)

        # ---- 输入框 / 下拉框：必须把 readonly（下拉框常态）状态也映射掉，
        #      否则 ttk 会用系统默认的浅底色，配浅色文字就成了"看不见内容的框"
        style.configure("TEntry", fieldbackground=FIELD, foreground=FG,
                        insertcolor=FG, bordercolor=FIELD_ACTIVE,
                        lightcolor=FIELD, darkcolor=FIELD)
        style.map("TEntry",
                  fieldbackground=[("readonly", FIELD), ("disabled", BG_2)],
                  foreground=[("disabled", FAINT)],
                  bordercolor=[("focus", ACCENT)])

        style.configure("TCombobox", font=base,
                        fieldbackground=FIELD, background=FIELD,
                        foreground=FG, arrowcolor=FG,
                        selectbackground=FIELD, selectforeground=FG,
                        bordercolor=FIELD_ACTIVE, lightcolor=FIELD,
                        darkcolor=FIELD, padding=(4, 3))
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", FIELD), ("disabled", BG_2)],
            foreground=[("readonly", FG), ("disabled", FAINT)],
            background=[("readonly", FIELD), ("active", FIELD_ACTIVE),
                        ("disabled", BG_2)],
            arrowcolor=[("readonly", FG), ("active", ACCENT_2)],
            selectbackground=[("readonly", FIELD)],
            selectforeground=[("readonly", FG)],
            bordercolor=[("focus", ACCENT), ("active", ACCENT)],
        )
        # 下拉展开后的列表框不受 ttk.Style 控制，只能走 option 数据库
        self.option_add("*TCombobox*Listbox.background", LIST_BG)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", LIST_SEL)
        self.option_add("*TCombobox*Listbox.selectForeground", ACCENT_2)
        self.option_add("*TCombobox*Listbox.font", base)

    def _build_header(self) -> None:
        bar = ttk.Frame(self, padding=(16, 10, 16, 6))
        bar.grid(row=0, column=0, sticky="ew")
        bar.columnconfigure(1, weight=1)
        ttk.Label(bar, text="🍲 食谱管理工具", style="Title.TLabel").grid(
            row=0, column=0, sticky="w")
        counts = self.service.counts()
        ttk.Label(
            bar,
            text=(f"饥荒：联机版 · {counts['ingredients']} 食材 · {counts['dishes']} 料理 · "
                  f"{counts['characters']} 角色 · 数据与游戏脚本一致"),
            style="Dim.TLabel",
        ).grid(row=0, column=1, sticky="w", padx=16)

    def _build_body(self) -> None:
        self.nb = ttk.Notebook(self)
        self.nb.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self._cook_items = self.service.ingredients()
        self._cook_labels = [x["name_zh"] for x in self._cook_items]
        self._cook_hay = [f"{x['name_zh']} {x['name_en']} {x['id']}".lower()
                          for x in self._cook_items]
        self._build_tab_search()
        self._build_tab_cook()
        self._build_tab_recommend()
        self._build_tab_database()

    # ==================================================================== 检索
    def _build_tab_search(self) -> None:
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="检索")
        tab.columnconfigure(0, weight=3)
        tab.columnconfigure(1, weight=2)
        tab.rowconfigure(1, weight=1)

        top = ttk.Frame(tab)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        top.columnconfigure(0, weight=1)
        self.search_var = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.search_var)
        entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        entry.bind("<Return>", lambda _e: self.do_search())
        self.search_kind = ttk.Combobox(
            top, values=["全部", "仅料理", "仅食材"], state="readonly", width=9)
        self.search_kind.current(0)
        self.search_kind.grid(row=0, column=1, padx=(0, 8))
        self.wiki_btn = ttk.Button(top, text="打开 Wiki ↗", command=self.open_wiki,
                                   state="disabled")
        self.wiki_btn.grid(row=0, column=2, padx=(0, 8))
        ttk.Button(top, text="检索", style="Accent.TButton",
                   command=self.do_search).grid(row=0, column=3)

        self.search_tree = self._make_tree(
            tab,
            columns=("名称", "英文", "类别", "饱食/理智/生命", "保质期"),
            widths=(120, 150, 60, 130, 90),
        )
        self.search_tree.master.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        self.search_tree.bind("<<TreeviewSelect>>", self._on_search_select)

        detail_frame = ttk.Labelframe(tab, text="详细信息")
        detail_frame.grid(row=1, column=1, sticky="nsew")
        detail_frame.rowconfigure(0, weight=1)
        detail_frame.columnconfigure(0, weight=1)
        self.detail_text = self._make_text(detail_frame)
        self.detail_text.master.grid(row=0, column=0, sticky="nsew")

        self.search_hint = tk.StringVar(
            value="输入中文名 / 英文名 / 代码 id / 别名，回车检索（例如：肉丸、dragonpie）")
        ttk.Label(tab, textvariable=self.search_hint, style="Dim.TLabel").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))

    def do_search(self) -> None:
        query = self.search_var.get().strip()
        tree = self.search_tree
        tree.delete(*tree.get_children())
        if not query:
            return
        kind = {0: None, 1: "dish", 2: "ingredient"}[self.search_kind.current()]
        data = self.service.search(query, kind=kind, limit=60)
        if data["need"]:
            self.search_hint.set(
                f"「{data['need']['name_zh']}」是一个需求而不是具体食物 —— "
                f"请到「推荐」页按这个需求筛选")
        else:
            self.search_hint.set(f"共 {len(data['hits'])} 条结果")
        for hit in data["hits"]:
            s = hit["stats"]
            tree.insert("", "end", iid=hit["id"], values=(
                hit["name_zh"], hit["name_en"], hit["kind_zh"],
                f"{s['hunger']:g} / {s['sanity_text']} / {s['health_text']}",
                hit["perish_text"],
            ))
        if data["hits"]:
            first = data["hits"][0]["id"]
            tree.selection_set(first)
            self.show_detail(first)

    def _on_search_select(self, _event: Any) -> None:
        sel = self.search_tree.selection()
        if sel:
            self.show_detail(sel[0])

    # --------------------------------------------------------------- 详情
    def show_detail(self, entity_id: str) -> None:
        data = self.service.detail(entity_id)
        if not data:
            self._set_text(self.detail_text, f"没有找到 {entity_id}")
            return
        lines: list[str] = []
        lines.append(f"{data['name_zh']}（{data['name_en']}）")
        lines.append(f"代码 id：{data['id']}")
        lines.append("")
        lines.append(f"类别：{data['kind_zh']}　　食物类型：{data['food_type_zh']}"
                     + (f" + {data['secondary_food_type']}"
                        if data["secondary_food_type"] else ""))
        if data["ingredient_category"]:
            lines.append(f"食材分类：{data['ingredient_category']}")
        if data["cook_tool"]:
            if data["kind"] == "dish":
                lines.append(f"烹饪工具：{data['cook_tool']}　"
                             f"{data['cook_time_seconds']} 秒　优先级 {data['priority']}")
            else:
                lines.append(f"加热方式：{data['cook_tool']}（可烤成另一种食物）")
        lines.append(f"食用类型：{data['edible_type']}")
        s = data["stats"]
        lines.append(f"三围：饱食 {s['hunger']:g}　理智 {s['sanity_text']}　"
                     f"生命 {s['health_text']}")
        lines.append(f"保质期：{data['perish_text']}　　堆叠上限：{data['stack_limit']} 个/格")
        if data["cook_values"]:
            text = "，".join(f"{x['tag']} {x['value']:g}" for x in data["cook_values"])
            lines.append(f"烹饪食物值：{text}")
        elif data["kind"] == "dish":
            lines.append("烹饪食物值：—（料理是产物，不能再入锅）")
        else:
            lines.append("烹饪食物值：无（不参与锅配方）")
        if data["obtain"]:
            lines.append(f"获取方式：{data['obtain']}")
        if data["recipe_hint"]:
            lines.append(f"配方速记：{data['recipe_hint']}")
        if data.get("requirements"):
            lines.append("配方需求：" + "、".join(data["requirements"]))
        if data["test"]:
            lines.append("")
            lines.append("配方判定式（游戏原始 Lua）：")
            lines.append("  " + data["test"])
        if data["special_effects"]:
            lines.append("")
            lines.append("特殊食用效果：")
            for eff in data["special_effects"]:
                lines.append(f"  · {eff}")
        if data["favorite_of"]:
            lines.append("")
            lines.append("是谁的最喜欢的食物：")
            for fav in data["favorite_of"]:
                lines.append(f"  ★ {fav['name_zh']}：饱食 ×{fav['multiplier']:g}"
                             f"（额外 +{fav['bonus_hunger']}）")
        if data["recipes"]:
            lines.append("")
            lines.append("示例配方（4 格）：")
            for i, combo in enumerate(data["recipes"], 1):
                lines.append(f"  {i}. {combo['text']}")
        if data["notes"]:
            lines.append("")
            lines.append(f"备注：{data['notes']}")
        lines.append("")
        lines.append(f"数据来源：{data['data_source'] or 'scripts'}")
        self._current_wiki = data.get("wiki")
        if self._current_wiki and self._current_wiki.get("url"):
            tag = ("（该 wiki 暂无独立条目，为站内搜索）"
                   if self._current_wiki["kind"] != "page" else "")
            lines.append(f"中文 Wiki：{self._current_wiki['url']}{tag}")
            self.wiki_btn.configure(state="normal")
        else:
            lines.append("中文 Wiki：未找到对应页面")
            self.wiki_btn.configure(state="disabled")
        self._set_text(self.detail_text, "\n".join(lines))

    def open_wiki(self) -> None:
        if not self._current_wiki or not self._current_wiki.get("url"):
            messagebox.showinfo("提示", "当前没有可打开的 Wiki 链接")
            return
        webbrowser.open(self._current_wiki["url"])

    # ================================================================== 烹饪锅
    def _build_tab_cook(self) -> None:
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="烹饪锅")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(4, weight=1)

        ttk.Label(
            tab,
            text="按游戏原始规则判定：4 个食材的食物值求和 → 逐条跑配方条件 → 取优先级最高的一组。"
                 "　食材框可以直接打字筛选（中文 / 英文 / id 都行）。",
            style="Dim.TLabel", wraplength=1100, justify="left",
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        grid = ttk.Frame(tab)
        grid.grid(row=1, column=0, sticky="ew")
        self._cook_slots: list[SearchCombo] = []
        for i in range(4):
            grid.columnconfigure(i, weight=1)
            box = ttk.Labelframe(grid, text=f"第 {i + 1} 格", padding=6)
            box.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
            combo = SearchCombo(box, values=self._cook_labels,
                                haystacks=self._cook_hay, width=16,
                                font_family=self.family)
            combo.pack(fill="x")
            self._cook_slots.append(combo)

        actions = ttk.Frame(tab)
        actions.grid(row=3, column=0, sticky="w", pady=8)
        self.cook_portable = tk.BooleanVar(value=False)
        ttk.Checkbutton(actions, text="便携烹饪锅（含沃利专属配方）",
                        variable=self.cook_portable).pack(side="left", padx=(0, 12))
        ttk.Button(actions, text="开始烹饪", style="Accent.TButton",
                   command=self.do_cook).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="清空", command=self.clear_cook).pack(side="left")

        self.cook_text = self._make_text(tab)
        self.cook_text.master.grid(row=4, column=0, sticky="nsew")

    def clear_cook(self) -> None:
        for combo in self._cook_slots:
            combo.clear()
        self._set_text(self.cook_text, "")

    def do_cook(self) -> None:
        picked = [combo.resolve() for combo in self._cook_slots if combo.get()]
        if not picked:
            messagebox.showinfo("提示", "先往锅里放点食材")
            return
        data = self.service.cook(picked, portable=self.cook_portable.get())
        lines: list[str] = []
        lines.append("食材：" + " + ".join(i["name_zh"] for i in data["ingredients"]))
        if data["empty_slots"]:
            lines.append(f"（还空着 {data['empty_slots']} 格，结果可能与游戏不同）")
        if data["unknown"]:
            lines.append("无法识别：" + "、".join(data["unknown"]))
        lines.append("")
        if data["tags"]:
            lines.append("食物值合计：" + "，".join(
                f"{t['tag']} {t['value']:g}" for t in data["tags"]))
        else:
            lines.append("食物值合计：无")
        lines.append("")
        if not data["candidates"]:
            lines.append("没有任何配方成立。")
        elif data["is_tie"]:
            lines.append(f"优先级并列（{data['candidates'][0]['name_zh']} 等）：")
            for c in data["candidates"]:
                lines.append(f"  · {c['name_zh']}（{c['name_en']}）")
            lines.append("游戏里会从中等概率随机取一个。")
        else:
            c = data["candidates"][0]
            s = c["stats"]
            lines.append(f"产物：{c['name_zh']}（{c['name_en']}）")
            lines.append(f"  饱食 {s['hunger']:g}　理智 {s['sanity_text']}　"
                         f"生命 {s['health_text']}　保质 {c['perish_text']}")
        self._set_text(self.cook_text, "\n".join(lines))

    # =================================================================== 推荐
    def _build_tab_recommend(self) -> None:
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="推荐")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(3, weight=1)

        top = ttk.Frame(tab)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(top, text="角色：").pack(side="left")
        chars = ["（不指定）"] + [
            f"{c.name_zh}（{c.name_en}）" for c in self.reg.characters.values()
        ]
        self.rec_char = ttk.Combobox(top, values=chars, state="readonly", width=18)
        self.rec_char.current(0)
        self.rec_char.pack(side="left", padx=(0, 16))
        ttk.Label(top, text="结果数量：").pack(side="left")
        self.rec_top = ttk.Combobox(top, values=["8", "12", "20", "40"],
                                    state="readonly", width=5)
        self.rec_top.current(1)
        self.rec_top.pack(side="left", padx=(0, 16))
        ttk.Button(top, text="生成推荐", style="Accent.TButton",
                   command=self.do_recommend).pack(side="left")

        ttk.Label(
            tab,
            text="列表里点一下是选中、再点一下取消，可以多选；两个列表都能打字筛选。",
            style="Dim.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(0, 6))

        pick = ttk.Frame(tab)
        pick.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        pick.columnconfigure(0, weight=1)
        pick.columnconfigure(2, weight=1)
        pick.rowconfigure(0, weight=1)

        need_box = ttk.Labelframe(pick, text="功能需求（可多选，留空表示不限制）", padding=6)
        need_box.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        need_box.rowconfigure(0, weight=1)
        need_box.columnconfigure(0, weight=1)
        need_items = list(self.reg.needs.values())
        self.rec_needs = CheckList(
            need_box,
            items=[n.id for n in need_items],
            labels=[n.name_zh for n in need_items],
            haystacks=[" ".join([n.name_zh, n.id] + list(n.raw.get("aliases") or ()))
                       for n in need_items],
            height=8, searchable=True, font_family=self.family,
        )
        self.rec_needs.grid(row=0, column=0, sticky="nsew")

        mid = ttk.Frame(pick)
        mid.grid(row=0, column=1, sticky="ns", padx=4)
        ttk.Button(mid, text="需求全清", command=self.rec_needs.clear).pack(pady=2)
        ttk.Button(mid, text="食材全清",
                   command=lambda: self.rec_have.clear()).pack(pady=2)

        have_box = ttk.Labelframe(pick, text="现有食材（可多选，只影响排序）", padding=6)
        have_box.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        have_box.rowconfigure(0, weight=1)
        have_box.columnconfigure(0, weight=1)
        self.rec_have = CheckList(
            have_box,
            items=[x["id"] for x in self._cook_items],
            labels=[x["name_zh"] for x in self._cook_items],
            haystacks=self._cook_hay,
            height=8, searchable=True, font_family=self.family,
        )
        self.rec_have.grid(row=0, column=0, sticky="nsew")

        self.rec_text = self._make_text(tab)
        self.rec_text.master.grid(row=3, column=0, sticky="nsew")

    def do_recommend(self) -> None:
        char_index = self.rec_char.current()
        character = None
        if char_index > 0:
            character = list(self.reg.characters.values())[char_index - 1].id
        data = self.service.recommend(
            character=character,
            needs=self.rec_needs.selected_items(),
            have=self.rec_have.selected_items(),
            top=int(self.rec_top.get() or 12),
        )
        lines: list[str] = []
        head = []
        if data["character"]:
            head.append(f"角色：{data['character']['name_zh']}")
        if data["needs"]:
            head.append("需求：" + "、".join(n["name_zh"] for n in data["needs"]))
        if data["have"]:
            head.append("现有食材：" + "、".join(h["name_zh"] for h in data["have"]))
        lines.append("　|　".join(head) if head else "未指定条件，按综合收益排序")
        lines.append("")
        if not data["results"]:
            lines.append("没有符合条件的推荐。")
        for i, r in enumerate(data["results"], 1):
            e = r["entity"]
            s = e["stats"]
            lines.append(f"{i:>2}. {e['name_zh']}（{e['name_en']}）"
                         f"〔{e['kind_zh']}〕评分 {r['score']:.3f}")
            lines.append(f"    饱食 {s['hunger']:g}　理智 {s['sanity_text']}　"
                         f"生命 {s['health_text']}　保质 {e['perish_text']}")
            for reason in r["reasons"]:
                lines.append(f"    · {reason}")
            if r["recipe"]:
                lines.append(f"    · 示例配方：{r['recipe']['text']}")
            lines.append("")
        self._set_text(self.rec_text, "\n".join(lines))

    # ================================================================== 数据库
    def _build_tab_database(self) -> None:
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="数据库")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)

        search_row = ttk.Frame(tab)
        search_row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        search_row.columnconfigure(1, weight=1)
        ttk.Label(search_row, text="搜索：").grid(row=0, column=0, sticky="w")
        self.db_query = tk.StringVar()
        db_entry = ttk.Entry(search_row, textvariable=self.db_query)
        db_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        db_entry.bind("<Return>", lambda _e: self.load_database())
        self.db_query.trace_add("write", lambda *_: self.load_database())
        ttk.Button(search_row, text="清空",
                   command=lambda: self.db_query.set("")).grid(row=0, column=2)

        bar = ttk.Frame(tab)
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(bar, text="类别：").pack(side="left")
        self.db_kind = ttk.Combobox(bar, values=["全部", "仅料理", "仅食材"],
                                    state="readonly", width=9)
        self.db_kind.current(0)
        self.db_kind.pack(side="left", padx=(0, 12))
        ttk.Label(bar, text="饮食：").pack(side="left")
        self.db_diet = ttk.Combobox(
            bar, values=[n for _i, n in self._diet_filters()],
            state="readonly", width=10)
        self.db_diet.current(0)
        self.db_diet.pack(side="left", padx=(0, 12))
        ttk.Label(bar, text="特殊效果：").pack(side="left")
        self.db_effect = ttk.Combobox(
            bar, values=[n for _i, n in self._effect_filters()],
            state="readonly", width=12)
        self.db_effect.current(0)
        self.db_effect.pack(side="left", padx=(0, 12))
        ttk.Label(bar, text="排序：").pack(side="left")
        self.db_sort = ttk.Combobox(
            bar, values=["按名称", "按饱食度", "按生命回复", "按理智回复", "按保质期"],
            state="readonly", width=12)
        self.db_sort.current(0)
        self.db_sort.pack(side="left")
        for combo in (self.db_kind, self.db_diet, self.db_effect, self.db_sort):
            combo.bind("<<ComboboxSelected>>", lambda _e: self.load_database())

        columns = ("名称", "英文", "id", "类别", "食物类型",
                   "饱食", "理智", "生命", "保质期", "堆叠")
        self.db_tree = self._make_tree(
            tab, columns=columns,
            widths=(120, 150, 140, 55, 80, 70, 65, 65, 90, 55))
        self.db_tree.master.grid(row=2, column=0, sticky="nsew")
        self.db_tree.bind("<<TreeviewSelect>>", self._on_db_select)
        self.db_count = tk.StringVar()
        ttk.Label(tab, textvariable=self.db_count, style="Dim.TLabel").grid(
            row=3, column=0, sticky="w", pady=(6, 0))
        self.load_database()

    def _diet_filters(self) -> list[tuple[str, str]]:
        return [(x["id"], x["name_zh"]) for x in self._meta["diet_filters"]]

    def _effect_filters(self) -> list[tuple[str, str]]:
        return [(x["id"], x["name_zh"]) for x in self._meta["effect_filters"]]

    def load_database(self) -> None:
        kind = {0: None, 1: "dish", 2: "ingredient"}[self.db_kind.current()]
        diet = self._diet_filters()[self.db_diet.current()][0]
        effect = self._effect_filters()[self.db_effect.current()][0]
        sort = {0: "name", 1: "hunger", 2: "health", 3: "sanity", 4: "perish"}[
            self.db_sort.current()]
        data = self.service.browse(
            kind=kind, sort=sort, query=self.db_query.get().strip(),
            diet=diet, effect=effect, limit=400,
        )
        tree = self.db_tree
        tree.delete(*tree.get_children())
        for c in data["items"]:
            s = c["stats"]
            tree.insert("", "end", iid=c["id"], values=(
                c["name_zh"], c["name_en"], c["id"], c["kind_zh"],
                c["food_type_zh"] or "",
                f"{s['hunger']:g}", s["sanity_text"], s["health_text"],
                c["perish_text"], c["stack_limit"],
            ))
        self.db_count.set(f"共 {data['total']} 条（最多显示 400 条），点击任意一行查看详情。")

    def _on_db_select(self, _event: Any) -> None:
        sel = self.db_tree.selection()
        if sel:
            self.show_detail(sel[0])
            self.nb.select(0)
            self.search_var.set(self.db_tree.set(sel[0], "名称"))

    # -- 通用控件 ----------------------------------------------------------
    def _make_tree(self, parent: tk.Misc, *, columns: tuple, widths: tuple) -> ttk.Treeview:
        frame = ttk.Frame(parent)
        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
        for col, width in zip(columns, widths):
            tree.heading(col, text=col)
            tree.column(col, width=width, anchor="w",
                        stretch=(col in ("名称", "英文")))
        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return tree

    def _make_text(self, parent: tk.Misc) -> tk.Text:
        frame = ttk.Frame(parent)
        text = tk.Text(
            frame, wrap="word", bg=LIST_BG, fg=FG, insertbackground=FG,
            width=40, height=12,
            relief="flat", borderwidth=0, padx=12, pady=10,
            font=(self.family, 10), spacing1=1, spacing3=1,
        )
        vsb = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=vsb.set, state="disabled")
        text.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return text

    @staticmethod
    def _set_text(widget: tk.Text, content: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")


def run(registry: Registry | None = None) -> int:
    """启动桌面窗口；tkinter 不可用或环境无显示时返回 1。"""
    try:
        app = App(registry)
    except Exception as exc:  # pragma: no cover - 无显示环境
        print(f"无法创建窗口：{exc}", file=sys.stderr)
        print("如果这是无图形界面的环境，请改用：python main.py web", file=sys.stderr)
        return 1
    app.mainloop()
    return 0
