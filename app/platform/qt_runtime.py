import ctypes
import os
import sys
from pathlib import Path


def prepare_qt_runtime() -> None:
    """Preload Windows ICU before Qt, avoiding conflicting Conda DLLs."""
    if sys.platform != "win32":
        return

    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    system_icu = system_root / "System32" / "icuuc.dll"
    if system_icu.is_file():
        ctypes.WinDLL(str(system_icu))
