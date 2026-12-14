"""Load VF passes into one store. Print either the build result or the generated C."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "to_c"))
from emit import emit_c
from vf import Abort, Store, display, inject, run, syntax


def build(path):
    store = Store()
    files = {"module": HERE / "vmeta/module.vf", "accessor": HERE / "vmeta/accessor.vf",
             "compile": HERE / "compiler/compile.vf", "source": path}
    imports = {name: run(inject(file.read_text(encoding="utf-8"), store))
               for name, file in files.items()}
    driver = (HERE / "build.vf").read_text(encoding="utf-8")
    return store, run(inject(driver, store, bindings=imports))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("program", type=Path, nargs="?", default=HERE / "routes.vf")
    cli.add_argument("--emit-c", action="store_true")
    args = cli.parse_args()
    try:
        s, result = build(args.program)
        if args.emit_c:
            sys.stdout.write(emit_c(s, result))
        else:
            print(display(s, result))
    except (OSError, Abort, syntax.ParseError, TimeoutError, ValueError) as error:
        cli.error(str(error))
