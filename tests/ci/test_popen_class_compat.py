"""Root test isolation must retain the Popen class contract on Windows."""

import asyncio
import subprocess
import sys


def test_popen_remains_subclassable():
    class Child(subprocess.Popen):
        pass

    assert issubclass(Child, subprocess.Popen)
    assert asyncio.subprocess.Process is not None


def test_popen_runs_normal_command():
    with subprocess.Popen([sys.executable, "-B", "-c", "print('local')"],
                          stdout=subprocess.PIPE, text=True) as process:
        out, _ = process.communicate(timeout=10)
    assert process.returncode == 0 and out.strip() == "local"


def test_only_make_command_is_rewritten(monkeypatch):
    import conftest

    monkeypatch.setattr(conftest.os, "name", "nt")
    assert conftest._rewrite_windows_make(["make", "test"]) == [
        sys.executable, "-m", "tools.make_compat", "test"]
    assert conftest._rewrite_windows_make(["other", "make"]) == ["other", "make"]
