import ast
from importlib.util import resolve_name
from pathlib import Path
import unittest


FORBIDDEN = ("sqlite3", "subprocess", "devos.store", "devos.local_run",
             "devos.permissions", "devos.delivery", "devos.journal")


def forbidden_imports(source, package):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            candidates = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""),package) if node.level else node.module
            candidates = [base, *(f"{base}.{alias.name}" for alias in node.names)]
        else:
            continue
        for candidate in candidates:
            if any(candidate == item or candidate.startswith(item + ".") for item in FORBIDDEN):
                yield candidate


class BoundaryTests(unittest.TestCase):
    def test_tui_imports_through_controller(self):
        root = Path(__file__).resolve().parents[1]
        for path in (root / "devos/tui").rglob("*.py"):
            package = ".".join(path.relative_to(root).parent.parts)
            self.assertEqual(list(forbidden_imports(path.read_text(encoding="utf-8-sig"),package)), [],str(path))

    def test_direct_relative_and_indirect_imports(self):
        for source in ("import devos.store", "from devos import store", "from .. import store"):
            with self.subTest(source=source):
                self.assertIn("devos.store",list(forbidden_imports(source,"devos.tui")))
        self.assertEqual(list(forbidden_imports("from ..controller import ControllerAPI","devos.tui")), [])

