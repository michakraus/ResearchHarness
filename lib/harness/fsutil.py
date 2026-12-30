"""The writer of a private file: `write_private` gives a file its mode from its first byte.

`write_bytes` followed by `chmod` leaves a new file readable under the umask's mode until the
`chmod`, and leaves an existing file's mode as it was. `write_private` creates a temporary name
beside the file with `os.open`, `O_CREAT | O_EXCL` and the mode, sets that exact mode on the empty
file, writes the bytes, and moves the file into place with `Path.replace`, which is `os.replace`.
Any failure removes the temporary name. So no file that holds the bytes has a mode with more bits
than the mode at any moment, whatever the umask, an existing file ends with the mode, and a symlink
at the path is replaced, not written through.
"""

import contextlib
import os
import pathlib
import secrets
from typing import Protocol

from . import HarnessError

type FilePath = str | os.PathLike[str]


def write_private(path: FilePath, data: bytes, mode: int = 0o600) -> None:
    """Write `data` to the file at `path` with the permission bits `mode`. Any failure removes the
    temporary name; an OSError, a NUL character in the path and a path that names no file raise
    HarnessError with the path."""
    target = pathlib.Path(path)
    if not target.name:
        raise HarnessError(f"cannot write {os.fspath(path)!r}: the path names no file")
    # 40 characters of the name are at most 160 bytes, so the temporary name fits where the name does.
    temporary = target.with_name(f".{target.name[:40]}.{secrets.token_hex(8)}.tmp")
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, mode)
    except OSError as e:
        raise HarnessError(f"cannot write {target}: {e.strerror}") from None
    except ValueError as e:  # a NUL character in the path
        raise HarnessError(f"cannot write {target}: {e}") from None
    try:
        with os.fdopen(fd, "wb") as f:
            # The umask narrows the mode of os.open; fchmod sets it whole, before any byte is in.
            os.fchmod(f.fileno(), mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        temporary.replace(target)
    except OSError as e:
        raise HarnessError(f"cannot write {target}: {e.strerror}") from None
    finally:
        # After the replace the temporary name is gone; after any failure it goes here.
        with contextlib.suppress(FileNotFoundError):
            temporary.unlink()


class Case(Protocol):
    """The recorder of one case: its label and its verdict."""

    def __call__(self, label: str, *, ok: bool) -> None: ...
