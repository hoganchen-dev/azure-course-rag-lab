"""Smoke test: the package skeleton imports.

Keeps CI meaningful before M1 adds real tests (pytest exits non-zero when
it collects nothing).
"""

import importlib

import pytest


@pytest.mark.parametrize(
    "module",
    [
        "api",
        "api.adapters",
        "api.agent",
        "api.repositories",
        "api.routes",
        "api.services",
        "indexer",
        "mcp_server",
        "core",
        "core.settings",
    ],
)
def test_package_imports(module: str) -> None:
    assert importlib.import_module(module) is not None
