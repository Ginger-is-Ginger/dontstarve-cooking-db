# -*- coding: utf-8 -*-
"""构建期自检：把全部料理都反解一遍，报告耗时与失败项。"""

import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dstfood.cooking import CrockPot  # noqa: E402
from dstfood.registry import load_registry  # noqa: E402


def main() -> int:
    reg = load_registry()
    pots = {
        "crockpot": CrockPot(reg, "crockpot"),
        "portablecookpot": CrockPot(reg, "portablecookpot"),
    }
    t0 = time.perf_counter()
    fails = []
    for dish in sorted(reg.dishes.values(), key=lambda d: d.id):
        station = dish.get("cook_station") or "crockpot"
        pot = pots[station]
        sets = pot.find_ingredient_sets(dish.id, limit=2)
        ok = bool(sets)
        if ok:
            # 反解出的组合必须真的产出这道菜
            for combo in sets:
                got = {e.id for e in pot.evaluate(combo).candidates}
                if dish.id not in got:
                    fails.append((dish.id, "组合判定不一致", combo))
                    break
        else:
            fails.append((dish.id, "未反解出组合", None))
    dt = time.perf_counter() - t0
    print(f"料理总数={len(reg.dishes)} 耗时={dt:.2f}s 失败={len(fails)}")
    for row in fails:
        print("  ", row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
