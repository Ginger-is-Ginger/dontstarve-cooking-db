# -*- coding: utf-8 -*-
"""静态检查：确认 app.js 里用到的每个 DOM id 都存在于 index.html，
以及 index.html 引用的静态文件确实存在。

用法：``python tools/check_web_wiring.py``
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    html = (WEB / "index.html").read_text(encoding="utf-8")
    js = (WEB / "app.js").read_text(encoding="utf-8")
    css = (WEB / "style.css").read_text(encoding="utf-8")

    html_ids = set(re.findall(r'\bid="([^"]+)"', html))
    # JS 里用模板字符串动态生成的元素也算存在
    js_created = set(re.findall(r'id="([A-Za-z0-9_-]+)"', js))
    available = html_ids | js_created
    js_ids = set(re.findall(r"""\$\(['"]#([A-Za-z0-9_-]+)['"]\)""", js))
    missing = sorted(js_ids - available)
    unused = sorted(html_ids - js_ids)

    print(f"html id 数量 = {len(html_ids)}（另有 {len(js_created)} 个由 JS 动态创建）")
    print(f"js  引用 id 数量 = {len(js_ids)}")
    print(f"js 引用了但页面上不存在（必须为空）: {missing}")
    print(f"html 里有但 js 没直接引用（可能仅供 CSS）: {unused}")

    # 静态资源
    for name in re.findall(r'(?:href|src)="/([^"]+)"', html):
        ok = (WEB / name).is_file()
        print(f"静态资源 {name}: {'存在' if ok else '缺失!'}")

    # CSS 类：js 里用到的 class 是否在 css 里有定义（只做提示）
    js_classes = set()
    for chunk in re.findall(r'class="([^"$`]+)"', js):
        for c in chunk.split():
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", c):
                js_classes.add(c)
    css_classes = set(re.findall(r"\.([A-Za-z][A-Za-z0-9_-]*)", css))
    orphan = sorted(js_classes - css_classes)
    print(f"js 用到但 css 未定义的 class（提示，可能由浏览器默认样式承接）: {orphan}")

    problems = []
    if missing:
        problems.append(f"缺失的 DOM id: {missing}")
    if not all((WEB / n).is_file() for n in re.findall(r'(?:href|src)="/([^"]+)"', html)):
        problems.append("有静态资源缺失")

    if problems:
        print("\n❌ " + "；".join(problems))
        return 1
    print("\n✅ 前端接线检查通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
