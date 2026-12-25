"""Forge Neo runtime loader for the NumPy 2.x compatibility shim.

Forge imports extension ``scripts/*.py`` files in dependency order during
``modules.scripts.load_scripts`` and before extension runtime scripts that
declare ``After`` / are listed in our ``metadata.ini`` ``Before`` field.
Loading this module only installs runtime aliases; it changes no packages
and registers no UI script class.
"""

from __future__ import annotations

import importlib.util
import os
import sys

_EXT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CORE_PATH = os.path.join(_EXT_DIR, "numpy2_compat.py")
_MODULE_NAME = "forge_numpy2_compat"


def _load_core():
    mod = sys.modules.get(_MODULE_NAME)
    if mod is not None:
        return mod
    spec = importlib.util.spec_from_file_location(_MODULE_NAME, _CORE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"numpy2-compat: cannot load shim from {_CORE_PATH}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE_NAME] = mod
    spec.loader.exec_module(mod)
    return mod


_core = _load_core()
_shim_stats = _core.apply()
