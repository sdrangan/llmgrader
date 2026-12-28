#!/usr/bin/env python3
"""
create_soln_pkg.py

Creates a solution package for the LLM Grader by collecting unit XML files
specified in a configuration file.

Usage:
    python create_soln_pkg.py --config llmgrader_config.xml
"""

import os
import shutil
import zipfile
import xml.etree.ElementTree as ET
import argparse
from pathlib import Path, PurePosixPath

from llmgrader.services.lab_documents import copy_documents, document_sources
from llmgrader.services.package_info import write_package_info
from llmgrader.services.unit_parser import UnitParser


def normalize_package_path(path_value: str) -> Path:
    normalized = path_value.strip().replace("\\", "/")
    pure_path = PurePosixPath(normalized)
    return Path(*[part for part in pure_path.parts if part not in ("", ".")])


def copy_asset_entry(*, source_full: Path, destination_path: str, output_dir: Path) -> Path:
    destination_rel = normalize_package_path(destination_path)
    destination_full = output_dir / destination_rel

    if source_full.is_dir():
        destination_full.mkdir(parents=True, exist_ok=True)
        for child in source_full.iterdir():
            child_dest = destination_full / child.name
            if child.is_dir():
                shutil.copytree(child, child_dest, dirs_exist_ok=True)
            else:
                child_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(child, child_dest)
    else:
        destination_full.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_full, destination_full)

    return destination_rel


def directory_is_empty(directory_path: Path) -> bool:
    return not any(directory_path.iterdir())


def unreadable_solution_images(output_dir: Path, unit_files: list[str]) -> list[str]:
    """Warnings for solution figures a grading model cannot read, such as SVG.

    The portal shows them but leaves them out of grading (see
    ``UnitParser.MODEL_IMAGE_TYPES``), so the grader never sees the figure.
    A warning, not an error: the package still works, the figure just does
    not help grade.
    """
    warnings = []
    for unit_file in unit_files:
        try:
            questions = ET.parse(output_dir / unit_file).getroot().iter('question')
        except (ET.ParseError, OSError):
            continue  # validation has already reported it
        for question in questions:
            for src in UnitParser.model_unreadable_images(question.findtext('solution', '')):
                warnings.append(
                    f"Warning: {unit_file}, '{question.get('qtag')}': solution image {src} "
                    f"is {UnitParser.image_mime_type(src)}, which a grading model cannot read. "
                    "It is shown on the page but not sent for grading; export it as PNG.")
    if warnings:
        warnings.append("")
    return warnings


