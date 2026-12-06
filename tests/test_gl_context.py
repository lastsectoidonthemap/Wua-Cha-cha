from unittest.mock import Mock, call

import pytest

from wua_chacha.rendering import context


@pytest.mark.parametrize("driver", ["wayland", "x11"])
def test_linux_egl_loader_attaches_to_existing_sdl_context(monkeypatch, driver):
    monkeypatch.setattr(context.sys, "platform", "linux")
    monkeypatch.setattr(context, "find_library", lambda name: "libGL.so.1")
    loader, window_context = object(), object()
    monkeypatch.setattr(context, "_EGLLoader", lambda: loader)
    create = Mock(side_effect=[window_context] if driver == "wayland" else [Exception("not GLX"), window_context])
    monkeypatch.setattr(context.moderngl, "create_context", create)

    assert context.create_window_context(driver) is window_context
    egl = call(require=330, context=loader)
    assert create.call_args_list == ([egl] if driver == "wayland" else [call(require=330, libgl="libGL.so.1"), egl])
