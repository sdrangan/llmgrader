"""Free checks an author (or their agent) runs after every edit.

``llmgrader_validate`` sits on this module. It reuses the validation the
portal and ``create_soln_pkg`` already do -- ``UnitParser.validate_unit_text``
and ``UnitParser.validate_course_package_config`` -- and adds the
cross-file checks a loose unit file cannot make on its own:

* every ``<img src>`` in a question or solution, or its slide version, resolves to a file, a
  ``/pkg_assets/...`` path through the course config's ``<assets>`` (or the
  legacy ``images/`` folder beside the unit);
* a lab's reference documents exist, inside the repository, and can be read;
* the unit is listed in the course config at all, since one that is not
  is silently left out of the package.

Nothing here calls a model or writes a file.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

from llmgrader.services import lab_documents
from llmgrader.services.deck_html import fragment_problems, slide_fragment
from llmgrader.services.gradetests import find_course_config
from llmgrader.services.question_refs import slug_clashes, slugify
from llmgrader.services.unit_parser import UnitParser

_IMG_SRC_RE = re.compile(r'<img\b[^>]*\bsrc=["\']([^"\']+)["\']', re.IGNORECASE)
PKG_PREFIX = "/pkg_assets/"


@dataclass
class Report:
    path: Path
    kind: str                      # "unit", "config"
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    config: Path | None = None     # the course config a unit was checked against

    @property
    def ok(self) -> bool:
        return not self.errors


def root_tag(path: Path) -> str | None:
    try:
        for _, elem in ET.iterparse(path, events=("start",)):
            return elem.tag
    except (ET.ParseError, OSError):
        return None
    return None


# ---------------------------------------------------------------- config parts

@dataclass
class _Config:
    path: Path
    units: list[tuple[str, Path, str]]      # (name, source path, destination)
    assets: list[tuple[Path, str]]          # (source path, destination)


def _read_config(config_path: Path) -> _Config | None:
    try:
        root = ET.parse(config_path).getroot()
    except (ET.ParseError, OSError):
        return None
    base = config_path.parent
    units = []
    for u in root.findall("units/unit"):
        name = (u.findtext("name") or "").strip()
        source = (u.findtext("source") or "").strip()
        dest = (u.findtext("destination") or "").strip()
        if source or dest:
            units.append((name, (base / (source or dest)).resolve(), dest))
    assets = []
    for a in root.findall("assets/asset"):
        source = (a.findtext("source") or "").strip()
        dest = (a.findtext("destination") or "").strip().replace("\\", "/").strip("/")
        if source and dest:
            assets.append(((base / source).resolve(), dest))
    return _Config(config_path, units, assets)


def _resolve_pkg_asset(rel: str, unit_path: Path, config: _Config) -> Path | None:
    """The file a ``/pkg_assets/<rel>`` URL is served from, or None."""
    for source, dest in config.assets:
        if rel == dest:
            return source if source.is_file() else None
        if rel.startswith(dest + "/"):
            candidate = source / rel[len(dest) + 1:]
            return candidate if candidate.is_file() else None
    # Legacy: an images/ folder beside the unit is packaged as <dest-stem>_images/.
    for _, source, dest in config.units:
        if source == unit_path.resolve() and dest:
            prefix = Path(dest).stem + "_images/"
            if rel.startswith(prefix):
                candidate = unit_path.parent / "images" / rel[len(prefix):]
                return candidate if candidate.is_file() else None
    return None


# ------------------------------------------------------------------ the checks

def check_unit(unit_path: Path, *, config_path: Path | None = None) -> Report:
    unit_path = unit_path.resolve()
    if config_path is None:
        found = find_course_config(str(unit_path))
        config_path = Path(found) if found else None
    report = Report(unit_path, "unit", config=config_path)

    try:
        text = unit_path.read_text(encoding="utf-8")
    except OSError as exc:
        report.errors.append(f"{unit_path}: cannot read: {exc}")
        return report

    result = UnitParser.validate_unit_text(
        text, workspace_root=str(config_path.parent) if config_path else None
    )
    label = str(unit_path)
    report.errors += [e.replace("<unit_xml>", label) for e in result["errors"]]
    for w in result["warnings"]:
        (report.errors if lab_documents.FILES_AND_TOOL in w else report.warnings).append(w.replace("<unit_xml>", label))
    if result["errors"] and any("Failed to parse XML" in e for e in result["errors"]):
        return report

    config = _read_config(config_path) if config_path else None
    if config_path is None:
        report.warnings.append(
            f"{label}: no llmgrader_config.xml found above this file, so image paths and "
            "the unit's place in the package were not checked."
        )
    elif config is None:
        report.errors.append(f"{config_path}: cannot parse the course config.")
    else:
        if not any(source == unit_path for _, source, _ in config.units):
            report.warnings.append(
                f"{label}: not listed under <units> in {config_path}; "
                "it will be left out of the package."
            )

    errors, warnings = lab_documents.file_problems(
        unit_path, default_root=config_path.parent if config_path else unit_path.parent)
    report.errors += errors
    report.warnings += warnings

    root = ET.fromstring(text)
    for clash in slug_clashes(dict.fromkeys(q.get("qtag") or "" for q in root.findall("question"))):
        report.warnings.append(
            f"{label}: questions {', '.join(repr(q) for q in clash)} would share the link name "
            f"'{slugify(clash[0])}', so a link or slide must write their qtags in full."
        )
    for question in root.findall("question"):
        qtag = question.get("qtag") or "?"
        for elem_name in ("question_text", "solution", "slide_question", "slide_solution"):
            elem = question.find(elem_name)
            if elem is None:
                continue
            html = "".join(elem.itertext())
            for src in _IMG_SRC_RE.findall(html):
                problem = _image_problem(src, unit_path, config)
                if problem:
                    report.errors.append(f"{label}: question '{qtag}' <{elem_name}>: {problem}")
            if elem_name.startswith("slide_"):
                report.errors += [f"{label}: question '{qtag}' <{elem_name}>: {problem}"
                                  for problem in fragment_problems(slide_fragment(html))]
    return report


def _image_problem(src: str, unit_path: Path, config: _Config | None) -> str | None:
    if src.startswith(("http://", "https://", "data:")):
        return None
    if src.startswith("/c/"):
        return (f"image '{src}' carries a course prefix; write '/pkg_assets/...' and let "
                "the portal add the prefix.")
    if src.startswith(PKG_PREFIX):
        if config is None:
            return None  # already warned that no config was found
        rel = src[len(PKG_PREFIX):]
        if _resolve_pkg_asset(rel, unit_path, config) is None:
            return (f"image '{src}' does not resolve: no <asset> in {config.path.name} "
                    "maps a destination to an existing file for it.")
        return None
    if src.startswith("/"):
        return f"image '{src}' is an absolute path; use '/pkg_assets/...' for packaged files."
    if not (unit_path.parent / src).is_file():
        return f"image '{src}' does not exist relative to the unit file."
    return None


def check_config(config_path: Path) -> Report:
    config_path = config_path.resolve()
    report = Report(config_path, "config")
    report.errors += UnitParser.validate_course_package_config(str(config_path))
    config = _read_config(config_path)
    if config is None:
        return report
    for _, source, _ in config.units:
        if source.is_file():
            unit = check_unit(source, config_path=config_path)
            # Schema and semantic errors are already in the config's own list.
            report.errors += [e for e in unit.errors if ("image '" in e or lab_documents.FILES_AND_TOOL in e)
                              and e not in report.errors]
            report.warnings += [w for w in unit.warnings if "not listed under" not in w]
    return report


def check_path(path: Path) -> Report:
    tag = root_tag(path)
    if tag == "unit":
        return check_unit(path)
    if tag == "llmgrader":
        return check_config(path)
    report = Report(path.resolve(), tag or "unknown")
    if tag == "unit_test":
        report.errors.append(f"{path}: a grading test file; check it with `llmgrader_test check {path}`.")
    elif tag is None:
        report.errors.append(f"{path}: not readable XML.")
    else:
        report.errors.append(f"{path}: root element <{tag}> is neither <unit> nor <llmgrader>.")
    return report


def default_targets(cwd: Path) -> list[Path]:
    config = cwd / "llmgrader_config.xml"
    return [config] if config.is_file() else []


def relpath(path: Path, cwd: Path) -> str:
    try:
        return os.path.relpath(path, cwd)
    except ValueError:  # another drive on Windows
        return str(path)
