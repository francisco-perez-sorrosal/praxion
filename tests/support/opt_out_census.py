"""The census of opt-out declarations: how many, which protection, why, and which tests they cover.

A test lifts one protection of the test environment with `@pytest.mark.uses_real_host_tools(reason=...)`
or `@pytest.mark.uses_real_home(reason=...)`, on a function, on a class, or as a `pytestmark` entry.
The census reads every Python pocket's test files with `ast` (pockets as `scripts/_test_inventory.py`
discovers them, files as each pocket's `python_files` selects them) and counts those declaration
sites; the same `validate_reason` the fixture uses judges each reason. It passes when every reason is
real and there are at most `MAX_OPT_OUTS` declarations. More than that is the reversal trigger of the
decision to make the environment hermetic by default: the opt-out is growing into a loophole.

    python -m tests.support.opt_out_census [--also DIR] [--repo-root DIR] [--json]

`--also DIR` adds every `.py` file under DIR to the scan; `--repo-root DIR` scans another repository.
Exit 0 when the census passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import _test_inventory as inventory  # noqa: E402

from tests.support.hermetic import OPT_OUTS, validate_reason  # noqa: E402

MAX_OPT_OUTS = 5
PROBE_DIRECTORY_PREFIX = "_probe_env_"
PYTEST_MARKS_NAME = "pytestmark"
TEST_NAME_PREFIX = "test"


# -- What a census holds --------------------------------------------------------------------------


@dataclass(frozen=True)
class Declaration:
    """One declaration site.

    `reason` is the validated text, or the text as written ("" when absent) beside a `problem`
    that says why it is not a reason; `problem` is None for a real reason.
    """

    path: str
    line: int
    protection: str
    reason: str
    problem: str | None
    tests: tuple[str, ...]


@dataclass(frozen=True)
class Census:
    declarations: tuple[Declaration, ...]

    @property
    def count(self) -> int:
        return len(self.declarations)

    @property
    def too_many(self) -> bool:
        return self.count > MAX_OPT_OUTS

    @property
    def unreasoned(self) -> tuple[Declaration, ...]:
        return tuple(d for d in self.declarations if d.problem is not None)

    @property
    def ok(self) -> bool:
        return not self.too_many and not self.unreasoned


# -- Which files are read -------------------------------------------------------------------------


def python_pockets(repo_root: Path) -> tuple[inventory.Pocket, ...]:
    files = inventory.project_files(repo_root)
    pockets = inventory.discover_pockets(repo_root, files)
    return tuple(pocket for pocket in pockets if pocket.ecosystem == "python")


def _is_probe_leftover(path: Path) -> bool:
    return any(part.startswith(PROBE_DIRECTORY_PREFIX) for part in path.parts)


def pocket_test_files(repo_root: Path) -> list[Path]:
    """Each file a Python pocket's own configuration collects, once, probe directories skipped."""
    pockets = python_pockets(repo_root)
    chosen = {
        path
        for path in inventory.project_files(repo_root)
        if any(pocket.collection.covers(path) for pocket in pockets)
        and not _is_probe_leftover(Path(path))
    }
    return [repo_root / path for path in sorted(chosen) if (repo_root / path).is_file()]


def also_files(directory: Path) -> list[Path]:
    return sorted(
        p for p in directory.rglob("*.py") if not _is_probe_leftover(p.relative_to(directory))
    )


# -- Reading declarations out of one file ---------------------------------------------------------


def _opt_out_name(expression: ast.expr) -> str | None:
    """The protection marker an expression spells (`pytest.mark.<name>` or a call of it)."""
    target = expression.func if isinstance(expression, ast.Call) else expression
    if (
        isinstance(target, ast.Attribute)
        and target.attr in OPT_OUTS
        and isinstance(target.value, ast.Attribute)
        and target.value.attr == "mark"
    ):
        return target.attr
    return None


def _module_texts(tree: ast.Module) -> dict[str, str]:
    """Module-level `NAME = "text"` assignments, so `reason=NAME` reads as the text it names."""
    return {
        target.id: statement.value.value
        for statement in tree.body
        if isinstance(statement, ast.Assign)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
        for target in statement.targets
        if isinstance(target, ast.Name)
    }


def _judge_reason(expression: ast.expr, texts: dict[str, str]) -> tuple[str, str | None]:
    """(reason, problem) for the marker `expression`."""
    call = expression if isinstance(expression, ast.Call) else None
    given = next((k.value for k in (call.keywords if call else ()) if k.arg == "reason"), None)
    if given is None:
        return "", "no reason=: say why the test needs the real thing"
    if isinstance(given, ast.Constant):
        written = given.value
    elif isinstance(given, ast.Name) and given.id in texts:
        written = texts[given.id]
    else:
        return "", "the reason is not a text literal or a module-level text constant"
    try:
        return validate_reason(written), None
    except ValueError as problem:
        return written if isinstance(written, str) else "", str(problem)


