"""Load the scripts in src/ as modules (their file names are not importable names)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"


def load(file_name, module_name):
    spec = importlib.util.spec_from_file_location(module_name, SRC / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
