# -*- coding: utf-8 -*-
"""把游戏脚本里的 Lua 配方判定表达式转成可调用的 Python 函数。

《饥荒》的烹饪锅配方在 ``preparedfoods.lua`` 里写成一个 ``test`` 函数：

    test = function(cooker, names, tags)
        return tags.meat and tags.meat >= 3 and not tags.inedible
    end

这些表达式只用到 ``names.X``、``tags.X``、``and``/``or``/``not`` 与比较、
加减运算，而 Lua 与 Python 在这几处的语义完全一致（``and``/``or`` 返回操作数、
短路求值），因此只需把 ``names.`` / ``tags.`` 换成两个代理对象即可原样求值，
从而保证判定逻辑与游戏**逐字一致**，不必手工重写 80 多条配方。

Lua 里访问不存在的字段得到 ``nil``（假值）。这里让代理对象对未出现的键返回
``0``——在本项目涉及的表达式里，``0`` 同时满足「假值」与「数值比较」两种用法
（食物值只会在 >0 时才被记录，所以 0 与 nil 等价）。
"""

from __future__ import annotations

import re
from typing import Callable, Mapping

__all__ = ["LuaRecipeTest", "compile_lua_test", "LuaEvalError"]

_TOKEN_OK = re.compile(r"^[A-Za-z0-9_\s\.\(\)\+\-\*/<>=!~,]+$")
_NAME_REF = re.compile(r"\bnames\.([A-Za-z_][A-Za-z0-9_]*)")
_TAG_REF = re.compile(r"\btags\.([A-Za-z_][A-Za-z0-9_]*)")


class LuaEvalError(ValueError):
    """配方表达式无法转译或求值。"""


class _Namespace:
    """模拟 Lua 的 ``names`` / ``tags`` 表：缺失字段返回 0。"""

    __slots__ = ("_data",)

    def __init__(self, data: Mapping[str, float] | None = None):
        self._data = data or {}

    def __getattr__(self, key: str) -> float:
        return self._data.get(key, 0)

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"_Namespace({dict(self._data)!r})"


def _translate(expr: str) -> str:
    """Lua 表达式 -> Python 表达式（仅做名字空间替换）。"""
    if not isinstance(expr, str) or not expr.strip():
        raise LuaEvalError("空表达式")
    if not _TOKEN_OK.match(expr):
        raise LuaEvalError(f"表达式包含不允许的字符：{expr!r}")
    out = expr
    out = _NAME_REF.sub(lambda m: f"N.{m.group(1)}", out)
    out = _TAG_REF.sub(lambda m: f"T.{m.group(1)}", out)
    out = re.sub(r"\btrue\b", "True", out)
    out = re.sub(r"\bfalse\b", "False", out)
    # Lua 的不等号
    out = out.replace("~=", "!=")

    # 安全性：只允许 N.xxx / T.xxx 以及 and/or/not/True/False 这些名字
    stripped = re.sub(r"[NT]\.[A-Za-z_][A-Za-z0-9_]*", " ", out)
    allowed = {"and", "or", "not", "True", "False"}
    for token in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", stripped)):
        if token not in allowed:
            raise LuaEvalError(f"表达式包含无法识别的标识符：{token!r}")
    return out


class LuaRecipeTest:
    """一条编译好的配方判定条件。"""

    __slots__ = ("expr", "source", "_code")

    def __init__(self, expr: str):
        self.source = expr
        self.expr = _translate(expr)
        try:
            self._code = compile(self.expr, "<lua-test>", "eval")
        except SyntaxError as exc:  # pragma: no cover - 数据错误
            raise LuaEvalError(f"无法编译表达式：{expr!r}（{exc}）") from exc

    def __call__(
        self,
        names: Mapping[str, float] | None = None,
        tags: Mapping[str, float] | None = None,
    ) -> bool:
        glb = {"N": _Namespace(names), "T": _Namespace(tags)}
        try:
            return bool(eval(self._code, {"__builtins__": {}}, glb))  # noqa: S307
        except Exception as exc:  # pragma: no cover - 数据错误
            raise LuaEvalError(f"求值失败：{self.source!r}（{exc}）") from exc

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"<LuaRecipeTest {self.source}>"


def compile_lua_test(expr: str) -> LuaRecipeTest:
    """编译一条 Lua ``test`` 表达式。"""
    return LuaRecipeTest(expr)
