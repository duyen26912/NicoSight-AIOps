"""Luật 3 (docs/project_structure.md §2): tách danh tính ServiceAccount.

- Chỉ `src/hitl/executor.py` được dùng kubeconfig của SA `remediation-executor`.
- Chỉ `src/services/chaos.py` được dùng SA `chaos-injector`.
- Mọi chỗ khác dùng `rca-reader` (chỉ đọc).

Kiểm bằng AST: mọi chuỗi (trừ docstring) và mọi tên thuộc tính / biến nhắc tới
danh tính ghi, ở mọi cách viết (remediation-executor, kubeconfig_remediation_executor,
KUBECONFIG_REMEDIATION_EXECUTOR...), chỉ được nằm trong file chủ của nó.
`src/config.py` chỉ khai báo field Settings nên được miễn.
"""

import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"

RULES = {
    "remediationexecutor": "src/hitl/executor.py",
    "chaosinjector": "src/services/chaos.py",
}
# config.py chỉ khai báo field Settings (không có logic): được nhắc tên, không được dùng.
DECLARATION_ONLY = "src/config.py"


def _norm(s: str) -> str:
    return re.sub(r"[-_\s]", "", s.lower())


def _docstring_ids(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


def identity_refs(source: str) -> list[tuple[int, str, str]]:
    """(dòng, danh tính, đoạn mã) cho mỗi lần nhắc tới danh tính ghi, bỏ qua docstring và comment."""
    tree = ast.parse(source)
    skip = _docstring_ids(tree)
    out = []
    for node in ast.walk(tree):
        text = None
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            text = node.value
        elif isinstance(node, ast.Attribute):
            text = node.attr
        elif isinstance(node, ast.Name):
            text = node.id
        elif isinstance(node, ast.keyword) and node.arg:
            text = node.arg
        elif isinstance(node, ast.arg):
            text = node.arg
        if text is None:
            continue
        for ident in RULES:
            if ident in _norm(text):
                out.append((getattr(node, "lineno", 0), ident, text))
    return out


def violations(root: Path = SRC) -> list[str]:
    found = []
    for py in sorted(root.rglob("*.py")):
        rel = py.relative_to(root.parent).as_posix()
        for line, ident, text in identity_refs(py.read_text(encoding="utf-8")):
            if rel not in (RULES[ident], DECLARATION_ONLY):
                found.append(f"{rel}:{line} dùng danh tính {ident!r} ({text!r}); chỉ {RULES[ident]} được phép")
    return found


def test_write_identities_only_in_owner_modules():
    v = violations()
    assert not v, "\n".join(v)


@pytest.mark.parametrize(
    "snippet",
    [
        "from src.config import get_settings\napi_client(get_settings().kubeconfig_remediation_executor)",
        'path = os.environ["KUBECONFIG_CHAOS_INJECTOR"]',
        'SA = "remediation-executor"',
        "def f(kubeconfig_chaos_injector=None): pass",
        'f(kubeconfig_remediation_executor="x")',
    ],
)
def test_checker_catches_violations(snippet):
    assert identity_refs(snippet), snippet


def test_checker_ignores_docstrings_and_comments():
    src = '"""Dùng SA remediation-executor ở đây? Không."""\n# chaos-injector trong comment\nx = 1\n'
    assert identity_refs(src) == []


def test_checker_flags_file_outside_owner(tmp_path):
    pkg = tmp_path / "src" / "agents"
    pkg.mkdir(parents=True)
    (pkg / "evil.py").write_text("from src.config import get_settings\nk = get_settings().kubeconfig_remediation_executor\n")
    (tmp_path / "src" / "hitl").mkdir()
    (tmp_path / "src" / "hitl" / "executor.py").write_text("k = settings.kubeconfig_remediation_executor\n")
    v = violations(tmp_path / "src")
    assert len(v) == 1 and "src/agents/evil.py" in v[0]
