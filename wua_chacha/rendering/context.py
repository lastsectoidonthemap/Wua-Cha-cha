"""Attach ModernGL to the current SDL GLX or EGL window context."""

from ctypes import CDLL, c_char_p, c_void_p
from ctypes.util import find_library
import sys

import moderngl


class _EGLLoader:
    def __init__(self) -> None:
        self.lib = CDLL(find_library("EGL") or "libEGL.so.1")
        self.lib.eglGetCurrentContext.restype = c_void_p
        if not self.lib.eglGetCurrentContext():
            raise RuntimeError("SDL did not make an EGL context current")
        self.lib.eglGetProcAddress.argtypes = [c_char_p]
        self.lib.eglGetProcAddress.restype = c_void_p

    def load_opengl_function(self, name: str) -> int:
        return self.lib.eglGetProcAddress(name.encode("ascii")) or 0

    def release(self) -> None:
        pass


def create_window_context(driver: str) -> moderngl.Context:
    if not sys.platform.startswith("linux"):
        return moderngl.create_context(require=330)
    if driver != "wayland":
        try:
            return moderngl.create_context(require=330, libgl=find_library("GL"))
        except Exception as glx_error:
            try:
                return moderngl.create_context(require=330, context=_EGLLoader())
            except Exception as egl_error:
                raise egl_error from glx_error
    return moderngl.create_context(require=330, context=_EGLLoader())
