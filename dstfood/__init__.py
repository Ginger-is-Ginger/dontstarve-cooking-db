# -*- coding: utf-8 -*-
"""DST 食谱管理工具：数据库、烹饪判定、检索与推荐。

纯 Python 标准库实现，数据以 JSON 形式放在 ``data/`` 目录下。
"""

from .registry import Entity, Registry, load_registry

__all__ = ["Entity", "Registry", "load_registry", "__version__"]
__version__ = "1.0.0"
