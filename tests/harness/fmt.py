"""The cases of `harness.fmt`: retry on formatter crash and diagnostic files in one run directory."""

import argparse
import io
import os
import pathlib
import tempfile
from contextlib import redirect_stdout
from unittest import mock

from harness.fmt import cmd_format


def selftest() -> tuple[int, int]:
    """Check the retry and diagnostics with a disposable formatter process."""
    with tempfile.TemporaryDirectory(prefix="harness-fmt-test-") as tmp:
        root = pathlib.Path(tmp)
        julia = root / "julia"
        julia.write_text(
            """#!/usr/bin/env python3
import os
import sys

marker = int(os.environ["FMT_MARKER_FD"])
skiplist = int(os.environ["FMT_SKIPLIST_FD"])
if not os.read(skiplist, 100):
    os.write(marker, b"example/file.jl")
    sys.exit("formatter stopped")
print("would reformat: 1 of 2 tracked files")
"""
        )
        julia.chmod(0o755)
        out = root / "diagnostics"
        out.mkdir()
        env = {"FMT_OUT": str(out), "PATH": os.pathsep.join((tmp, os.environ.get("PATH", os.defpath)))}
        captured = io.StringIO()
        with mock.patch.dict(os.environ, env), redirect_stdout(captured):
            status = cmd_format(argparse.Namespace(apply=False))
        runs = list(out.iterdir())
        ok = False
        if len(runs) == 1:
            run = runs[0]
            log = run / "format-tree.log"
            ok = (
                status == 1
                and str(log) in captured.getvalue()
                and "completed after 2 attempt(s)" in captured.getvalue()
                and "formatter stopped" in log.read_text()
                and (run / "format-skiplist").read_text() == "example/file.jl\n"
                and not (run / "format-marker").exists()
            )
        print(f"{'ok' if ok else 'FAIL'}  format retries and keeps its diagnostics in one run directory")
        return 1, int(not ok)
