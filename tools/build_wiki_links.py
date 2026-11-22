# -*- coding: utf-8 -*-
"""构建期工具：为每个实体解析「中文 Wiki」页面标题，写出 ``data/wiki_links.json``。

为什么需要单独一步
------------------
数据库里只有英文名/代码 id，而中文 Wiki 的页面标题是中文（例如 ``Meatballs`` →
``肉丸``）。本脚本通过 wiki.gg 中文站的 MediaWiki API 批量解析：

1. 先用**英文名**查（中文站为大量条目建了英文重定向，``redirects=1`` 会自动跟到中文页）；
2. 剩下的用**中文名**查；
3. 再剩下的用中文站搜索，取第一条标题与中文名足够相似的结果；
4. 都失败的条目不写链接（界面会退回"在 Wiki 中搜索"）。

运行::

    python tools/build_wiki_links.py            # 使用缓存，只补查缺失项
    python tools/build_wiki_links.py --refresh   # 忽略缓存全部重查

产物 ``data/wiki_links.json`` 是纯数据，运行期不需要联网。
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "wiki_links.json"

API = "https://dontstarve.wiki.gg/zh/api.php"
HOST = "https://dontstarve.wiki.gg/zh"
BATCH = 40
UA = "dst-food-tool/1.0 (build script; contact: local)"


def _get(params: dict) -> dict:
    query = urllib.parse.urlencode(params)
    req = urllib.request.Request(
        f"{API}?{query}", headers={"User-Agent": UA, "Accept": "application/json"}
    )
    last: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # 网络抖动时重试
            last = exc
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"请求失败：{query}（{last}）")


def _resolve_titles(titles: list[str]) -> dict[str, str | None]:
    """批量查标题，返回 {输入标题: 最终存在的页标题 或 None}。"""
    out: dict[str, str | None] = {}
    for start in range(0, len(titles), BATCH):
        chunk = titles[start : start + BATCH]
        data = _get(
            {
                "action": "query",
                "titles": "|".join(chunk),
                "redirects": "1",
                "format": "json",
                "formatversion": "2",
            }
        )
        query = data.get("query", {})
        normalized = {x["from"]: x["to"] for x in query.get("normalized", [])}
        redirects = {x["from"]: x["to"] for x in query.get("redirects", [])}
        pages = {p["title"]: p for p in query.get("pages", [])}

        for title in chunk:
            cur = normalized.get(title, title)
            seen = set()
            while cur in redirects and cur not in seen:
                seen.add(cur)
                cur = redirects[cur]
            page = pages.get(cur)
            out[title] = None if (page is None or page.get("missing")) else page["title"]
        time.sleep(0.25)
    return out


def _search(name: str) -> str | None:
    data = _get(
        {
            "action": "query",
            "list": "search",
            "srsearch": name,
            "srlimit": "3",
            "format": "json",
            "formatversion": "2",
        }
    )
    hits = data.get("query", {}).get("search", [])
    if not hits:
        return None
    best = hits[0]["title"]
    # 严格要求标题与查询高度接近，宁可没有链接也不要链到不相干的页面
    ratio = difflib.SequenceMatcher(None, name, best).ratio()
    return best if ratio >= 0.8 else None


def _all_titles() -> list[str]:
    """抓取中文站主命名空间的全部页面标题，用于本地模糊匹配。"""
    titles: list[str] = []
    cont: str | None = None
    while True:
        params = {
            "action": "query",
            "list": "allpages",
            "aplimit": "500",
            "apnamespace": "0",
            "format": "json",
            "formatversion": "2",
        }
        if cont:
            params["apcontinue"] = cont
        data = _get(params)
        titles.extend(p["title"] for p in data.get("query", {}).get("allpages", []))
        cont = data.get("continue", {}).get("apcontinue")
        if not cont:
            break
        time.sleep(0.2)
    return titles


def _best_matches(name: str, titles: list[str], top: int = 3) -> list[tuple[float, str]]:
    """在全部页面标题里找最接近的几个（difflib 比率）。"""
    scored = []
    for title in titles:
        ratio = difflib.SequenceMatcher(None, name, title).ratio()
        if ratio >= 0.6:
            scored.append((ratio, title))
    scored.sort(reverse=True)
    return scored[:top]


def _match_from_all(name: str, titles: list[str]) -> str | None:
    """从全部标题里挑一个足够可信的匹配。

    只接受**完全同名**或相似度 ≥0.9 的标题。早期版本允许"一个是另一个的子串"
    这类规则，结果把「蝙蝠鼻子」链到了「蝙蝠」——宁可没有链接也不要错。
    """
    key = name.strip()
    for title in titles:
        if title == key:
            return title
    best = _best_matches(key, titles, top=1)
    if best and best[0][0] >= 0.9:
        return best[0][1]
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="解析中文 Wiki 页面标题")
    parser.add_argument("--refresh", action="store_true", help="忽略缓存重新解析")
    parser.add_argument("--debug", action="store_true", help="打印未命中条目的候选标题")
    args = parser.parse_args(argv)
    verbose = args.debug
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    entities = json.loads((DATA / "entities.json").read_text(encoding="utf-8"))["entities"]
    dishes = json.loads((DATA / "dishes.json").read_text(encoding="utf-8"))["dishes"]
    records = entities + dishes

    cached: dict[str, dict] = {}
    if OUT.exists() and not args.refresh:
        cached = json.loads(OUT.read_text(encoding="utf-8")).get("links", {})
        print(f"复用缓存：{len(cached)} 条")

    todo = [r for r in records if r["id"] not in cached]
    print(f"待解析：{len(todo)} / {len(records)}")

    resolution: dict[str, str] = {}
    via: dict[str, str] = {}
    if todo:
        by_en = _resolve_titles([r["name_en"] for r in todo if r.get("name_en")])
        for rec in todo:
            title = by_en.get(rec.get("name_en") or "")
            if title:
                resolution[rec["id"]] = title
                via[rec["id"]] = "en"
        rest = [r for r in todo if r["id"] not in resolution]
        print(f"  英文名命中：{len(resolution)}，剩余 {len(rest)}")

        if rest:
            by_zh = _resolve_titles([r["name_zh"] for r in rest])
            for rec in rest:
                title = by_zh.get(rec.get("name_zh") or "")
                if title:
                    resolution[rec["id"]] = title
                    via[rec["id"]] = "zh"
            rest = [r for r in rest if r["id"] not in resolution]
            print(f"  中文名命中：{len(resolution)}，剩余 {len(rest)}")

        all_titles: list[str] = []
        if rest:
            all_titles = _all_titles()
            print(f"  中文站主命名空间共 {len(all_titles)} 个页面，开始本地匹配")
            for rec in rest:
                title = _match_from_all(rec["name_zh"], all_titles)
                if title:
                    resolution[rec["id"]] = title
                    via[rec["id"]] = "titles"
            rest = [r for r in rest if r["id"] not in resolution]
            print(f"  全部标题匹配后合计：{len(resolution)}，剩余 {len(rest)}")

        for rec in rest:
            title = _search(rec["name_zh"])
            if title:
                resolution[rec["id"]] = title
                via[rec["id"]] = "search"
            time.sleep(0.15)
        print(f"  搜索命中后合计：{len(resolution)}")

        weak = [(r["id"], r["name_zh"], resolution[r["id"]], via[r["id"]])
                for r in todo if via.get(r["id"]) in ("titles", "search")]
        if weak:
            print(f"\n  由模糊匹配得到的 {len(weak)} 条（请人工过目）：")
            for eid, zh, title, how in weak:
                print(f"    {zh:12s} → {title:18s} [{how}]  ({eid})")
            print()

    links: dict[str, dict] = dict(cached)
    for rec in todo:
        title = resolution.get(rec["id"])
        if not title:
            continue
        links[rec["id"]] = {
            "title": title,
            "url": f"{HOST}/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
        }

    # 兜底信息：没有条目的链接用「搜索页」
    payload = {
        "meta": {
            "note": "由 tools/build_wiki_links.py 通过 wiki.gg 中文站 API 解析",
            "host": HOST,
            "resolved": len(links),
            "total": len(records),
            "search_url_template": f"{HOST}/index.php?search=",
        },
        "links": dict(sorted(links.items())),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"写入 {OUT}：{len(links)} / {len(records)} 条有中文页面")

    missing = [r["id"] for r in records if r["id"] not in links]
    if missing:
        print("没有解析到页面的条目（界面会退回搜索链接）：")
        for eid in missing:
            rec = next(r for r in records if r["id"] == eid)
            print(f"  - {eid}  {rec['name_zh']} / {rec['name_en']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
