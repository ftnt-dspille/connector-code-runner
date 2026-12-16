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

The operation declares an `output_schema` taken from a real response captured on
a live FortiSOAR 8.0.1 box (the operation was executed there through the
integration service): the step result is `{"code_output": <what the snippet
returned>}`, and the schema shows one such real response. `code_output` itself is
whatever the snippet returns — dicts, lists and scalars all arrive as-is.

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

## Sample playbook collection

`playbooks/playbooks.json` (built from `playbooks/playbooks.yaml` with `fsrpb`)
installs as the collection "Sample - Code Runner (Unrestricted) - 1.0.3". It holds
five use-case playbooks, each chaining several Run Python steps with decisions
between them and ending in a plain-language summary:

- **Triage: Validate, Score and Escalate Event** — validate an event posted as
  JSON text (required fields, types, score range), score it, and open an alert
  only when the top score reaches the threshold.
- **Enrich: Classify and Prioritise Indicators** — drop duplicates from a batch
  of indicators and split it into block candidates and items to review.
- **Parse: Extract Indicators from Raw Text** — pull URLs, e-mails, hashes,
  IPv4 addresses (public vs internal RFC1918) and domains out of raw text, then
  turn them into one row per indicator ready for the Indicators module.
- **Evidence: Package Findings as a Hashed CSV** — write findings to a CSV on
  the FortiSOAR node, read it back, compare the SHA256, and remove the file
  (the filesystem access the unrestricted runner exists for).
- **Queue: Rank Alert Backlog by SLA Breach** — age each open alert against a
  severity SLA and rank breached, at-risk and healthy work.

The 1.0.3 package was live-verified on a FortiSOAR 8.0.1 box: all five sample
playbooks imported and ran to completion there (recorded in the item's `tested`
entry), and the snippets behind them were each executed through the integration
service while the output schema was captured.
