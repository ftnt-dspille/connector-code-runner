"""Off-box test fixtures.

The connector imports ``connectors.core.connector`` — a module that only exists
on a FortiSOAR appliance. We stub a minimal version into ``sys.modules`` so the
operations module can be imported and exercised anywhere (CI, a laptop).
"""

import importlib.util
import sys
import types
from pathlib import Path

import pytest

# --- stub the FSR-only platform module before importing the connector ---------
_core = types.ModuleType("connectors.core.connector")


class ConnectorError(Exception):
    pass


class Connector:  # the real base class; unused off-box but imported by connector.py
    pass


def get_logger(_name):
    import logging

    return logging.getLogger(_name)


_core.ConnectorError = ConnectorError
_core.Connector = Connector
_core.get_logger = get_logger

sys.modules.setdefault("connectors", types.ModuleType("connectors"))
sys.modules.setdefault("connectors.core", types.ModuleType("connectors.core"))
sys.modules["connectors.core.connector"] = _core


def _load(name, relpath):
    path = Path(__file__).resolve().parent.parent / relpath
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def operations():
    """The loaded ``code-runner/operations.py`` module."""
    return _load("code_runner_operations", "code-runner/operations.py")


@pytest.fixture(scope="session")
def ConnectorError_():
    return ConnectorError
