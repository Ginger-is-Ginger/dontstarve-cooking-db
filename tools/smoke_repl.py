# -*- coding: utf-8 -*-
"""用一个假 stdin 驱动 REPL，验证交互模式各条命令都能跑通。"""

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dstfood.cli import main  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stdin = io.StringIO(
    "\n".join(
        [
            "肉丸",
            "/搜 蜂蜜",
            "/做 肉 肉 肉 肉",
            "/锅 火龙果派",
            "/荐 --need 保暖 --have 辣椒",
            "/配 肉,浆果,蜂蜜,树枝",
            "/需求",
            "/角色",
            "/机制",
            "/list 食材",
            "这不是一个食物",
            "/quit",
        ]
    )
    + "\n"
)
sys.stdin.reconfigure = lambda **kw: None  # type: ignore[attr-defined]
raise SystemExit(main(["repl"]))
