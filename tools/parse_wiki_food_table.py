# -*- coding: utf-8 -*-
"""（可选）把 wiki.gg ``Food/Table`` 页面的 wikitext 解析成结构化 JSON。

这只是**构建期的数据核对工具**，用来把抓下来的 wiki 表格和游戏脚本里的数值
逐条对照，运行期完全用不到。需要先自行通过 MediaWiki API 取到页面内容：

    https://dontstarve.wiki.gg/api.php?action=parse&page=Food/Table&prop=wikitext&format=json&formatversion=2

用法::

    python tools/parse_wiki_food_table.py <保存下来的响应文件> [输出 json]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def parse(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    start = raw.find('{"parse"')
    if start < 0:
        raise SystemExit(f"{path} 看起来不是 MediaWiki parse API 的响应")
    payload = json.loads(raw[start:])
    text = payload["parse"]["wikitext"]

    out: list[dict] = []
    for row in text.split("\n|-"):
        m = re.search(r"\[\[(?:[^\]|]*\|)?([^\]|]+)\]\]", row)
        if not m:
            continue
        name = m.group(1).strip()
        if name.lower().endswith(".png"):
            continue

        def num(klass: str):
            mm = re.search(r'class="DSW%sBg"\s*\|\s*([+\-]?[0-9.]+)' % klass, row)
            return float(mm.group(1)) if mm else None

        lines = [ln.strip() for ln in row.split("\n")]
        perish = None
        idx = next((i for i, ln in enumerate(lines) if "DSWHealthBg" in ln), None)
        if idx is not None:
            for ln in lines[idx + 1 :]:
                cell = ln.lstrip("|").strip()
                if not cell:
                    continue
                if not cell.startswith("data-sort-value"):
                    mp = re.match(r"^([0-9.]+)\s*d?$", cell)
                    perish = float(mp.group(1)) if mp else None
                break

        out.append(
            {
                "name": name,
                "hunger": num("Hunger"),
                "sanity": num("Sanity"),
                "health": num("Health"),
                "perish_days": perish,
                "dlc": sorted(
                    set(
                        re.findall(
                            r"Pic24\|(Don't Starve Together icon|Reign of Giants icon"
                            r"|Shipwrecked icon|Hamlet icon)",
                            row,
                        )
                    )
                ),
            }
        )
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    rows = parse(Path(argv[1]))
    out = Path(argv[2]) if len(argv) > 2 else Path(argv[1]).with_suffix(".parsed.json")
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"解析 {len(rows)} 行 -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
