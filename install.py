"""Forge extension installer hook: intentionally does not touch pip.

The shim runs at webui script-load time (scripts/numpy2_compat.py).
"""


def install():
    try:
        import numpy

        print(
            f"[numpy2-compat] install hook: no pip changes; NumPy {numpy.__version__} "
            "will be shimmed at runtime by scripts/numpy2_compat.py."
        )
    except Exception as exc:  # pragma: no cover - diagnostic only
        print(f"[numpy2-compat] install hook: NumPy check skipped: {exc}")
