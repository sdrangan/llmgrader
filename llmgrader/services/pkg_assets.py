"""Which files of a solution package ``/c/<id>/pkg_assets/`` may serve.

The package directory holds what students may see -- the figures a question
shows -- beside what they must not: every unit XML (solutions, rubrics,
grading notes), ``llmgrader_config.xml`` and ``package_info.json``.  The route
used to hand any path under the package to ``send_from_directory``, which
stops directory traversal but not a request for ``unit1_calculus.xml``.

So the route serves an allowlist, built from the package itself:

* every ``<assets>`` destination in the package's ``llmgrader_config.xml``,
  a directory (everything under it) or a single file, of any type;
* the ``<stem>_images/`` directories ``create_soln_pkg`` copies a unit's
  ``images/`` folder to, and the same under ``mcp_materials/units/`` for the
  course MCP's own units.

Anything else is a 404.  On top of that, a file the package uses as a unit,
or as its config or version record, is refused even when an ``<assets>``
destination happens to cover it: an asset mapped onto the package root
must not re-open the hole.  So is a lab's reference documents' folder, which can
hold the worked solution's code.
"""

from __future__ import annotations

import os
import posixpath
import threading
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from llmgrader.services.lab_documents import DOCUMENTS_DIR

CONFIG_NAME = "llmgrader_config.xml"
PACKAGE_INFO_NAME = "package_info.json"
IMAGES_SUFFIX = "_images"
MCP_UNITS_PREFIX = "mcp_materials/units/"


def normalize(filename: str) -> str | None:
    """*filename* as a clean relative POSIX path, or None if it escapes."""
    text = (filename or "").replace("\\", "/")
    if not text or text.startswith("/") or (len(text) > 1 and text[1] == ":"):
        return None
    clean = posixpath.normpath(text)
    if clean in (".", "") or clean == ".." or clean.startswith("../"):
        return None
    return clean


@dataclass(frozen=True)
class AssetPolicy:
    """The allowlist for one package, as read from its config."""

    asset_dirs: tuple[str, ...]
    asset_files: frozenset[str]
    protected: frozenset[str]

    def allows(self, filename: str) -> bool:
        rel = normalize(filename)
        if rel is None or rel in self.protected:
            return False
        # By folded case: Windows would open Unit_Documents too.
        if rel.split("/")[0].lower() == DOCUMENTS_DIR:
            return False
        if rel in self.asset_files:
            return True
        if any(rel.startswith(d + "/") for d in self.asset_dirs):
            return True
        return _is_images_path(rel)


def _is_images_path(rel: str) -> bool:
    """``<stem>_images/...`` at the root, or under ``mcp_materials/units/``."""
    rest = rel[len(MCP_UNITS_PREFIX):] if rel.startswith(MCP_UNITS_PREFIX) else rel
    head, sep, tail = rest.partition("/")
    return bool(sep and tail) and head.endswith(IMAGES_SUFFIX) and len(head) > len(IMAGES_SUFFIX)


def build_policy(soln_pkg: str) -> AssetPolicy:
    """Read *soln_pkg*'s config into an AssetPolicy.

    A missing or unreadable config yields a policy with no declared assets:
    the ``_images`` folders still serve, nothing else does.
    """
    asset_dirs: list[str] = []
    asset_files: set[str] = set()
    protected = {CONFIG_NAME, PACKAGE_INFO_NAME}

    config_path = os.path.join(soln_pkg, CONFIG_NAME)
    try:
        root = ET.parse(config_path).getroot()
    except (OSError, ET.ParseError):
        root = None

    if root is not None:
        for unit in root.findall("./units/unit"):
            dest = normalize((unit.findtext("destination") or "").strip())
            if dest:
                protected.add(dest)
        for asset in root.findall("./assets/asset"):
            dest = normalize((asset.findtext("destination") or "").strip())
            if not dest:
                # Empty, '.', or escaping: never a licence to serve the root.
                continue
            full = os.path.join(soln_pkg, *dest.split("/"))
            if os.path.isfile(full):
                asset_files.add(dest)
            else:
                asset_dirs.append(dest)

    return AssetPolicy(tuple(asset_dirs), frozenset(asset_files), frozenset(protected))


_cache: dict[str, tuple[float | None, AssetPolicy]] = {}
_cache_lock = threading.Lock()


def policy_for(soln_pkg: str) -> AssetPolicy:
    """The policy for *soln_pkg*, rebuilt when its config changes.

    An upload swaps the package directory in place, so the cache is keyed on
    the config's mtime as well as the path.
    """
    try:
        mtime: float | None = os.stat(os.path.join(soln_pkg, CONFIG_NAME)).st_mtime_ns
    except OSError:
        mtime = None
    with _cache_lock:
        hit = _cache.get(soln_pkg)
        if hit is not None and hit[0] == mtime:
            return hit[1]
    policy = build_policy(soln_pkg)
    with _cache_lock:
        _cache[soln_pkg] = (mtime, policy)
    return policy


def is_servable(soln_pkg: str, filename: str) -> bool:
    return policy_for(soln_pkg).allows(filename)
