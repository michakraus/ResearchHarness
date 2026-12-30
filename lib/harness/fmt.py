"""Run githooks/format-tree.jl until it completes, and skip each file on which JuliaFormatter
crashes.

    harness format [--apply]

JuliaFormatter can take the whole Julia process down on a pathological file — not a catchable
exception. format-tree.jl records the file it is about to touch in a marker; when the process
dies, this moves that file into the skip list and resumes. The skip list that remains at the end
names the files that JuliaFormatter cannot format, which is worth keeping. The marker,
the skip list and the log go in a private run directory under $FMT_OUT, else $TMPDIR.

The dry run counts the files that format-tree.jl would reformat, from its summary line.
"""

import argparse
import os
import pathlib
import re
import subprocess
import tempfile
from contextlib import ExitStack
from typing import Protocol, TextIO

from . import REPO, HarnessError, changing, outcome

ATTEMPTS = 40


class Subcommands(Protocol):
    """The `sub` that `register` receives: what `add_subparsers` returns."""

    def add_parser(self, name: str, *, help: str, description: str) -> argparse.ArgumentParser: ...


def _new_diagnostic(directory: int, name: str) -> TextIO:
    return os.fdopen(os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory), "r+")


def cmd_format(args: argparse.Namespace) -> int:
    parent = os.environ.get("FMT_OUT") or tempfile.gettempdir()
    out = pathlib.Path(tempfile.mkdtemp(prefix="harness-format-", dir=parent))
    marker, skiplist, log = "format-marker", out / "format-skiplist", out / "format-tree.log"
    with ExitStack() as stack:
        directory = os.open(out, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, directory)
        log_file = stack.enter_context(_new_diagnostic(directory, log.name))
        skip_file = stack.enter_context(_new_diagnostic(directory, skiplist.name))
        marker_file = stack.enter_context(_new_diagnostic(directory, marker))
        attempt = _format_attempts(args, log, log_file, skip_file, marker_file)
        os.unlink(marker, dir_fd=directory)
        log_file.seek(0)
        skip_file.seek(0)
        last = log_file.read().rsplit("---------- attempt", maxsplit=1)[-1]
        skipped = skip_file.read().split()
    print(f"\ncompleted after {attempt} attempt(s)\nlog:      {log}")
    if skipped:
        print(f"files JuliaFormatter could not handle ({skiplist}):")
        for f in skipped:
            print("    " + f)
    print("\n".join(last.splitlines()[-6:]))
    m = re.search(r"(?:would reformat|reformatted): (\d+) of", last)
    if not m:
        raise HarnessError(f"format-tree.jl printed no summary — see {log}")
    return outcome(args, int(m.group(1)))


def _format_attempts(
    args: argparse.Namespace, log: pathlib.Path, log_file: TextIO, skip_file: TextIO, marker_file: TextIO
) -> int:
    marker_fd, skip_fd = marker_file.fileno(), skip_file.fileno()
    env = dict(os.environ, FMT_MARKER_FD=str(marker_fd), FMT_SKIPLIST_FD=str(skip_fd))
    command = ["julia", str(REPO / "githooks" / "format-tree.jl")]
    command += ["--apply"] if args.apply else []
    for attempt in range(1, ATTEMPTS + 1):
        log_file.write(f"\n---------- attempt {attempt} ----------\n")
        log_file.flush()
        skip_file.seek(0)
        rc = subprocess.run(  # no timeout: a Julia format run of the whole tree, a long run
            command,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            env=env,
            pass_fds=(marker_fd, skip_fd),
            check=False,
        ).returncode
        if rc == 0:
            return attempt
        marker_file.seek(0)
        bad = marker_file.read().strip()
        if not bad:
            raise HarnessError(f"died with rc={rc} and no marker — see {log}")
        print(f"CRASHED on {bad} (rc={rc}) — skipping it and resuming")
        skip_file.seek(0, os.SEEK_END)
        skip_file.write(bad + "\n")
        skip_file.flush()
        marker_file.seek(0)
        marker_file.truncate()
    raise HarnessError(f"too many crashes ({ATTEMPTS}) — see {log}")


def register(sub: Subcommands) -> None:
    changing(
        sub.add_parser(
            "format",
            help="run JuliaFormatter over the tracked .jl files of Packages/ and Experiments/",
            description="Run JuliaFormatter over the tracked .jl files of Packages/ and "
            "Experiments/, and skip each file on which JuliaFormatter crashes. Without "
            "--apply it counts the files that would change and exits 1 when there is "
            "one; --apply rewrites them.",
        )
    ).set_defaults(run=cmd_format)
