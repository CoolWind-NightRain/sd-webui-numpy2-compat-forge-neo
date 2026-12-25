"""NumPy 2.x runtime compatibility shim (idempotent, no pip changes).

This module restores a conservative subset of NumPy 1.x aliases/APIs that
were removed in NumPy 2.x. It is shared (as an identical copy) by the Forge
Neo extension and the ComfyUI custom node. It never downgrades NumPy and
never replaces names that already exist in the installed NumPy version.

Environment variables:
  NUMPY2_COMPAT_DISABLE=1          - disable all shimming (no-op)
  NUMPY2_COMPAT_NO_COPY_SHIM=1     - keep aliases, skip np.array/asarray
                                     copy=False compatibility wrapper
"""

from __future__ import annotations

import importlib
import os
import sys

SHIM_VERSION = "1.0.0"


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _make_asfarray(np):
    def asfarray(a, dtype=np.float64):
        if dtype is None:
            dtype = np.float64
        try:
            dt = np.dtype(dtype)
            if not np.issubdtype(dt, np.inexact):
                dtype = np.float64
        except Exception:
            dtype = np.float64
        return np.asarray(a, dtype=dtype)

    return asfarray


def _make_find_common_type(np):
    def find_common_type(array_types, scalar_types):
        types = list(array_types or []) + list(scalar_types or [])
        if not types:
            return None
        dtypes = [t if isinstance(t, np.dtype) else np.dtype(t) for t in types]
        return np.result_type(*dtypes)

    return find_common_type


def _make_issubsctype(np):
    def issubsctype(arg1, arg2):
        try:
            return np.issubdtype(arg1, arg2)
        except TypeError:
            return np.issubdtype(np.dtype(arg1), np.dtype(arg2))

    return issubsctype


def _make_msort(np):
    def msort(a):
        return np.sort(a, axis=0)

    return msort


# Only added when the attribute is missing from the installed NumPy.
_ALIAS_FACTORIES = {
    # Python builtins (old deprecated aliases removed in NumPy 1.24 / 2.0)
    "bool": lambda np: np.bool_,
    "int": lambda np: int,
    "float": lambda np: float,
    "complex": lambda np: complex,
    "object": lambda np: object,
    "str": lambda np: str,
    "long": lambda np: getattr(np, "int_", int),
    "unicode": lambda np: np.str_,
    # Scalar type aliases removed in NumPy 2.0
    "float_": lambda np: np.float64,
    "complex_": lambda np: np.complex128,
    "string_": lambda np: np.bytes_,
    "unicode_": lambda np: np.str_,
    "bool8": lambda np: np.bool_,
    "int0": lambda np: np.intp,
    "uint0": lambda np: np.uintp,
    "void0": lambda np: np.void,
    "object0": lambda np: object,
    "str0": lambda np: np.str_,
    "bytes0": lambda np: bytes,
    "longfloat": lambda np: np.longdouble,
    "singlecomplex": lambda np: np.complex64,
    "cfloat": lambda np: np.complex128,
    "longcomplex": lambda np: np.clongdouble,
    "clongfloat": lambda np: np.clongdouble,
    # Constants removed in NumPy 2.0
    "NaN": lambda np: float(np.nan),
    "NAN": lambda np: float(np.nan),
    "Inf": lambda np: float(np.inf),
    "Infinity": lambda np: float(np.inf),
    "PINF": lambda np: float(np.inf),
    "NINF": lambda np: float(-np.inf),
    "PZERO": lambda np: 0.0,
    "NZERO": lambda np: -0.0,
    "infty": lambda np: float(np.inf),
    # Function aliases removed in NumPy 2.0
    "product": lambda np: np.prod,
    "cumproduct": lambda np: np.cumprod,
    "row_stack": lambda np: np.vstack,
    "in1d": lambda np: np.isin,
    "trapz": lambda np: np.trapezoid,
    "alltrue": lambda np: np.all,
    "sometrue": lambda np: np.any,
    "round_": lambda np: np.round,
    "msort": _make_msort,
    "mat": lambda np: np.asmatrix,
    "asfarray": _make_asfarray,
    "find_common_type": _make_find_common_type,
    "issubsctype": _make_issubsctype,
}

# Old public/private submodule paths that moved to ``_*_impl`` modules in
# NumPy 2.x. Registered in sys.modules only when the old path no longer
# resolves, so official compatibility modules (when present) win.
_LIB_SUBMODULE_ALIASES = {
    "function_base": "numpy.lib._function_base_impl",
    "arraysetops": "numpy.lib._arraysetops_impl",
    "type_check": "numpy.lib._type_check_impl",
    "shape_base": "numpy.lib._shape_base_impl",
    "polynomial": "numpy.lib._polynomial_impl",
    "twodim_base": "numpy.lib._twodim_base_impl",
    "nanfunctions": "numpy.lib._nanfunctions_impl",
    "index_tricks": "numpy.lib._index_tricks_impl",
    "histograms": "numpy.lib._histograms_impl",
    "utils": "numpy.lib._utils_impl",
    "ufunclike": "numpy.lib._ufunclike_impl",
    "emath": "numpy.lib.scimath",
}


