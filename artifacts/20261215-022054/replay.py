"""Replay the December VF clients against the unary machine in a disposable copy."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CLIENTS = HERE.parent / "20261214-083124"


def main():
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        suite = root / CLIENTS.name
        shutil.copytree(CLIENTS, suite, ignore=shutil.ignore_patterns("__pycache__"))
        # Keep the independent October oracle available at the same relative path.
        october = HERE.parent / "20260926-091318"
        (root / october.name).symlink_to(october, target_is_directory=True)
        for file in suite.rglob("*.py"):
            text = file.read_text()
            for mod in ("vf", "cesk"):
                text = text.replace(f"from {mod} import ", "from unary import ")
            file.write_text(text)
        if "--original" not in sys.argv:
            shutil.copytree(HERE / "ports", suite, dirs_exist_ok=True)
        return subprocess.call([sys.executable, "-B", "check.py"], cwd=suite,
                               env={**os.environ, "PYTHONPATH": str(HERE)})


if __name__ == "__main__":
    sys.exit(main())
