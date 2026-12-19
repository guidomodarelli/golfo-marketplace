"""Expone al verificador solo las llamadas y cadenas del AST de Python. No ejecuta el código auditado."""

import ast
import json
from pathlib import Path
import sys


def nodes(path):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=path)
    aliases = {item.asname: item.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
               for item in node.names if item.asname}
    docstrings = {node.body[0].value for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                  and node.body and isinstance(node.body[0], ast.Expr) and ast.get_docstring(node) is not None}
    for node in ast.walk(tree):
        if node in docstrings:
            continue
        if isinstance(node, ast.Call):
            target = node.func
            if isinstance(target, ast.Name):
                yield ["call", aliases.get(target.id, target.id), node.lineno]
            if isinstance(target, ast.Attribute):
                yield ["call", target.attr, node.lineno]
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield ["literal", node.value, node.lineno]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            if any(isinstance(side, ast.Constant) and side.value == " " for side in (node.left, node.right)):
                yield ["spacing", "", node.lineno]


if __name__ == "__main__":
    json.dump({path: list(nodes(path)) for path in sys.argv[1:]}, sys.stdout)
