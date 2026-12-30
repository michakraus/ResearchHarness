"""The cases of `harness.dotfiles_kit`: the dry-run list, `--apply` writes, `DEST` refusals,
symlink escapes, malformed kits, and the harness's own kit on an empty source."""

import argparse
import contextlib
import io
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from dataclasses import dataclass

from harness import REPO, HarnessError
from harness.dotfiles_kit import KIT, applied_source, dotfiles_kit

type Check = Callable[[object, str], None]


@dataclass(frozen=True)
class _Fixture:
    tmp: pathlib.Path
    home: pathlib.Path
    kit: pathlib.Path
    dest: pathlib.Path
    files: dict[str, bytes]


def attempt(
    dest: pathlib.Path | str,
    kit: pathlib.Path,
    home: pathlib.Path,
    *,
    apply: bool = False,
) -> tuple[int, str, str]:
    """(exit status, stdout, the error text or '')."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            code, error = (
                dotfiles_kit(argparse.Namespace(dest=str(dest), apply=apply), kit=kit, home=home),
                "",
            )
        except HarnessError as e:
            code, error = 2, str(e)
    return code, out.getvalue(), error


def listed(stdout: str) -> set[str]:
    """The paths that a run lists, the first word of each line that has a status."""
    return {
        line.split()[0]
        for line in stdout.splitlines()
        if line.split()[1:2] in (["MISSING"], ["DIFFERS"], ["MODE"])
    }


def tree(root: pathlib.Path) -> dict[str, tuple[bytes, bool]]:
    """{path: (bytes, executable)} of each file below `root`."""
    return {
        str(p.relative_to(root)): (p.read_bytes(), bool(p.stat().st_mode & stat.S_IXUSR))
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _core_cases(
    check: Check,
    dest: pathlib.Path,
    kit: pathlib.Path,
    home: pathlib.Path,
    files: dict[str, bytes],
) -> None:
    # An empty source: the dry run lists every file, --apply copies them, and the dry run after
    # it lists nothing.
    before = tree(dest)
    code, out, _ = attempt(dest, kit, home)
    check(
        code == 1 and listed(out) == set(files) and tree(dest) == before,
        "an empty source: the dry run lists every file of kit.toml and exits 1, writing nothing: "
        f"exit {code}, listed {sorted(listed(out))}",
    )
    code, out, _ = attempt(dest, kit, home, apply=True)
    check(
        code == 0 and tree(dest) == {k: v for k, v in tree(kit).items() if k in files},
        f"--apply writes each file with its bytes and execute bit, and exits 0: exit {code}",
    )
    code, out, _ = attempt(dest, kit, home)
    check(
        code == 0 and listed(out) == set(),
        f"the dry run after --apply exits 0 and lists nothing: exit {code}, listed {sorted(listed(out))}",
    )

    # A changed code file, a code file with the other execute bit, a changed seed file, and a
    # file that kit.toml does not name.
    (dest / "code" / "a.sh").write_bytes(b"echo changed\n")
    (dest / "code" / "b").chmod(0o755)
    (dest / "seed" / "data.toml").write_bytes(b"k = 2\n")
    (dest / "mine.txt").write_bytes(b"private\n")
    (dest / "seed" / "new.toml").unlink()
    code, out, _ = attempt(dest, kit, home)
    check(
        code == 1 and listed(out) == {"code/a.sh", "code/b", "seed/new.toml"},
        "the dry run lists a changed code file, a code file whose execute bit differs and a missing seed "
        f"file, and not a changed seed file or a file outside kit.toml: exit {code}, "
        f"listed {sorted(listed(out))}",
    )
    check(
        [line.split()[1] for line in out.splitlines() if line.startswith("code/")] == ["DIFFERS", "MODE"],
        f"the status of a changed code file is DIFFERS, and of one whose execute bit differs MODE: {out!r}",
    )
    code, out, _ = attempt(dest, kit, home, apply=True)
    after = tree(dest)
    check(
        code == 0
        and after["code/a.sh"] == (b"echo a\n", False)
        and after["code/b"] == (b"b\n", False)
        and after["seed/new.toml"] == (b"n = 1\n", False),
        f"--apply restores the code files and the missing seed file: exit {code}",
    )
    check(
        after["seed/data.toml"] == (b"k = 2\n", False) and after["mine.txt"] == (b"private\n", False),
        "--apply never writes a seed file that exists, and leaves a file outside kit.toml as it is",
    )
    code, out, _ = attempt(dest, kit, home)
    check(code == 0, f"the dry run after the second --apply exits 0: exit {code}")


def _special_file_cases(
    check: Check,
    tmp: pathlib.Path,
    dest: pathlib.Path,
    kit: pathlib.Path,
    home: pathlib.Path,
) -> None:
    # A code file that is a symbolic link: a change, and --apply replaces the link, not its target.
    outside = tmp / "outside"
    outside.write_bytes(b"echo a\n")
    (dest / "code" / "a.sh").unlink()
    (dest / "code" / "a.sh").symlink_to(outside)
    code, out, _ = attempt(dest, kit, home)
    check(code == 1 and listed(out) == {"code/a.sh"}, f"a code file that is a link is a change: exit {code}")
    code, out, _ = attempt(dest, kit, home, apply=True)
    check(
        code == 0 and not (dest / "code" / "a.sh").is_symlink() and outside.read_bytes() == b"echo a\n",
        f"--apply replaces the link with the file and leaves the link's target alone: exit {code}",
    )
    # A directory at a code file's path: a change, which --apply cannot write.
    (dest / "code" / "b").unlink()
    (dest / "code" / "b").mkdir()
    code, out, _ = attempt(dest, kit, home)
    check(
        code == 1 and listed(out) == {"code/b"},
        f"a directory at a code file's path is a change: exit {code}",
    )
    code, out, error = attempt(dest, kit, home, apply=True)
    check(
        code == 2 and "code/b" in error and "\n" not in error,
        f"--apply on a directory at a code file's path exits 2 with one line that names it: "
        f"{code}, {error!r}",
    )
    (dest / "code" / "b").rmdir()
    (dest / "code" / "b").write_bytes(b"b\n")
    # A FIFO at a code file's path: a change, which --apply refuses rather than open it. Each run
    # is a process of its own with a timeout, so that a write that blocks fails the case and
    # does not stop the selftest.
    os.mkfifo(dest / "code" / "b.fifo")
    (dest / "code" / "b").unlink()
    (dest / "code" / "b.fifo").rename(dest / "code" / "b")
    for apply in (False, True):
        try:
            p = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import sys; sys.path.insert(0, sys.argv[1]); "
                    "import argparse, pathlib; from harness import HarnessError, dotfiles_kit as d\n"
                    "try: sys.exit(d.dotfiles_kit(argparse.Namespace(dest=sys.argv[2], "
                    "apply=sys.argv[3] == '1'), kit=pathlib.Path(sys.argv[4]), "
                    "home=pathlib.Path(sys.argv[5])))\n"
                    "except HarnessError as e: print(e, file=sys.stderr); sys.exit(2)",
                    str(REPO / "lib"),
                    str(dest),
                    "1" if apply else "0",
                    str(kit),
                    str(home),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            fifo_code: int | None = p.returncode
            out, error = p.stdout, p.stderr.strip()
        except subprocess.TimeoutExpired:
            fifo_code, out, error = None, "", "a hang of 20 s"
        want = (
            (fifo_code == 2 and "code/b" in error and "\n" not in error)
            if apply
            else (fifo_code == 1 and listed(out) == {"code/b"})
        )
        check(
            want and stat.S_ISFIFO((dest / "code" / "b").lstat().st_mode),
            f"{'--apply' if apply else 'the dry run'} on a FIFO at a code file's path "
            f"{'exits 2 with one line that names it' if apply else 'lists it'} and leaves it: "
            f"exit {fifo_code}, {error!r}",
        )
    (dest / "code" / "b").unlink()
    (dest / "code" / "b").write_bytes(b"b\n")
    # A code file that cannot be read: the dry run and --apply exit 2 with one line that names it.
    (dest / "code" / "x.sh").chmod(0o000)
    if not os.access(dest / "code" / "x.sh", os.R_OK):
        for apply in (False, True):
            code, out, error = attempt(dest, kit, home, apply=apply)
            check(
                code == 2 and "code/x.sh" in error and "\n" not in error,
                f"{'--apply' if apply else 'the dry run'} on a code file that cannot be read exits 2 with "
                f"one line that names it: exit {code}, {error!r}",
            )
    (dest / "code" / "x.sh").chmod(0o755)
    # A seed file that is a link with no target exists: --apply writes neither it nor its target.
    (dest / "seed" / "new.toml").unlink()
    (dest / "seed" / "new.toml").symlink_to(tmp / "nowhere")
    code, out, _ = attempt(dest, kit, home, apply=True)
    check(
        code == 0 and listed(out) == set() and not (tmp / "nowhere").exists(),
        f"a seed file that is a link with no target is left as it is: exit {code}, "
        f"listed {sorted(listed(out))}",
    )


def _symlink_escape_cases(check: Check, fx: _Fixture) -> None:
    tmp, dest, kit, home, files = fx.tmp, fx.dest, fx.kit, fx.home, fx.files
    # A directory of DEST that is a symbolic link out of DEST: the dry run and --apply exit 2
    # with one line that names the file, before the first write. The seed directory comes after
    # the code files, so a check made file by file would write the code files first.
    outdir = tmp / "outdir"
    outdir.mkdir()
    (tmp / "pre-x" / "code").mkdir(parents=True)
    (tmp / "deep" / "d").mkdir(parents=True)
    escape_cases: tuple[tuple[str, str, pathlib.Path | str, str], ...] = (
        ("out-code", "code", outdir, "code/"),
        ("out-seed", "seed", outdir, "seed/"),
        ("out-dangling", "code", tmp / "nowhere-dir", "code/"),
        ("out-dotdot", "code", "..", "code/"),
        ("pre", "code", tmp / "pre-x" / "code", "code/"),
        ("out-loop", "code", "code", "code/"),
    )
    for name, link, to, word in escape_cases:
        d = tmp / name
        d.mkdir()
        (d / link).symlink_to(to)
        for apply in (False, True):
            before = tree(tmp)
            code, out, error = attempt(d, kit, home, apply=apply)
            check(
                code == 2
                and word in error
                and "\n" not in error
                and listed(out) == set()
                and tree(tmp) == before
                and not (tmp / "nowhere-dir").exists(),
                f"{'--apply' if apply else 'the dry run'} on {name}, whose {link} links to {to}, exits 2 "
                f"with one line that names the file and writes nothing: exit {code}, {error!r}, "
                f"listed {sorted(listed(out))}",
            )
    bad = tmp / "deep" / "kit"
    (bad / "code").mkdir(parents=True)
    (bad / "code" / "b").write_bytes(b"b\n")
    (tmp / "deep" / "escape").write_bytes(b"e\n")
    (bad / "kit.toml").write_text('[files]\n"code/b" = "code"\n"../escape" = "code"\n')
    code, out, error = attempt(tmp / "deep" / "d", bad, home, apply=True)
    check(
        code == 2 and "escape" in error and not any((tmp / "deep" / "d").iterdir()),
        f"a kit.toml entry with .. out of DEST exits 2 and writes nothing: exit {code}, {error!r}",
    )
    nest = tmp / "nest"
    (nest / "n" / "m").mkdir(parents=True)
    (nest / "n" / "m" / "f").write_bytes(b"f\n")
    (nest / "kit.toml").write_text('[files]\n"n/m/f" = "code"\n')
    d = tmp / "out-nest"
    d.mkdir()
    (d / "n").symlink_to("n")
    code, out, error = attempt(d, nest, home, apply=True)
    check(
        code == 2 and "n/m/f" in error and "loop" in error and "\n" not in error,
        f"a loop of links two directories above a file exits 2 with one line that names the file: "
        f"exit {code}, {error!r}",
    )
    # A directory that links inside DEST, and a DEST that is itself a link: the files stay inside.
    d = tmp / "inner"
    (d / "real").mkdir(parents=True)
    (d / "code").symlink_to("real")
    code, out, _ = attempt(d, kit, home)
    check(
        code == 1 and listed(out) == set(files),
        f"a directory that links inside DEST is no refusal: exit {code}",
    )
    code, out, _ = attempt(d, kit, home, apply=True)
    check(
        code == 0 and (d / "real" / "a.sh").read_bytes() == b"echo a\n",
        f"--apply writes through a directory that links inside DEST: exit {code}",
    )
    (tmp / "dest-link").symlink_to(dest)
    code, out, error = attempt(tmp / "dest-link", kit, home)
    check(
        code == 0,
        f"a DEST that is a link to a directory: the files stay inside its target: exit {code}, {error!r}",
    )


def _dest_refusal_cases(
    check: Check,
    tmp: pathlib.Path,
    kit: pathlib.Path,
    home: pathlib.Path,
) -> None:
    # The refusals of DEST, each before any write: not a directory, or the applied source by
    # its resolved path.
    applied = applied_source(home)
    (applied / "sub").mkdir(parents=True)
    (tmp / "link").symlink_to(applied)
    (tmp / "link-sub").symlink_to(applied / "sub")
    (tmp / "file").write_text("x\n")
    refusals: tuple[tuple[str, pathlib.Path | str], ...] = (
        ("a missing DEST", tmp / "missing"),
        ("a DEST that is a file", tmp / "file"),
        ("the applied source", applied),
        ("a directory below the applied source", applied / "sub"),
        ("a link to the applied source", tmp / "link"),
        ("a link to a directory below the applied source", tmp / "link-sub"),
        ("the applied source through ..", applied / "sub" / ".."),
        ("the applied source as a relative path", os.path.relpath(applied)),
    )
    for label, target in refusals:
        for apply in (False, True):
            before = tree(tmp)
            code, _, error = attempt(target, kit, home, apply=apply)
            check(
                code == 2 and error and "\n" not in error and tree(tmp) == before,
                f"{'--apply' if apply else 'the dry run'} on {label} exits 2 with one line and writes "
                f"nothing: exit {code}, {error!r}",
            )
    # Another spelling of the applied source that names the same directory: a case variant on a
    # file system that ignores case, and the macOS firmlink below /System/Volumes/Data.
    realtmp = pathlib.Path(os.path.realpath(applied))
    spellings = [
        (applied.parent / "CHEZMOI", "a case variant of the applied source"),
        (pathlib.Path("/System/Volumes/Data" + str(realtmp)), "the applied source by its firmlink"),
    ]
    for target_path, label in spellings:
        if not target_path.is_dir():
            continue
        for sub in (target_path, target_path / "sub"):
            code, _, error = attempt(sub, kit, home)
            check(
                code == 2 and "applied" in error,
                f"{label}{' and below it' if sub != target_path else ''} exits 2: exit {code}, {error!r}",
            )
    (tmp / "home-link").symlink_to(home)
    code, _, error = attempt(applied, kit, tmp / "home-link")
    check(
        code == 2,
        f"the applied source, with a home directory that is a link, exits 2: exit {code}, {error!r}",
    )
    code, _, error = attempt(applied, kit, home)
    check(
        code == 2 and "applied" in error and "merge request" in error,
        f"the refusal of the applied source says why: {error!r}",
    )
    other = tmp / "chezmoi"
    other.mkdir()
    code, _, error = attempt(other, kit, home)
    check(code == 1, f"a source named chezmoi elsewhere is not the applied source: exit {code}, {error!r}")


def _bad_kit_and_cli_cases(
    check: Check,
    tmp: pathlib.Path,
    dest: pathlib.Path,
    home: pathlib.Path,
) -> None:
    # A kit.toml that names a file the kit lacks, or that cannot be read as the table of the kit.
    for label, table, word in (
        ("a file that the kit lacks", b'[files]\n"code/gone" = "code"\n', "code/gone"),
        ("an unknown class", b'[files]\n"code/b" = "other"\n', "other"),
        ("no [files] table", b"x = 1\n", "[files]"),
        ("not TOML", b"[files\n", "cannot be read"),
        ("not UTF-8", b"[files]\n# \xff\n", "cannot be read"),
    ):
        bad = tmp / "bad"
        bad.mkdir(exist_ok=True)
        (bad / "code").mkdir(exist_ok=True)
        (bad / "code" / "b").write_bytes(b"b\n")
        (bad / "kit.toml").write_bytes(table)
        code, _, error = attempt(dest, bad, home)
        check(
            code == 2 and word in error and "\n" not in error,
            f"a kit.toml with {label} exits 2 with one line that names it: exit {code}, {error!r}",
        )
    (tmp / "bad" / "kit.toml").unlink()
    code, _, error = attempt(dest, tmp / "bad", home)
    check(
        code == 2 and "kit.toml" in error and "\n" not in error,
        f"a kit with no kit.toml exits 2 with one line that names it: exit {code}, {error!r}",
    )

    # The kit of the harness, through the command: every file of kit.toml, on an empty source.
    empty = tmp / "empty"
    empty.mkdir()
    env = {**os.environ, "HOME": str(home)}
    p = subprocess.run(
        [sys.executable, str(REPO / "bin" / "harness"), "dotfiles-kit", str(empty)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=60,
    )
    names = set(tomllib.loads((KIT / "kit.toml").read_text())["files"])
    check(
        p.returncode == 1 and listed(p.stdout) == names and not any(empty.iterdir()),
        f"harness dotfiles-kit on an empty source lists the {len(names)} files of the harness's kit.toml "
        f"and exits 1: exit {p.returncode}, listed {len(listed(p.stdout))}, {p.stderr.strip()[-300:]!r}",
    )


def selftest() -> tuple[int, int]:
    """The subcommand on a scratch kit and scratch destinations: the list of the dry run, the
    writes of `--apply`, the refusals of `DEST`, and the kit of the harness on an empty source."""
    results: list[bool] = []

    def check(ok: object, label: str) -> None:
        results.append(bool(ok))
        print(f"{'ok ' if ok else 'BAD'}  dotfiles-kit: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-dotfiles-kit-") as raw_tmp:
        tmp = pathlib.Path(raw_tmp)
        home, kit = tmp / "home", tmp / "kit"
        files = {
            "code/a.sh": b"echo a\n",
            "code/b": b"b\n",
            "code/x.sh": b"echo x\n",
            "seed/data.toml": b"k = 1\n",
            "seed/new.toml": b"n = 1\n",
        }
        for rel, data in files.items():
            (kit / rel).parent.mkdir(parents=True, exist_ok=True)
            (kit / rel).write_bytes(data)
        (kit / "code" / "x.sh").chmod(0o755)
        (kit / "not-in-kit").write_text("never copied\n")
        (kit / "kit.toml").write_text(
            '[files]\n"code/a.sh" = "code"\n"code/b" = "code"\n"code/x.sh" = "code"\n'
            '"seed/data.toml" = "seed"\n"seed/new.toml" = "seed"\n'
        )
        home.mkdir()
        dest = tmp / "dest"
        dest.mkdir()
        fx = _Fixture(tmp, home, kit, dest, files)
        _core_cases(check, dest, kit, home, files)
        _special_file_cases(check, tmp, dest, kit, home)
        _symlink_escape_cases(check, fx)
        _dest_refusal_cases(check, tmp, kit, home)
        _bad_kit_and_cli_cases(check, tmp, dest, home)
    return len(results), results.count(False)
