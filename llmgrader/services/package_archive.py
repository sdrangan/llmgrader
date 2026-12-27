"""Unpacking an uploaded course package, without trusting it.

Every route that takes a package comes through :func:`extract_package`: Add
Course, Load Course Package, and the upload token's address
(``plans/portal_repo.md``, 5.0).
"""

from __future__ import annotations

import os
import shutil
import stat
import zipfile
import zlib
from pathlib import Path

# hwdesign, the largest course so far, is 40 MB zipped and 54 MB unpacked.
MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_UNPACKED_BYTES = 600 * 1024 * 1024
MAX_FILES = 10_000

_CHUNK = 1 << 20


class ArchiveError(Exception):
    """An archive that must not, or cannot, be unpacked."""


def _unsafe(info: zipfile.ZipInfo) -> bool:
    # orig_filename: zipfile rewrites the name it shows, and stops at a NUL.
    for name in (info.orig_filename, info.filename):
        path = name.replace("\\", "/")
        parts = path.split("/")
        if (not path or path.startswith("/") or ".." in parts or ":" in path
                or any(ord(ch) < 0x20 for ch in path)):
            return True
    mode = info.external_attr >> 16
    kind = stat.S_IFMT(mode)
    return kind not in (0, stat.S_IFREG, stat.S_IFDIR)     # a link or a device


def extract_package(archive_path: str | Path, destination: str | Path, *,
                    max_unpacked: int | None = None, max_files: int | None = None) -> None:
    """Unpack *archive_path* into *destination*, or raise :class:`ArchiveError`.

    Names and declared sizes are checked before anything is written.  The size
    is counted again while unpacking, since a zip can misstate it.
    """
    max_unpacked = MAX_UNPACKED_BYTES if max_unpacked is None else max_unpacked
    max_files = MAX_FILES if max_files is None else max_files
    too_big = f"The package unpacks to more than {max_unpacked // (1024 * 1024)} MB."
    if os.path.getsize(archive_path) > MAX_ARCHIVE_BYTES:
        raise ArchiveError(f"The package is larger than {MAX_ARCHIVE_BYTES // (1024 * 1024)} MB.")
    os.makedirs(destination, exist_ok=True)
    root = Path(destination).resolve()
    try:
        with zipfile.ZipFile(archive_path) as archive:
            members = archive.infolist()
            if len(members) > max_files:
                raise ArchiveError(f"The package holds more than {max_files} files.")
            for info in members:
                if _unsafe(info):
                    raise ArchiveError(f"The package holds an unsafe path: {info.filename!r}.")
            if sum(info.file_size for info in members) > max_unpacked:
                raise ArchiveError(too_big)

            written = 0
            for info in members:
                target = (root / info.filename).resolve()
                if not target.is_relative_to(root):
                    raise ArchiveError(f"The package holds an unsafe path: {info.filename!r}.")
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, open(target, "wb") as out:
                    while chunk := source.read(_CHUNK):
                        written += len(chunk)
                        if written > max_unpacked:
                            raise ArchiveError(too_big)
                        out.write(chunk)
    except ArchiveError:
        shutil.rmtree(root, ignore_errors=True)
        raise
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError,
            RuntimeError, ValueError) as exc:
        # RuntimeError: an encrypted member.  NotImplementedError: an unknown
        # compression method.
        shutil.rmtree(root, ignore_errors=True)
        raise ArchiveError("Uploaded file is not a valid zip file.") from exc
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
