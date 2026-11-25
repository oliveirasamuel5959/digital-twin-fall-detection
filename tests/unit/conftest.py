"""Make the clean ``fall_detection`` package importable from the source tree.

``pyproject.toml`` only packages ``src/digitaltwin`` today, so this shim puts
``src/`` on the path for unit tests of the new package.
"""

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
