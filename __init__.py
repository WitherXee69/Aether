"""Project Aether — native PySide6 desktop assistant UI.

The project folder doubles as a Python package, so from the folder that
contains it you can launch the app with ``python -m Aether`` in addition to
``python main.py`` from inside the project.
"""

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
