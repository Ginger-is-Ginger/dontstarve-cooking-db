# -*- coding: utf-8 -*-
"""预计算每道料理的「示例食材组合」，写入 ``data/recipes.json``。

运行期查询（``show`` / ``recipe`` / ``recommend --have``）需要的反解结果在
构建期算一次即可，避免每次调用都跑 6 秒的组合搜索。

运行：``python tools/build_recipes.py``（需先跑 ``tools/build_data.py``）

参数 ``--data-dir`` 可以指定别处（比如临时目录）的数据集，便于测试。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dstfood.cooking import CrockPot  # noqa: E402
from dstfood.registry import load_registry  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="预计算每道料理的示例配方")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data",
                        help="数据目录，默认 ./data")
    args = parser.parse_args(argv)

    data_dir: Path = args.data_dir
    out = data_dir / "recipes.json"

    reg = load_registry(data_dir)
    pots = {
        "crockpot": CrockPot(reg, "crockpot"),
        "portablecookpot": CrockPot(reg, "portablecookpot"),
    }

    dishes: dict[str, dict] = {}
    t0 = time.perf_counter()
    for dish in sorted(reg.dishes.values(), key=lambda d: d.id):
        station = dish.get("cook_station") or "crockpot"
        pot = pots[station]
        sets = pot.find_ingredient_sets(dish.id, limit=16)
        dishes[dish.id] = {
            "station": station,
            "combos": sets,
            "cost": pot.recipe_cost(dish.id),
        }
    dt = time.perf_counter() - t0

    payload = {
        "meta": {
            "note": "由 tools/build_recipes.py 预计算：每道料理最省的 4 格食材组合",
            "dish_count": len(dishes),
            "generated_in_seconds": round(dt, 2),
        },
        "dishes": dishes,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    missing = [k for k, v in dishes.items() if not v["combos"]]
    print(f"写入 {out}  料理={len(dishes)}  耗时={dt:.2f}s  无组合={missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