def _install_alias_attrs(np) -> list[str]:
    added: list[str] = []
    namespace = vars(np)
    for name, factory in _ALIAS_FACTORIES.items():
        if name in namespace:
            continue
        try:
            value = factory(np)
        except Exception:
            continue
        setattr(np, name, value)
        added.append(name)
    return added


def _install_lib_aliases(np) -> dict[str, str]:
    aliases: dict[str, str] = {}
    try:
        importlib.import_module("numpy.lib")
    except Exception:
        return aliases

    for old, target in _LIB_SUBMODULE_ALIASES.items():
        full_old = f"numpy.lib.{old}"
        try:
            importlib.import_module(full_old)
            continue
        except Exception:
            pass
        try:
            mod = importlib.import_module(target)
        except Exception:
            continue
        sys.modules[full_old] = mod
        try:
            setattr(np.lib, old, mod)
        except Exception:
            pass
        aliases[full_old] = target
    return aliases


def _install_copy_compat(np) -> list[str]:
    if _env_flag("NUMPY2_COMPAT_NO_COPY_SHIM"):
        return []

    wrapped: list[str] = []

    def make_wrapper(orig, name):
        if getattr(orig, "_numpy2_compat_copy_wrapper", False):
            return orig

        def wrapper(*args, **kwargs):
            if kwargs.get("copy") is False:
                try:
                    return orig(*args, **kwargs)
                except ValueError as exc:
                    # NumPy 2.0: np.array(obj, copy=False) raises when a copy
                    # is required; NumPy 1.x copied in that case. Retrying
                    # with copy=None matches the documented migration
                    # (copy=False -> asarray) without changing success paths.
                    if "Unable to avoid copy" not in str(exc):
                        raise
                    retry_kwargs = dict(kwargs)
                    retry_kwargs["copy"] = None
                    return orig(*args, **retry_kwargs)
            return orig(*args, **kwargs)

        wrapper.__name__ = getattr(orig, "__name__", name)
        wrapper.__qualname__ = getattr(orig, "__qualname__", name)
        wrapper.__doc__ = getattr(orig, "__doc__", None)
        wrapper.__module__ = getattr(orig, "__module__", "numpy")
        wrapper.__wrapped__ = orig
        wrapper._numpy2_compat_copy_wrapper = True
        return wrapper

    namespace = vars(np)
    for name in ("array", "asarray", "asanyarray"):
        orig = namespace.get(name)
        if callable(orig) and not getattr(orig, "_numpy2_compat_copy_wrapper", False):
            setattr(np, name, make_wrapper(orig, name))
            wrapped.append(f"numpy.{name}")
    return wrapped


def apply(np_module=None) -> dict:
    """Install the compatibility shim into NumPy (idempotent)."""
    if _env_flag("NUMPY2_COMPAT_DISABLE"):
        print("[numpy2-compat] disabled via NUMPY2_COMPAT_DISABLE", flush=True)
        return {"active": False, "reason": "NUMPY2_COMPAT_DISABLE"}

    if np_module is None:
        import numpy as np_module

    np = np_module
    existing = getattr(np, "_numpy2_compat_stats", None)
    if getattr(np, "_numpy2_compat_version", None) == SHIM_VERSION and existing is not None:
        result = dict(existing)
        result["active"] = True
        result["already_applied"] = True
        return result

    added_aliases = _install_alias_attrs(np)
    lib_aliases = _install_lib_aliases(np)
    copy_wrapped = _install_copy_compat(np)

    stats = {
        "active": True,
        "version": SHIM_VERSION,
        "numpy_version": getattr(np, "__version__", "unknown"),
        "aliases": added_aliases,
        "lib_aliases": lib_aliases,
        "copy_false_wrappers": copy_wrapped,
    }
    setattr(np, "_numpy2_compat_version", SHIM_VERSION)
    setattr(np, "_numpy2_compat_stats", stats)

    print(
        "[numpy2-compat] v{} active on numpy {}: aliases+{}, submodules+{}, "
        "copy_false_compat={}".format(
            SHIM_VERSION,
            stats["numpy_version"],
            len(added_aliases),
            len(lib_aliases),
            "on" if copy_wrapped else "off",
        ),
        flush=True,
    )
    return stats
