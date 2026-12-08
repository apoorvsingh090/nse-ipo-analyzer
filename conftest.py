"""Make the test suite pass from a plain clone, whatever the folder name.

The repo root *is* the `nse_ipo_analyzer` package (see Dockerfile, which
nests it under that name for `uvicorn nse_ipo_analyzer.api.main:app`).
Tests import `nse_ipo_analyzer.…`, so register this directory under that
package name when it isn't already importable (i.e. the clone folder is
named `nse-ipo-analyzer` instead of `nse_ipo_analyzer`).
"""
import sys
import types
from pathlib import Path

if "nse_ipo_analyzer" not in sys.modules:
    try:
        __import__("nse_ipo_analyzer")
    except ImportError:
        pkg = types.ModuleType("nse_ipo_analyzer")
        pkg.__path__ = [str(Path(__file__).resolve().parent)]
        pkg.__package__ = "nse_ipo_analyzer"
        sys.modules["nse_ipo_analyzer"] = pkg
