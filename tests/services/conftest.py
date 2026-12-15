"""Shared fixtures for the service-level tests.

Helpers a test imports are in course_urls.py: never import from this file,
whose module name every conftest shares.
"""

import pytest

from course_urls import course_path


@pytest.fixture()
def cpath():
    """The helper above, for tests that build their clients inline."""
    return course_path


@pytest.fixture()
def prefix(client) -> str:
    """``/c/<course_id>`` for the module-local ``client`` fixture."""
    return f"/c/{client.application.registry.default_course_id}"
