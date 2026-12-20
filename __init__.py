from __future__ import annotations

import sys
from pathlib import Path

# Make this folder's modules (main, version, core, ui) importable as top-level
# modules when the project is launched as a package (``python -m Aether``).
_ROOT = str(Path(__file__).resolve().parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from version import __version__  # noqa: E402

__all__ = ["__version__"]
