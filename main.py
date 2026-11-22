#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""《饥荒：联机版》食谱管理工具 —— 入口脚本。

用法::

    python main.py                 # 显示帮助
    python main.py repl            # 交互模式
    python main.py search 肉丸
    python main.py recommend -c 威尔逊 -n 回复生命

只依赖 Python 3.8+ 标准库。
"""

from __future__ import annotations

import sys

from dstfood.cli import main

if __name__ == "__main__":
    sys.exit(main())
