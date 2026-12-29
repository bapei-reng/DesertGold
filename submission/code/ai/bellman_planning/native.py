"""Build and bind the shared C++17 Bellman solver."""

import ctypes as c
import hashlib
import os
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

SOURCE = Path(__file__).resolve().with_name("horizon_balanced.cpp")


@lru_cache(maxsize=1)
def library():
    folder = SOURCE.parents[2] / "runs" / "bellman_planning" / "native"
    folder.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:20]
    windows = os.name == "nt"
    binary = folder / (f"horizon-{fingerprint}" + (".dll" if windows else ".so"))
    if not binary.is_file():
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            output = Path(temp) / binary.name
            try:
                subprocess.run(
                    ["g++", "-std=c++17", "-O3", "-shared", "-static" if windows else "-fPIC",
                     "-o", str(output), str(SOURCE)],
                    check=True,
                )
            except FileNotFoundError as error:
                raise RuntimeError("Install a C++17-capable g++ and add it to PATH.") from error
            try:
                output.rename(binary)
            except FileExistsError:
                pass  # Another process finished compiling this source.

    lib = c.CDLL(str(binary))
    handle, integer, number = c.c_void_p, c.c_int, c.c_float
    lib.create_policy.argtypes = []
    lib.create_policy.restype = handle
    signatures = (
        (lib.free_policy, [handle]),
        (lib.configure, [handle, c.POINTER(integer), c.POINTER(integer),
                         number, number, number, integer, integer]),
        (lib.reserve, [handle, handle, integer]),
        (lib.pack, [handle, integer, number, c.POINTER(number)]),
        (lib.decide, [handle] + [integer] * 6 + [c.POINTER(number)]),
    )
    for function, arguments in signatures:
        function.argtypes = arguments
        function.restype = None
    return lib
