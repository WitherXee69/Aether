"""Launch the app with ``python -m Aether`` from the folder containing the project.

Importing the package runs ``__init__.py``, which puts the project folder on
``sys.path`` so ``main``, ``ui`` and ``core`` resolve as top-level modules.
"""

from __future__ import annotations

from main import main

if __name__ == "__main__":
    raise SystemExit(main())