def main(argv=None):
    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description='Build a solution package for LLM Grader'
    )
    parser.add_argument(
        '--config',
        default='llmgrader_config.xml',
        help='Path to the llmgrader_config.xml file'
    )
    args = parser.parse_args(argv)

    config_path = Path(args.config)
    
    # Verify config file exists
    if not config_path.exists():
        print(f"Error: Config file not found: {config_path}")
        return 1

    validation_errors = UnitParser.validate_course_package_config(str(config_path.resolve()))
    if validation_errors:
        print("Validation errors found in course package source files:")
        print()
        for error in validation_errors:
            print(f"- {error}")
        print()
        print("Fix the XML validation errors above and rerun create_soln_pkg.")
        return 1

    # Parse the XML configuration
    try:
        tree = ET.parse(config_path)
        root = tree.getroot()
    except ET.ParseError as e:
        print(f"Error parsing XML config: {e}")
        return 1

    # Extract course information
    course_elem = root.find('course')
    if course_elem is not None:
        course_name = course_elem.findtext('name', 'Unknown Course')
        course_term = course_elem.findtext('term') or course_elem.findtext('semester')
        if course_term:
            print(f"Course: {course_name}")
            print(f"Term: {course_term}")
        else:
            print(f"Course: {course_name}")
    
    print()

    # Create output directory
    output_dir = Path('soln_package')
    if output_dir.exists():
        print(f"Clearing existing directory: {output_dir}")
        shutil.rmtree(output_dir)
    
    output_dir.mkdir()
    print(f"Created output directory: {output_dir}")
    print()

    # Copy config file to output directory
    config_dest = output_dir / 'llmgrader_config.xml'
    shutil.copy2(config_path, config_dest)
    print(f"Copied config: {config_path} -> {config_dest}")
    # Every file and directory the package is built from, for the source
    # state recorded in package_info.json.
    inputs = [config_path]
    print()

    # Get the directory containing the config file (for resolving relative paths)
    config_dir = config_path.parent.resolve()

    # Process each unit
    units_elem = root.find('units')
    if units_elem is None:
        print("Warning: No <units> section found in config")
        return 1

    unit_list = units_elem.findall('unit')
    if not unit_list:
        print("Warning: No <unit> elements found in config")
        return 1

    print(f"Packaging {len(unit_list)} unit(s):")
    print()

    # Folders an <assets> entry already ships.  A unit's images/ folder among
    # them is not also copied under the legacy <dest_stem>_images/ name, unless
    # the unit still refers to that name.
    asset_sources = set()
    assets_elem = root.find('assets')
    if assets_elem is not None:
        for asset in assets_elem.findall('asset'):
            source_path = asset.findtext('source')
            if source_path:
                asset_sources.add((config_dir / source_path).resolve())

    copied_files = []
    for unit in unit_list:
        unit_name = unit.findtext('name', 'unknown')
        source_path = unit.findtext('source')
        dest_filename = unit.findtext('destination')

        if not source_path or not dest_filename:
            print(f"Warning: Skipping unit '{unit_name}' - missing source or destination")
            continue

        # Resolve source path relative to config directory
        source_full = config_dir / source_path
        
        if not source_full.exists():
            print(f"Warning: Source file not found: {source_full}")
            continue

        # Copy to output directory
        dest_full = output_dir / dest_filename
        dest_full.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_full, dest_full)

        # Copy adjacent images/ directory, if present, into a namespaced
        # subdirectory to avoid collisions across units.
        # Convention: source images/ -> <dest_stem>_images/ in the package.
        # In unit XML, reference images as /pkg_assets/<dest_stem>_images/<file>.
        dest_stem = Path(dest_filename).stem
        images_source = source_full.parent / "images"
        legacy_ref = f"/pkg_assets/{dest_stem}_images/"
        if (images_source.is_dir() and images_source.resolve() in asset_sources
                and legacy_ref not in source_full.read_text(encoding="utf-8", errors="replace")):
            print(f"    Images: {images_source} is packaged by <assets>")
        elif images_source.is_dir():
            images_dest = output_dir / f"{dest_stem}_images"
            shutil.copytree(images_source, images_dest, dirs_exist_ok=True)
            inputs.append(images_source)
            print(f"    Images: {images_source} -> {images_dest.relative_to(output_dir)}")

        # A lab's reference documents, in a folder that no route serves.
        documents = copy_documents(source_full, dest_filename, output_dir, default_root=config_dir)
        inputs += documents
        if documents:
            print(f"    Documents: {len(documents)}, for the grader only")

        inputs.append(source_full)
        copied_files.append((unit_name, source_path, dest_filename))
        print(f"  [{unit_name}]")
        print(f"    Source: {source_path}")
        print(f"    Destination: {dest_filename}")
        if not ET.parse(source_full).getroot().findall('question'):
            print("    No questions yet: the portal will not show this unit until it has one.")
        print()

    for line in unreadable_solution_images(output_dir, [dest for _, _, dest in copied_files]):
        print(line)

    if assets_elem is not None:
        asset_list = assets_elem.findall('asset')
        if asset_list:
            print(f"Packaging {len(asset_list)} asset mapping(s):")
            print()

        for asset in asset_list:
            source_path = asset.findtext('source')
            destination_path = asset.findtext('destination')

            if not source_path or not destination_path:
                print("Warning: Skipping asset - missing source or destination")
                continue

            source_full = config_dir / source_path
            if not source_full.exists():
                print(f"Error: Asset source not found: {source_full}")
                return 1

            if source_full.is_dir() and directory_is_empty(source_full):
                print(f"Warning: Asset directory is empty: {source_full}")

            inputs.append(source_full)
            destination_rel = copy_asset_entry(
                source_full=source_full,
                destination_path=destination_path,
                output_dir=output_dir,
            )
            print(f"  Source: {source_path}")
            print(f"  Destination: {destination_rel.as_posix()}")
            print()

    # Course MCP material (the course's materials, MCP-only units such as
    # past exams), when the course publishes any.
    # Built into the package so one upload carries it.
    mcp_config = config_dir / 'llmgrader_mcp_config.xml'
    if mcp_config.exists():
        from llmgrader.coursemcp.materials import (
            MaterialsError, build_inputs, build_materials, descriptions_dir, load_descriptions,
            read_code, read_materials, read_unit_types, read_units)
        from llmgrader.scripts.llmgrader_mcp_build import check_materials
        print(f"Building course MCP material from {mcp_config.name}:")
        try:
            # Slide descriptions are read from the cache llmgrader_mcp_build
            # --describe writes; this build itself never calls a model.
            spec = read_materials(mcp_config)
            mcp_units = read_units(mcp_config)
            # The mirror is only pointed at: the portal syncs it from GitHub.
            code = read_code(mcp_config, spec=spec)
            build_materials(spec, output_dir,
                            descriptions=load_descriptions(descriptions_dir(mcp_config)),
                            units=mcp_units, unit_types=read_unit_types(mcp_config),
                            code=code.config if code else None)
            check_materials(mcp_config, {}, spec, code, output_dir)
        except (MaterialsError, ImportError) as exc:
            print(f"Error: {exc}")
            if isinstance(exc, ImportError):
                print('Install the build dependencies: pip install "llmgrader[mcp-build]"')
            return 1
        inputs += [mcp_config, descriptions_dir(mcp_config)]
        inputs += build_inputs(spec)
        inputs += [path for unit in mcp_units for path in (unit.path, unit.images) if path]
        inputs += [path for unit in mcp_units for path in document_sources(unit.path, config_dir)]
        print()

    # Version the package, last, so the hash covers everything above.
    info = write_package_info(output_dir, inputs)
    print(f"Package version: {info['version']}")
    for repo, state in info['sources'].items():
        print(f"  {repo}: {state}")
    print()

    # Create ZIP archive
    zip_filename = 'soln_package.zip'
    print(f"Creating archive: {zip_filename}")
    
    with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for file_path in output_dir.rglob('*'):
            if file_path.is_file():
                arcname = file_path.relative_to(output_dir)
                zipf.write(file_path, arcname)
    
    print()
    print("=" * 60)
    print("Summary:")
    print(f"  Total units packaged: {len(copied_files)}")
    print(f"  Package version: {info['version']}")
    print(f"  Output directory: {output_dir}")
    print(f"  ZIP archive: {zip_filename}")
    print("=" * 60)
    
    return 0


if __name__ == '__main__':
    exit(main())
