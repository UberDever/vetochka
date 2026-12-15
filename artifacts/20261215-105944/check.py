"""Run in isolated copies of the archived interpreters. Needs Python 3.10+, patch, cc."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "20261215-022054"


def apply(folder, path):
    with path.open("rb") as patch:
        subprocess.run(["patch", "-s", "-p1"], stdin=patch, cwd=folder, check=True)


def setup(root):
    # Both programs use the same cell readers. The old printer imports the
    # original Store.inspect as a free function. Dispatch on the store instead.
    cells = root / "20261213-175805"
    cells.mkdir()
    for f in (HERE.parent / cells.name).glob("*.py"):
        shutil.copy(f, cells)
    printer = cells / "vf.py"
    printer.write_text(printer.read_text().replace("inspect(s, ", "s.inspect("))
    for stamp in ("20261119-140102", "20261214-083124", "20260926-091318"):
        (root / stamp).symlink_to(HERE.parent / stamp, target_is_directory=True)
    ref = root / "original"
    shutil.copytree(BASE, ref, ignore=shutil.ignore_patterns("__pycache__"))
    apply(ref, HERE.parent / "20261215-025624/paired.patch")

    compact = root / "compact"
    shutil.copytree(ref, compact)
    apply(compact, HERE / "machine.patch")
    shutil.copy(HERE / "layers.py", compact)

    def variant(name, mixin):
        folder = root / name
        shutil.copytree(compact, folder)
        config = folder / "unary.py"
        config.write_text(config.read_text().replace(
            "from layers import Layers", f"from layers import {mixin} as Layers"))
        return folder

    late = variant("late", "Deferred")
    uniform = variant("uniform", "Uniform")

    extended = root / "extended"
    shutil.copytree(compact, extended)
    apply(extended, HERE / "under.patch")
    shutil.copy(HERE / "under.py", extended)
    return ref, compact, late, uniform, extended


def run(folder, *args, quiet=False):
    cmd = [sys.executable, "-B", *map(str, args)]
    if not quiet:
        subprocess.run(cmd, check=True, cwd=folder)
        return
    result = subprocess.run(cmd, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(result.stdout if result.returncode else result.stdout.splitlines()[-3], flush=True)
    result.check_returncode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--full", action="store_true", help="also rerun the previous suites")
    expr = cli.add_mutually_exclusive_group()
    expr.add_argument("--expr", help="evaluate a tree on the extended machine instead")
    expr.add_argument("--uniform", help="evaluate a tree on the uniform machine instead")
    options = cli.parse_args()
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        ref, compact, late, uniform, extended = setup(root)
        if options.uniform is not None:
            run(uniform, "unary.py", options.uniform)
        elif options.expr is not None:
            run(extended, "unary.py", options.expr)
        else:
            # Load the patched baseline and each variant in one process for
            # differential tests. The previous suites each get a fresh process.
            for script in ("probes.py", "compare.py"):
                shutil.copy(HERE / script, root)
            run(root, "probes.py", HERE)
            run(root, "compare.py", HERE, 5 if options.full else 4)
            if options.full:
                for folder in (ref, compact, late, uniform):
                    print(folder.name, flush=True)
                    run(folder, "-m", "unittest", quiet=True)
                    run(folder, "triage.py")
                    run(folder, "replay.py", quiet=True)
