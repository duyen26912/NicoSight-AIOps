"""Luật import giữa các module (docs/project_structure.md §2).

1. agents/ không import api/.
2. hitl/ và evidence/ không import LLM (services.llm, LangChain, LangGraph, LiteLLM):
   không có LLM trong policy và tầng bằng chứng.
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"

RULES = [
    ("agents", ("src.api",)),
    ("hitl", ("src.services.llm", "langchain", "langchain_core", "langgraph", "litellm", "openai", "anthropic")),
    ("evidence", ("src.services.llm", "langchain", "langchain_core", "langgraph", "litellm", "openai", "anthropic")),
]


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods.add(node.module)
    return mods


def _is_forbidden(mod: str, forbidden: tuple[str, ...]) -> bool:
    return any(mod == f or mod.startswith(f + ".") for f in forbidden)


@pytest.mark.parametrize(("package", "forbidden"), RULES, ids=[r[0] for r in RULES])
def test_import_rules(package: str, forbidden: tuple[str, ...]):
    violations = [
        f"{py.relative_to(SRC.parent)} imports {mod}"
        for py in sorted((SRC / package).rglob("*.py"))
        for mod in _imported_modules(py)
        if _is_forbidden(mod, forbidden)
    ]
    assert not violations, "\n".join(violations)
