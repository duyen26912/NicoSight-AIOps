"""Luật import giữa các module (docs/project_structure.md §2).

1. agents/ không import api/.
2. hitl/ và evidence/ không import LLM (services.llm, LangChain, LangGraph, LiteLLM):
   không có LLM trong policy và tầng bằng chứng.
3. G3-15: agents/ và evidence/ không import `src.datasources.replay` (chỉ làm việc qua Protocol DataSource),
   và `src/datasources/replay.py` là file DUY NHẤT trong `src/` nhắc tới file / thư mục RCAEval.
"""

import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"

RULES = [
    ("agents", ("src.api", "src.datasources.replay")),
    ("hitl", ("src.services.llm", "langchain", "langchain_core", "langgraph", "litellm", "openai", "anthropic")),
    ("evidence", ("src.services.llm", "langchain", "langchain_core", "langgraph", "litellm", "openai", "anthropic",
                  "src.datasources.replay")),
]

# Chuỗi trong code (không tính docstring) trỏ tới dữ liệu RCAEval; ghép chuỗi hằng ("metrics" + ".csv") cũng tính.
_RCAEVAL_PATH = re.compile(r"(rcaeval|answers/|_staging|blind/|task\.json|metrics\.csv|traces\.csv|logs\.csv)",
                           re.I)
# Thư mục data/ ở bất kỳ vị trí nào trong đường dẫn: "data", "data/x", "../data/x", "/abs/data", "C:\\x\\data".
_DATA_DIR = re.compile(r"(^|[/\\])data([/\\]|$)")


def _strings(source: str) -> list[str]:
    """Hằng chuỗi (trừ docstring) + ghép hằng bằng `+` / `/` (Path("data") / "rcaeval") thành một chuỗi."""
    tree = ast.parse(source)
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)
    }

    def flat(n: ast.AST) -> str | None:
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.Call) and n.args:  # Path("data"), open("data/x")
            return flat(n.args[0])
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add | ast.Div):
            left, right = flat(n.left), flat(n.right)
            if left is not None and right is not None:
                return left + ("/" if isinstance(n.op, ast.Div) else "") + right
        return None

    out = [n.value for n in ast.walk(tree)
           if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]
    out += [s for n in ast.walk(tree) if isinstance(n, ast.BinOp) and (s := flat(n)) is not None]
    return out


def _reads_rcaeval(source: str) -> bool:
    return any(_RCAEVAL_PATH.search(s) for s in _strings(source))


def _reads_data_dir(source: str) -> bool:
    return any(_DATA_DIR.search(s) for s in _strings(source))


def test_only_replay_reads_rcaeval_files():
    hits = sorted(py.relative_to(SRC).as_posix() for py in SRC.rglob("*.py")
                  if _reads_rcaeval(py.read_text(encoding="utf-8")))
    assert hits == ["datasources/replay.py"]


def test_agents_and_evidence_do_not_read_data_dir():
    bad = [py.relative_to(SRC).as_posix() for pkg in ("agents", "evidence") for py in (SRC / pkg).rglob("*.py")
           if _reads_data_dir(py.read_text(encoding="utf-8"))]
    assert not bad


# Đối chứng: các kiểm tra trên phải BẮT được vi phạm (tránh test xanh giả).
@pytest.mark.parametrize("snippet", [
    'p = "data/rcaeval/blind/re2-ob"',
    'from pathlib import Path\np = Path("data") / "rcaeval"',
    'name = "metrics" + ".csv"',
    'f = open(f"{root}/traces.csv")',
])
def test_rcaeval_check_catches_violations(snippet):
    assert _reads_rcaeval(snippet)


@pytest.mark.parametrize("snippet", ['p = "../data/x"', 'p = "/srv/app/data"', 'from pathlib import Path\np = Path("data")',
                                     'p = "C:\\\\work\\\\data\\\\x"'])
def test_data_dir_check_catches_violations(snippet):
    assert _reads_data_dir(snippet)


def test_data_dir_check_ignores_docstring_and_unrelated_words():
    assert not _reads_data_dir('"""Đọc data/ là cấm."""\nkey = "metadata"\nx = "database"')


def _imported_modules(path: Path | str) -> set[str]:
    source = path if isinstance(path, str) else path.read_text(encoding="utf-8")
    mods: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            mods.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods.add(node.module)
            mods.update(f"{node.module}.{alias.name}" for alias in node.names)  # from src.datasources import replay
    return mods


@pytest.mark.parametrize("snippet", ["import src.datasources.replay", "from src.datasources import replay",
                                     "from src.datasources.replay import ReplayDataSource"])
def test_import_check_catches_replay_import(snippet):
    assert any(_is_forbidden(m, ("src.datasources.replay",)) for m in _imported_modules(snippet))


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
