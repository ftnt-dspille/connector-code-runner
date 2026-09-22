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


# --- multi-line string literals must survive the function wrapping -----------
PEM = "-----BEGIN CERTIFICATE-----\nAAAA\nBBBB\n-----END CERTIFICATE-----"


def test_triple_quoted_literal_is_not_reindented(operations):
    out = operations.run_python({}, {"code": f'pem = """{PEM}"""\nreturn pem'})
    assert out == {"code_output": PEM}


def test_interpolated_pem_inside_indented_block(operations):
    code = f'if True:\n    pem = """{PEM}"""\n    return pem\nreturn None'
    assert operations.run_python({}, {"code": code}) == {"code_output": PEM}


def test_multiline_fstring_is_not_reindented(operations):
    code = 'x = "AAAA"\nreturn f"""head\n{x}\ntail"""'
    assert operations.run_python({}, {"code": code}) == {"code_output": "head\nAAAA\ntail"}


def test_bracket_continuation_still_runs(operations):
    code = "d = {\n    'a': 1,\n    'b': 2,\n}\nreturn d['a'] + d['b']"
    assert operations.run_python({}, {"code": code}) == {"code_output": 3}


def test_already_indented_snippet_keeps_working(operations):
    code = "for i in range(3):\n    if i == 2:\n        return i\nreturn -1"
    assert operations.run_python({}, {"code": code}) == {"code_output": 2}


def test_unterminated_string_still_raises_connector_error(operations, ConnectorError_):
    with pytest.raises(ConnectorError_):
        operations.run_python({}, {"code": 'return """oops'})
