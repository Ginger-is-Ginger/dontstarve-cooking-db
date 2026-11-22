# -*- coding: utf-8 -*-
"""图形界面后端的接口自检（不需要浏览器，直接打 HTTP）。

先启动服务，再运行本脚本::

    python main.py web --no-browser
    python tools/smoke_web.py                       # 默认 http://127.0.0.1:8765
    python tools/smoke_web.py http://127.0.0.1:8770
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8765"


def call(path, body=None):
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(BASE + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def main() -> int:
    global BASE
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) > 1:
        BASE = sys.argv[1].rstrip("/")
    print(f"目标：{BASE}\n")

    status, meta = call("/api/meta")
    print(f"[meta] {status} counts={meta['counts']}")

    status, ing = call("/api/ingredients")
    print(f"[ingredients] {status} 可用作锅料={len(ing['items'])}")

    status, res = call("/api/search?q=%E8%82%89%E4%B8%B8")  # 肉丸
    print(f"[search 肉丸] {status} 命中 {len(res['hits'])} 条 → {res['hits'][0]['name_zh']}")

    status, res = call("/api/search?q=%E5%9B%9E%E8%A1%80")  # 回血
    print(f"[search 回血] {status} need={res['need']} 命中 {len(res['hits'])} 条")

    status, det = call("/api/detail?id=dragonpie")
    print(f"[detail dragonpie] {status} 示例配方 {len(det['recipes'])} 套 → {det['recipes'][0]['text']}")

    status, cook = call("/api/cook", {"names": ["肉", "浆果", "蜂蜜", "树枝"]})
    print(f"[cook] {status} tags={cook['tags']} → "
          f"{[c['name_zh'] for c in cook['candidates']]}")

    status, cook = call("/api/cook", {"names": ["怪物肉"] * 4})
    print(f"[cook 4怪物肉] {status} → {[c['name_zh'] for c in cook['candidates']]}")

    status, cook = call("/api/cook", {"names": ["梦魇燃料", "梦魇燃料", "土豆", "洋葱"],
                                      "portable": True})
    print(f"[cook 便携锅] {status} → {[c['name_zh'] for c in cook['candidates']]}")

    status, rec = call("/api/recommend", {"character": "wilson",
                                          "needs": ["heal"],
                                          "have": ["浆果", "蜂蜜"], "top": 5})
    print(f"[recommend] {status}")
    for r in rec["results"]:
        print(f"   {r['entity']['name_zh']:12s} {r['score']:.3f}  {'；'.join(r['reasons'])}")

    status, cmb = call("/api/combos", {"have": ["meat"] * 3 + ["berries"], "top": 3})
    print(f"[combos] {status}")
    for r in cmb["results"]:
        print(f"   {r['entity']['name_zh']:10s} {r['combo']['text']}  {r['prob_text']}")

    status, rec = call("/api/recipe?dish=%E7%81%AB%E9%BE%99%E6%9E%9C%E6%B4%BE")
    print(f"[recipe 火龙果派] {status} → {[c['text'] for c in rec['combos'][:3]]}")

    status, browse = call("/api/browse?kind=dish&sort=health&limit=5")
    print(f"[browse] {status} total={browse['total']} 首条={browse['items'][0]['name_zh']}")

    # 静态资源
    for path in ("/", "/style.css", "/app.js"):
        with urllib.request.urlopen(BASE + path, timeout=10) as resp:
            print(f"[static {path}] {resp.status} {len(resp.read())} bytes")

    # 404 行为
    try:
        call("/api/detail?id=__nope__")
    except urllib.error.HTTPError as exc:
        print(f"[404] {exc.code} {json.loads(exc.read().decode('utf-8'))['error']}")

    print("\n接口自检全部通过 ✅")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
