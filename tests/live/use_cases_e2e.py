"""
End-to-end proof for the use-case playbook collection "Sample - Code Runner (Unrestricted) - <version>".

Runs the playbooks on a live FortiSOAR with the Code Runner connector installed, then checks each
run's summary against values the harness computes on its own: the event verdict and top score are
recomputed from the payload the harness sent, the indicator classes are recomputed with a separate
implementation, and an escalated event must really create an alert with the expected name and
sourceId. The alerts the runs create are deleted at the end.

Usage:
    python tests/live/use_cases_e2e.py --fsr-alias <pyfsr registry alias> [--only "Triage"]

Run Python is unrestricted; these playbooks are operator-authored samples and the harness sends only
the fixed test payloads below.
"""

import argparse
import ipaddress
import json
import re
import sys
import time
import uuid
import warnings

warnings.filterwarnings("ignore")
from pyfsr.instances import InstanceRegistry  # noqa: E402

COLLECTION_PREFIX = "Sample - Code Runner"


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def text_of(steps):
    out = []
    for s in steps.values():
        res = s.get("result") if isinstance(s, dict) else None
        if isinstance(res, dict) and isinstance(res.get("summary"), str):
            out.append(res["summary"])
    return "\n".join(out)


class Ctx:
    def __init__(self, a, fsr):
        self.a, self.fsr = a, fsr
        self.uuids = {}
        self.alerts = []

    def run(self, name, **env):
        self.fsr.system_settings.set_playbook_debug_logging(True)
        r = self.fsr.playbooks.run_and_wait(playbook_uuid=self.uuids[name], env=env, timeout=self.a.timeout)
        e = self.fsr.playbooks.run_env(r.pk)
        steps = {k: {"status": v.status, "result": v.result} for k, v in (e.steps or {}).items()}
        return r, steps

    def alerts_with_source(self, source_id):
        res = self.fsr.get("/api/3/alerts", params={"sourceId": source_id, "$limit": 10})
        return res.get("hydra:member", [])


def expected_event(payload, threshold):
    """Independent recomputation of the triage verdict for a valid payload."""
    scores = [float(e["score"]) for e in payload["events"]]
    top = max(payload["events"], key=lambda e: float(e["score"]))
    return {
        "max": max(scores),
        "top": top["name"].strip(),
        "host": payload["host"].strip().lower(),
        "escalate": max(scores) >= threshold,
    }


# Same definition as the Enrich snippet: RFC1918, loopback and link-local are internal; the
# RFC 5737 documentation ranges are not (Python's is_private wrongly counts them).
INTERNAL_NETS = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")


def classify(text):
    """Separate implementation of the indicator classes, used to check the playbook's counts."""
    seen, out = set(), {"total": 0, "dups": 0, "public": [], "sha": [], "domains": [], "review": []}
    for raw in text.splitlines():
        v = raw.strip()
        if not v or v.startswith("#"):
            continue
        k = v.lower()
        if k in seen:
            out["dups"] += 1
            continue
        seen.add(k)
        out["total"] += 1
        if k.startswith(("http://", "https://")):
            out["review"].append(k)
        elif re.fullmatch(r"[0-9a-f]{64}", k):
            out["sha"].append(k)
        elif re.fullmatch(r"[0-9a-f]{32}", k):
            out["review"].append(k)
        else:
            try:
                ip = ipaddress.IPv4Address(k)
                nets = (ipaddress.ip_network(n) for n in INTERNAL_NETS)
                internal = ip.is_loopback or ip.is_link_local or any(ip in n for n in nets)
                (out["review"] if internal else out["public"]).append(k)
                continue
            except ValueError:
                pass
            if re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,63}", k):
                out["domains"].append(k)
            else:
                out["review"].append(v)
    return out


# ---------------------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------------------


