"""Synthetic checks for Windows Popen compatibility and import order."""

import os
from pathlib import Path
import subprocess
import sys
import textwrap

import pytest

import conftest


def test_wrapped_initializer_forwards_arguments(monkeypatch):
    calls = []
    instance = object()

    def original(self, args, *positional, **keyword):
        calls.append((self, args, positional, keyword))

    monkeypatch.setattr(conftest, "_rewrite_windows_make", lambda args: ["rewritten", *args])
    wrapped = conftest._wrap_popen_init(original)
    wrapped(instance, ["make", "test"], 0, stdout=subprocess.PIPE)
    assert calls == [(instance, ["rewritten", "make", "test"], (0,), {"stdout": subprocess.PIPE})]
    assert wrapped.__wrapped__ is original


@pytest.mark.skipif(os.name != "nt", reason="Windows asyncio subprocess implementation")
def test_windows_asyncio_imported_before_conftest():
    # A fresh interpreter guarantees asyncio's Windows subclass predates the patch.
    code = textwrap.dedent("""
        import asyncio
        import asyncio.windows_utils
        import subprocess
        import sys

        original_class = subprocess.Popen
        import conftest

        assert subprocess.Popen is original_class
        assert issubclass(asyncio.windows_utils.Popen, original_class)
        rewrite = conftest._rewrite_windows_make
        seen = []

        def synthetic(args):
            result = rewrite(args)
            if result != args:
                assert result == [sys.executable, "-m", "tools.make_compat", "test"]
                seen.append(args)
                return [sys.executable, "-B", "-c", "print('synthetic')"]
            return result

        conftest._rewrite_windows_make = synthetic
        with subprocess.Popen(["make", "test"], stdout=subprocess.PIPE, text=True) as p:
            out, _ = p.communicate(timeout=10)
        assert p.returncode == 0 and out.strip() == "synthetic"
        assert subprocess.run(["make", "test"], capture_output=True, text=True,
                              timeout=10).stdout.strip() == "synthetic"

        async def check():
            p = await asyncio.create_subprocess_exec(
                "make", "test", stdout=asyncio.subprocess.PIPE)
            out, _ = await asyncio.wait_for(p.communicate(), 10)
            assert p.returncode == 0 and out.strip() == b"synthetic"

        asyncio.run(check())
        assert any(isinstance(args, tuple) for args in seen)
    """)
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=Path(conftest.__file__).resolve().parent,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_popen_remains_subclassable_and_runs():
    class Child(subprocess.Popen):
        pass

    assert issubclass(Child, subprocess.Popen)
    with Child([sys.executable, "-B", "-c", "print('local')"],
               stdout=subprocess.PIPE, text=True) as process:
        out, _ = process.communicate(timeout=10)
    assert process.returncode == 0 and out.strip() == "local"


def test_only_make_command_is_rewritten(monkeypatch):
    monkeypatch.setattr(conftest.os, "name", "nt")
    assert conftest._rewrite_windows_make(["make", "test"]) == [
        sys.executable, "-m", "tools.make_compat", "test"]
    assert conftest._rewrite_windows_make(["other", "make"]) == ["other", "make"]