def _tests_under(body: list[ast.stmt], prefix: str = "") -> tuple[str, ...]:
    """Names of the test functions in a module or class body, nested classes as `Class::name`."""
    names: list[str] = []
    for statement in body:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
            if statement.name.startswith(TEST_NAME_PREFIX):
                names.append(prefix + statement.name)
        elif isinstance(statement, ast.ClassDef):
            names.extend(_tests_under(statement.body, f"{prefix}{statement.name}::"))
    return tuple(names)


def _mark_entries(statement: ast.stmt) -> list[ast.expr]:
    """The expressions a `pytestmark = ...` statement lists; nothing for any other statement."""
    if isinstance(statement, ast.Assign):
        names = [t.id for t in statement.targets if isinstance(t, ast.Name)]
        value = statement.value
    elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
        names, value = [statement.target.id], statement.value
    else:
        return []
    if PYTEST_MARKS_NAME not in names or value is None:
        return []
    return list(value.elts) if isinstance(value, ast.List | ast.Tuple) else [value]


@dataclass(frozen=True)
class _Reader:
    path: str
    texts: dict[str, str]

    def declare(self, expression: ast.expr, tests: tuple[str, ...]) -> list[Declaration]:
        name = _opt_out_name(expression)
        if name is None:
            return []
        reason, problem = _judge_reason(expression, self.texts)
        return [Declaration(self.path, expression.lineno, OPT_OUTS[name], reason, problem, tests)]

    def read_scope(self, body: list[ast.stmt], prefix: str = "") -> list[Declaration]:
        """Every site in a module or class body: decorators on what it holds, then its own marks."""
        found: list[Declaration] = []
        for statement in body:
            if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
                covers = (prefix + statement.name,)
                found.extend(self._decorated(statement.decorator_list, covers))
            elif isinstance(statement, ast.ClassDef):
                nested = f"{prefix}{statement.name}::"
                found.extend(
                    self._decorated(statement.decorator_list, _tests_under(statement.body, nested))
                )
                found.extend(self.read_scope(statement.body, nested))
            for entry in _mark_entries(statement):
                found.extend(self.declare(entry, _tests_under(body, prefix)))
        return found

    def _decorated(self, decorators: list[ast.expr], covers: tuple[str, ...]) -> list[Declaration]:
        return [d for decorator in decorators for d in self.declare(decorator, covers)]


def declarations_in(source: bytes | str, path: str) -> list[Declaration]:
    """Every declaration site in `source`; a file that does not parse raises `SyntaxError` naming it."""
    tree = ast.parse(source, filename=path)
    return _Reader(path, _module_texts(tree)).read_scope(tree.body)


# -- The census ------------------------------------------------------------------------------------


def _display(path: Path, repo_root: Path) -> str:
    return path.relative_to(repo_root).as_posix() if path.is_relative_to(repo_root) else str(path)


def _could_declare(source: bytes) -> bool:
    """Cheap filter: a file that never spells a marker name has no declaration to parse for."""
    return any(name.encode() in source for name in OPT_OUTS)


def take_census(repo_root: Path = REPO_ROOT, also: Iterable[Path] = ()) -> Census:
    files = pocket_test_files(repo_root)
    for directory in also:
        files.extend(also_files(directory))
    found: list[Declaration] = []
    for path in files:
        source = path.read_bytes()
        if _could_declare(source):
            found.extend(declarations_in(source, _display(path, repo_root)))
    return Census(tuple(found))


# -- The command line -------------------------------------------------------------------------------


def render(census: Census) -> str:
    lines = [f"{census.count} opt-out declaration(s), at most {MAX_OPT_OUTS} allowed"]
    for d in census.declarations:
        covers = ", ".join(d.tests) if d.tests else "no test"
        lines.append(f"  {d.path}:{d.line}  {d.protection}  reason: {d.reason or '(none)'}")
        lines.append(f"      covers {len(d.tests)} test(s): {covers}")
        if d.problem:
            lines.append(f"      NOT A REASON: {d.problem}")
    if census.too_many:
        lines.append(
            f"FAIL: {census.count} declarations is past {MAX_OPT_OUTS}, the reversal trigger of the "
            "decision to make the environment hermetic by default: take it to the user before "
            "adding another opt-out"
        )
    if census.unreasoned:
        lines.append(f"FAIL: {len(census.unreasoned)} declaration(s) without a real reason")
    return "\n".join(lines)


def _as_json(census: Census) -> str:
    return json.dumps(
        {
            "count": census.count,
            "limit": MAX_OPT_OUTS,
            "ok": census.ok,
            "declarations": [asdict(d) for d in census.declarations],
        },
        indent=2,
    )


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="opt_out_census", description=__doc__.split("\n\n")[0])
    parser.add_argument("--also", type=Path, action="append", default=[], metavar="DIR")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, metavar="DIR")
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    census = take_census(args.repo_root.resolve(), [d.resolve() for d in args.also])
    print(_as_json(census) if args.json else render(census))
    return 0 if census.ok else 1


if __name__ == "__main__":
    sys.exit(main())