def c_triage_escalate(c):
    eid = f"e2e-{uuid.uuid4().hex[:10]}"
    payload = {
        "id": eid,
        "source": " EDR ",
        "host": " WS-42 ",
        "events": [{"name": "powershell beacon", "score": 12}, {"name": "credential dump", "score": 91}],
    }
    exp = expected_event(payload, 70)
    r, s = c.run("Triage: Validate, Score and Escalate Event", payload=json.dumps(payload), escalate_score=70)
    t = text_of(s)
    check(r.status == "finished", f"run {r.pk} {r.status}: {t[:300]}")
    check(t.startswith("ESCALATED"), f"expected ESCALATED: {t[:300]}")
    check(f"top score {int(exp['max'])} from '{exp['top']}'" in t, f"score/top mismatch vs {exp}: {t[:300]}")
    check(exp["host"] in t, f"host not normalised to {exp['host']}: {t[:300]}")
    found = c.alerts_with_source(f"code-runner-triage-{eid}")
    check(found, "escalated event did not create an alert with the expected sourceId")
    c.alerts.extend(m["@id"] for m in found)
    name = found[0].get("name", "")
    check(name == f"Triage: {exp['host']} score {int(exp['max'])} ({exp['top']})", f"alert name: {name}")
    return f"ESCALATED with top score {int(exp['max'])}; alert created with the expected name and sourceId"


def c_triage_record(c):
    eid = f"e2e-{uuid.uuid4().hex[:10]}"
    payload = {
        "id": eid,
        "source": "sensor",
        "host": "ws-7",
        "events": [{"name": "port scan", "score": 12}, {"name": "login anomaly", "score": 40}],
    }
    exp = expected_event(payload, 70)
    r, s = c.run("Triage: Validate, Score and Escalate Event", payload=json.dumps(payload), escalate_score=70)
    t = text_of(s)
    check(r.status == "finished", f"run {r.pk} {r.status}: {t[:300]}")
    check(t.startswith("RECORDED") and not exp["escalate"], f"expected RECORDED: {t[:300]}")
    check(f"Top score {int(exp['max'])}" in t, f"top score mismatch: {t[:300]}")
    check(not c.alerts_with_source(f"code-runner-triage-{eid}"), "an alert was created below the threshold")
    return f"RECORDED: top score {int(exp['max'])} below 70, no alert"


def c_triage_rejected(c):
    eid = f"e2e-{uuid.uuid4().hex[:10]}"
    payload = {
        "id": eid,
        "source": "sensor",
        "host": "ws-9",
        "events": [{"name": "ok", "score": 5}, {"name": "bad", "score": 150}],
    }
    r, s = c.run("Triage: Validate, Score and Escalate Event", payload=json.dumps(payload), escalate_score=70)
    t = text_of(s)
    check(r.status == "finished", f"run {r.pk} {r.status}: {t[:300]}")
    check(
        t.startswith("REJECTED") and "events[1].score must be a number from 0 to 100" in t,
        f"expected score-range rejection: {t[:300]}",
    )
    check(not c.alerts_with_source(f"code-runner-triage-{eid}"), "a rejected event created an alert")
    return "score 150 rejected with the exact problem, no alert"


def c_triage_not_json(c):
    r, s = c.run("Triage: Validate, Score and Escalate Event", payload="this is not json", escalate_score=70)
    t = text_of(s)
    check(r.status == "finished", f"run {r.pk} {r.status}: {t[:300]}")
    check(t.startswith("REJECTED") and "payload is not JSON" in t, f"expected not-JSON rejection: {t[:300]}")
    return "non-JSON payload rejected at validation"


INDICATORS = (
    "8.8.8.8\n192.0.2.5\n10.1.2.3\nexample-bad.test\nhttps://example-bad.test/x\n"
    + "ab" * 32
    + "\n8.8.8.8\n# comment\n"
)


