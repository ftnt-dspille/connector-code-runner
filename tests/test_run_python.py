"""Exercises code-runner/operations.py off-box (FSR module stubbed in conftest)."""

import pytest


def test_top_level_return_sets_code_output(operations):
    out = operations.run_python({}, {"code": "return 1 + 1"})
    assert out == {"code_output": 2}


def test_params_dict_in_scope(operations):
    out = operations.run_python(
        {},
        {"code": "return params['name'].upper()", "input": {"name": "soc"}},
    )
    assert out == {"code_output": "SOC"}


def test_input_json_string_is_parsed(operations):
    out = operations.run_python(
        {},
        {"code": "return params['n']", "input": '{"n": 42}'},
    )
    assert out == {"code_output": 42}


def test_config_in_scope(operations):
    out = operations.run_python({"region": "us"}, {"code": "return config['region']"})
    assert out == {"code_output": "us"}


def test_empty_code_raises(operations, ConnectorError_):
    with pytest.raises(ConnectorError_):
        operations.run_python({}, {"code": "   "})


def test_syntax_error_raises(operations, ConnectorError_):
    with pytest.raises(ConnectorError_):
        operations.run_python({}, {"code": "return ("})


def test_runtime_error_raises(operations, ConnectorError_):
    with pytest.raises(ConnectorError_):
        operations.run_python({}, {"code": "return 1 / 0"})


def test_check_health(operations):
    assert operations.check_health({}) is True
