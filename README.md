# connector-code-runner

A FortiSOAR connector — **Code Runner (Unrestricted)**, `name: code-runner` —
that executes Python snippets with **no sandbox restrictions**: a top-level
`return` works and `open()`/filesystem/`import` are all available.

> ⚠️ **Security:** this is, by design, arbitrary code execution with full
> filesystem access running as the integrations user. It exists for **trusted,
> operator-authored playbooks only** (e.g. the reconcile-and-report archetype).
> Do not expose it to untrusted playbook authors.

## Why this exists / what changed

The stock `code-snippet` connector execs the snippet at module level — so a
top-level `return` is a `SyntaxError` — and restricts `__builtins__`, so `open()`
is unavailable. This connector:

| Area | Stock `code-snippet` | This connector |
|---|---|---|
| `return` | SyntaxError (exec'd at module level) | **valid** — snippet is wrapped in a function body |
| Builtins | restricted | **full, unrestricted** `__builtins__` (`open()`/`import` work) |
| Snippet input | ad-hoc | normalised `params` dict (from the `input` argument) |
| Output | varies | `{"code_output": <return value>}` → `vars.steps.<Step>.data.code_output` |
| Dependencies | — | **stdlib only** (no third-party requirements) |

## Layout

```
code-runner/             # the FortiSOAR connector package (FSR loads code-runner.connector)
  info.json              # manifest: operations + parameters
  connector.py           # thin Connector adapter (execute / check_health)
  operations.py          # run_python implementation
  requirements.txt       # stdlib only — empty
  __init__.py
tests/                   # pytest, off-box (FSR module stubbed in conftest)
```

## Operation

`run_python` (Run Python (Unrestricted)) — executes the supplied `code` with
`params` (from the `input` argument) and `config` in scope. A top-level
`return <value>` sets `code_output`. Plus `check_health` (runs a trivial snippet).

## Snippet contract

* `params` — dict of the operation's `input` argument (access as `params['key']`).
* `config` — the connector configuration dict.
* `return <value>` — becomes `code_output` in the step result
  (`vars.steps.<Step>.data.code_output` in Jinja).

## Local testing (off-box)

```bash
python3 -m venv .venv
./.venv/bin/pip install pytest
./.venv/bin/python -m pytest      # FSR's connectors.core.connector is stubbed in conftest
```

## Build / import into FortiSOAR

```bash
tar --exclude='__pycache__' --exclude='*.pyc' -czf code-runner.tgz code-runner
```

Import `code-runner.tgz` via **Content Hub → Manage Connectors → Import**.
Pushing a `v*` tag builds and attaches the tarball to a GitHub Release (see
`.github/workflows/release.yml`).