def c_enrich_block(c):
    exp = classify(INDICATORS)
    block = exp["public"] + exp["sha"] + exp["domains"]
    r, s = c.run("Enrich: Classify and Prioritise Indicators", indicators=INDICATORS)
    t = text_of(s)
    check(r.status == "finished", f"run {r.pk} {r.status}: {t[:300]}")
    check(t.startswith("BLOCK CANDIDATES"), f"expected block list: {t[:300]}")
    check(
        f"{len(block)} of {exp['total']} unique indicators ({exp['dups']} duplicates dropped)" in t,
        f"counts differ from recomputed {len(block)}/{exp['total']}/{exp['dups']}: {t[:300]}",
    )
    check(", ".join(block) in t, f"block list differs from recomputed {block}: {t[:300]}")
    check(f"Review by hand: {len(exp['review'])} item(s)" in t, f"review count differs: {t[:300]}")
    return f"block {len(block)} and review {len(exp['review'])} match the independent classification"


def c_enrich_nothing(c):
    text = "10.1.2.3\nhttps://x.test/a\n"
    exp = classify(text)
    r, s = c.run("Enrich: Classify and Prioritise Indicators", indicators=text)
    t = text_of(s)
    check(r.status == "finished", f"run {r.pk} {r.status}: {t[:300]}")
    check(
        t.startswith("NOTHING TO BLOCK") and f"{exp['total']} unique indicators" in t,
        f"expected nothing-to-block: {t[:300]}",
    )
    return "private IP and URL only: nothing to block, both kept for review"


CASES = [
    ("Triage: Validate, Score and Escalate Event", c_triage_escalate),
    ("Triage: Validate, Score and Escalate Event (below threshold)", c_triage_record),
    ("Triage: Validate, Score and Escalate Event (score out of range)", c_triage_rejected),
    ("Triage: Validate, Score and Escalate Event (not JSON)", c_triage_not_json),
    ("Enrich: Classify and Prioritise Indicators", c_enrich_block),
    ("Enrich: Classify and Prioritise Indicators (nothing to block)", c_enrich_nothing),
]


def cleanup(c):
    for iri in c.alerts:
        try:
            c.fsr.delete(iri)
        except Exception as e:  # noqa: BLE001
            print(f"cleanup alert {iri}: {type(e).__name__}: {str(e)[:150]}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--fsr-alias", required=True)
    p.add_argument("--only")
    p.add_argument("--timeout", type=int, default=240)
    a = p.parse_args()
    fsr = InstanceRegistry.load().client(a.fsr_alias)
    c = Ctx(a, fsr)
    cols = fsr.get("/api/3/workflow_collections", params={"name$like": f"{COLLECTION_PREFIX}%", "$limit": 10})
    newest = sorted(cols["hydra:member"], key=lambda x: x["name"])
    check(newest, "sample collection not installed")
    wfs = fsr.get(
        "/api/3/workflows",
        params={"collection": newest[-1]["@id"], "$limit": 100, "$export": "false", "$fields": "name,uuid"},
    )
    c.uuids = {w["name"]: w["uuid"] for w in wfs["hydra:member"]}
    print(f"collection {newest[-1]['name']}: {len(c.uuids)} playbooks", flush=True)
    only = {x.strip() for x in a.only.split(",")} if a.only else None
    results = []
    try:
        for name, fn in CASES:
            if only and not any(o in name for o in only):
                continue
            t0 = time.time()
            try:
                ev = fn(c)
                results.append((name, "PASS", f"{ev} [{time.time() - t0:.0f}s]"))
            except Exception as e:  # noqa: BLE001
                results.append((name, "FAIL", f"{type(e).__name__}: {e}"[:500]))
            print(f"{results[-1][1]:<5} {name}: {results[-1][2]}", flush=True)
    finally:
        cleanup(c)
        fsr.system_settings.set_playbook_debug_logging(False)
    fails = [r for r in results if r[1] == "FAIL"]
    print(f"\n{sum(r[1] == 'PASS' for r in results)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
