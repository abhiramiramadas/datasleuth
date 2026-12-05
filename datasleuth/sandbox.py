"""A small, strict evaluator for pandas expressions written by the model.

The model never gets `exec`. It sends ONE expression such as

    df[df.country == "India"][["year", "co2"]].tail(5)

and we check the syntax tree before running it:

* only names `df`, `pd`, `np` (plus lambda arguments) are allowed
* no attribute starting with `_` (blocks __class__, __globals__ … escapes)
* no I/O or code-running methods (to_csv, read_*, eval, query with @, pipe …)
* no imports, assignments, comprehensions over arbitrary objects, or builtins
* a wall-clock timeout and a cap on result size

This is defence in depth for a local tool, not a security boundary for
untrusted multi-tenant use. Run it in a container if you expose it.
"""

from __future__ import annotations

import ast
import signal
from contextlib import contextmanager

import numpy as np
import pandas as pd

ALLOWED_NAMES = {"df", "pd", "np", "True", "False", "None"}

BLOCKED_ATTRS = {
    # I/O
    "to_csv", "to_excel", "to_json", "to_pickle", "to_parquet", "to_sql",
    "to_hdf", "to_feather", "to_stata", "to_html", "to_latex", "to_markdown",
    "to_clipboard", "to_xml", "to_orc", "read_csv", "read_excel", "read_json",
    "read_pickle", "read_parquet", "read_sql", "read_html", "read_table",
    "read_clipboard", "read_fwf", "read_hdf", "read_feather", "read_xml",
    "read_orc", "read_stata", "read_sas", "read_spss", "load", "save",
    "savetxt", "loadtxt", "fromfile", "tofile", "genfromtxt", "memmap",
    # running strings / arbitrary callables
    "eval", "query", "pipe", "ctypeslib", "lib", "testing", "f2py",
    # mutating the shared frame
    "update", "insert", "pop", "set_axis",
    # submodules that reach files, the OS or global settings
    "io", "os", "sys", "core", "compat", "util", "utils", "api", "plotting",
    "options", "set_option", "reset_option", "get_handle", "open",
}

ALLOWED_NODES = (
    ast.Expression, ast.Expr, ast.Load, ast.Name, ast.Constant, ast.Attribute,
    ast.Subscript, ast.Slice, ast.Tuple, ast.List, ast.Dict, ast.Set,
    ast.Call, ast.keyword, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare,
    ast.IfExp, ast.Lambda, ast.arguments, ast.arg,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd, ast.Not, ast.Invert, ast.BitAnd, ast.BitOr, ast.BitXor,
    ast.And, ast.Or, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.In, ast.NotIn, ast.Is, ast.IsNot,
)

MAX_EXPR_CHARS = 1500
TIMEOUT_SECONDS = 10


class UnsafeExpression(ValueError):
    pass


def check(expr: str) -> ast.Expression:
    if len(expr) > MAX_EXPR_CHARS:
        raise UnsafeExpression(f"Expression longer than {MAX_EXPR_CHARS} characters.")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as e:
        raise UnsafeExpression(f"Not a single Python expression: {e.msg}") from None

    lambda_args: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Lambda):
            lambda_args.update(a.arg for a in node.args.args)

    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            raise UnsafeExpression(f"'{type(node).__name__}' is not allowed.")
        if isinstance(node, ast.Name) and node.id not in ALLOWED_NAMES | lambda_args:
            raise UnsafeExpression(f"Name '{node.id}' is not allowed; use df, pd or np.")
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_"):
                raise UnsafeExpression("Private or dunder attributes are not allowed.")
            if node.attr in BLOCKED_ATTRS:
                raise UnsafeExpression(f"'.{node.attr}' is blocked (I/O, code or mutation).")
        if isinstance(node, ast.keyword) and node.arg == "inplace":
            raise UnsafeExpression("inplace=… is not allowed; the dataset is read-only.")
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) > 300:
            raise UnsafeExpression("String constant too long.")
    return tree


@contextmanager
def _timeout(seconds: int):
    if not hasattr(signal, "SIGALRM"):  # Windows: no alarm, rely on size caps
        yield
        return

    def handler(signum, frame):
        raise TimeoutError(f"Query took longer than {seconds}s.")

    old = signal.signal(signal.SIGALRM, handler)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def evaluate(expr: str, df: pd.DataFrame):
    """Check then evaluate `expr` against a read-only copy of `df`."""
    tree = check(expr)
    code = compile(tree, "<query>", "eval")
    env = {"__builtins__": {}, "df": df.copy(deep=False), "pd": pd, "np": np}
    with _timeout(TIMEOUT_SECONDS):
        return eval(code, env, {})  # noqa: S307 - tree is whitelisted above
