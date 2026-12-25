"""Verification for the Forge Neo NumPy 2.x compatibility extension.

Run with the Forge bundled interpreter:
  "E:\\Stable Diffusion WebUI Forge Neo\\python\\python.exe" verify.py
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
CORE_PATH = os.path.join(HERE, "numpy2_compat.py")
LOADER_PATH = os.path.join(HERE, "scripts", "numpy2_compat.py")


def load_core():
    spec = importlib.util.spec_from_file_location("_forge_verify_shim", CORE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    import numpy as np

    warnings.simplefilter("ignore", DeprecationWarning)
    print(f"Python {sys.version.split()[0]} | NumPy {np.__version__} | {sys.executable}")
    assert np.__version__.startswith("2."), "expected NumPy 2.x runtime (no downgrade)"

    before_float = "float" in vars(np)
    before_bool = "bool" in vars(np)
    before_lib = "numpy.lib.function_base" in sys.modules
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            np.issubdtype(np.float32, getattr(np, "float")) if before_float else (_ for _ in ()).throw(AttributeError("np.float"))
            old_float_access = "present"
        except (AttributeError, FutureWarning, Warning):
            old_float_access = "missing"
    try:
        np.array([1, 2, 3], copy=False)
        copy_false_before = "ok"
    except ValueError as exc:
        copy_false_before = "ValueError" if "Unable to avoid copy" in str(exc) else f"ValueError: {exc}"
    print(f"Before shim: np.float={before_float}, np.bool={before_bool}, "
          f"numpy.lib.function_base_loaded={before_lib}, copy=False(list)={copy_false_before}, "
          f"old_float_access={old_float_access}")

    core = load_core()
    stats = core.apply()
    print(f"Shim stats: aliases={len(stats['aliases'])}, submodules={len(stats['lib_aliases'])}, "
          f"copy_wrappers={len(stats['copy_false_wrappers'])}")
    assert stats["active"] and stats["version"] == core.SHIM_VERSION
    assert stats["copy_false_wrappers"], "copy=False compatibility wrapper was not installed"

    # 1) Removed aliases and constants
    assert np.int is int
    assert np.float is float
    assert np.complex is complex
    assert np.object is object
    assert np.str is str
    assert np.unicode is np.str_
    assert np.float_ is np.float64
    assert np.complex_ is np.complex128
    assert np.string_ is np.bytes_
    assert np.unicode_ is np.str_
    assert np.bool8 is np.bool_
    assert np.NaN != np.NaN and np.NAN != np.NAN
    assert np.Inf == float("inf") and np.Infinity == float("inf") and np.infty == float("inf")
    assert np.PINF == float("inf") and np.NINF == float("-inf")
    assert np.PZERO == 0.0 and str(np.NZERO).startswith("-")

    # 2) Removed function aliases
    assert np.zeros(2, dtype=np.float).dtype == np.float64
    assert np.zeros(2, dtype=np.int).dtype == np.dtype(int)
    assert np.zeros(2, dtype=np.bool).dtype == np.bool_
    assert np.product([2, 3, 4]) == 24
    assert list(np.cumproduct([2, 3, 4])) == [2, 6, 24]
    assert np.array_equal(np.row_stack([[1, 2], [3, 4]]), np.array([[1, 2], [3, 4]]))
    assert np.array_equal(np.in1d([1, 2, 3], [2, 3]), np.array([False, True, True]))
    assert np.trapz([0.0, 1.0, 2.0], dx=1.0) == 2.0
    assert np.asfarray([1, 2]).dtype == np.float64
    assert np.find_common_type([np.int32], [np.float32]) == np.dtype(np.float64)
    assert np.issubsctype(np.dtype(np.float32), np.floating)
    assert np.array_equal(np.msort(np.array([[2, 1], [1, 2]])), np.array([[1, 1], [2, 2]]))
    assert np.round_(1.6) == 2.0
    assert np.alltrue([True, True]) and np.sometrue([False, True])

    # 3) Relocated numpy.lib submodules
    import numpy.lib.function_base as function_base
    import numpy.lib.type_check as type_check
    import numpy.lib.arraysetops as arraysetops
    import numpy.lib.polynomial as polynomial
    import numpy.lib.shape_base as shape_base
    import numpy.lib.nanfunctions as nanfunctions
    import numpy.lib.index_tricks as index_tricks
    import numpy.lib.twodim_base as twodim_base

    assert function_base.average([1, 2, 3]) == 2.0
    assert type_check.isrealobj(1.0)
    assert hasattr(arraysetops, "unique")
    assert hasattr(polynomial, "polyval")
    assert hasattr(shape_base, "atleast_3d")
    assert hasattr(nanfunctions, "nanmean")
    assert hasattr(index_tricks, "r_")
    assert hasattr(twodim_base, "eye")

    # 4) copy=False semantics (NumPy 1.x "copy if needed")
    arr = np.arange(4)
    assert np.array(arr, copy=False) is arr
    made = np.array([1, 2, 3], copy=False)
    assert made.tolist() == [1, 2, 3]
    casted = np.array([1, 2, 3], dtype=np.float32, copy=False)
    assert casted.dtype == np.float32
    assert np.asarray([1, 2, 3], copy=False).tolist() == [1, 2, 3]
    copied = np.array(arr, copy=True)
    assert copied is not arr and np.array_equal(copied, arr)

    # 5) Idempotence
    stats2 = core.apply()
    assert stats2.get("already_applied") is True
    assert np._numpy2_compat_version == core.SHIM_VERSION

    # 6) Fresh process loads the actual Forge script entry point
    code = (
        "import runpy, sys, numpy as np; "
        "runpy.run_path(sys.argv[1], run_name='forge_numpy2_compat_script'); "
        "assert 'float' in vars(np) and np.float is float; "
        "assert np.array([1, 2], copy=False).tolist() == [1, 2]; "
        "import numpy.lib.type_check; print('FRESH_OK')"
    )
    proc = subprocess.run([sys.executable, "-c", code, LOADER_PATH],
                          capture_output=True, text=True)
    print("Fresh loader process:", proc.stdout.strip().replace("\n", " | "))
    if proc.returncode != 0:
        print(proc.stderr)
        return 1
    assert "FRESH_OK" in proc.stdout and "[numpy2-compat]" in proc.stdout

    print("FORGE_NUMPY2_COMPAT_VERIFY_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
