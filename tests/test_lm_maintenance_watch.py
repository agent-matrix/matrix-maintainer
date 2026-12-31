import json
import os
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from matrix_codex.maintenance_watch import Enrollment, Observation, Watch

BASE = "b" * 40
PATCH = "c" * 40
ROW = dict(
    publisher="demo", product_id="hello", version="1.0.0", transport="streamable-http",
    manifest_digest="sha256:" + "d" * 64, artifact_digest="sha256:" + "a" * 64,
    fixture_id="hello@sha256:" + "f" * 64, expires_at="2031-01-01T00:00:00Z",
    support_scope="read-only-health",
)
ENTRY = Enrollment.from_catalog(ROW, owner="demo/team", environment="lab", revision=BASE, daily=True)


@pytest.fixture()
def lab(tmp_path):
    control = {"time": 1000, "active": True, "patch": None}

    def open_db():
        return Watch(tmp_path / "test.sqlite", now=lambda: control["time"],
                     consent=lambda entry: control["active"],
                     recheck=lambda case, revision: case == ENTRY.incident and control["patch"] == revision)

    return control, open_db


def report(check, timestamp, verdict="wrong_greeting", calls=1):
    return Observation(check.request_id, check.revision, timestamp, verdict, calls,
                       "matrixlab-observer", check.request_id)


def test_enrollment_is_scoped_and_explicit(lab):
    _, open_db = lab
    db = open_db()
    with pytest.raises(ValueError):
        Enrollment.from_catalog(dict(ROW, support_scope="write"), owner="a", environment="b", revision=BASE)
    assert db.schedule(replace(ENTRY, daily=False), reason="daily") is None
    assert db.schedule(ENTRY, reason="inventory") is None
    assert db.schedule(ENTRY, reason="recheck", revision=PATCH) is None
    for changes in (dict(owner="someone"), dict(version="2.0"), dict(environment="other"),
                    dict(transport="stdio"), dict(fixture="other@sha256:" + "0" * 64)):
        assert replace(ENTRY, **changes).incident != ENTRY.incident


@pytest.mark.parametrize("event", ["revoke", "expire", "pause", "deadline"])
def test_dispatch_and_report_recheck_liveness(lab, event):
    clock, open_db = lab
    db = open_db()
    clock["active"] = False
    assert db.schedule(ENTRY) is None
    clock["active"] = True
    queued = db.schedule(ENTRY)
    running = db.schedule(ENTRY, reason="daily")
    attempt = db.dispatch(ENTRY, running)
    assert (attempt.max_tokens, attempt.max_calls, attempt.deadline) == (0, 1, 1060)
    if event == "revoke":
        clock["active"] = False
    elif event == "pause":
        db.pause()
    elif event == "expire":
        clock["time"] = ENTRY.expires
    else:
        clock["time"] += 60
    assert open_db().dispatch(ENTRY, queued) is None
    assert db.record(ENTRY, running, report(attempt, 1000)) in {"ignored", "cancelled"}
    assert db.snapshot(ENTRY)["latest"] is None
    if event != "deadline":
        assert db.schedule(replace(ENTRY, version="1.1.0")) is None


@pytest.mark.parametrize("running", [False, True])
def test_daily_consent_is_checked_again_after_restart(lab, running):
    _, open_db = lab
    db = open_db()
    daily = db.schedule(ENTRY, reason="daily")
    release = db.schedule(ENTRY)
    if running:
        attempt = db.dispatch(ENTRY, daily)
    current = replace(ENTRY, daily=False)
    db = open_db()
    if running:
        assert db.record(current, daily, report(attempt, 1000)) == "cancelled"
    else:
        assert db.dispatch(current, daily) is None
    assert db.dispatch(ENTRY, daily) is None
    assert db.snapshot(current)["latest"] is None
    check = db.dispatch(current, release)
    assert db.record(current, release, report(check, 1000, "pass")) == "observed"


def test_jobs_without_a_reason_fail_closed_on_upgrade(lab, tmp_path):
    _, open_db = lab
    with sqlite3.connect(tmp_path / "test.sqlite") as db:
        db.execute("""CREATE TABLE jobs (id TEXT PRIMARY KEY, enrollment TEXT, revision TEXT,
                      deadline INTEGER, state TEXT, attempt INTEGER, created INTEGER)""")
        for state in ("queued", "running"):
            db.execute("INSERT INTO jobs VALUES (?,?,?,1060,?,1,1000)", (state, ENTRY.key, BASE, state))
    db = open_db()
    assert db.dispatch(ENTRY, "queued") is None
    prior = Observation("old", BASE, 1000, "pass", 1, "matrixlab-observer", ENTRY.artifact)
    assert db.record(ENTRY, "running", prior) == "cancelled"
    assert db.snapshot(ENTRY)["latest"] is None
    job = open_db().schedule(ENTRY)
    assert db.dispatch(ENTRY, job) is not None


def test_distinct_reports_and_candidate_in_the_same_second(lab):
    clock, open_db = lab
    db = open_db()
    for reason in ("release", "daily"):
        job = db.schedule(ENTRY, reason=reason)
        observation = report(db.dispatch(ENTRY, job), clock["time"])
        assert db.record(ENTRY, job, observation) == "failure"
        assert db.record(ENTRY, job, observation) == "ignored"
    assert db.snapshot(ENTRY)["failures"] == 2
    assert db.proposal(ENTRY, approved=lambda _: True)["evidence_ref"] == observation.evidence_ref
    clock["patch"] = PATCH
    current = replace(ENTRY, daily=False)
    job = open_db().schedule(current, reason="recheck", revision=PATCH)
    passed = report(db.dispatch(current, job), clock["time"], "pass")
    assert open_db().record(current, job, passed) == "closed"
    assert db.snapshot(current)["latest"]["revision"] == PATCH


def test_tied_timestamp_does_not_allow_duplicate_evidence(lab):
    _, open_db = lab
    db = open_db()
    release = db.schedule(ENTRY)
    daily = db.schedule(ENTRY, reason="daily")
    first = report(db.dispatch(ENTRY, release), 1000)
    second = report(db.dispatch(ENTRY, daily), 1000)
    assert db.record(ENTRY, release, first) == "failure"
    assert db.record(ENTRY, daily, replace(second, evidence_ref=first.evidence_ref)) == "duplicate"
    assert db.snapshot(ENTRY)["failures"] == 1


def test_retry_only_before_invocation(lab):
    _, open_db = lab
    db = open_db()
    job = db.schedule(ENTRY)
    first = db.dispatch(ENTRY, job)
    assert db.dispatch(ENTRY, job) is None
    assert db.record(ENTRY, job, report(first, 1000, "transient", 0)) == "retry"
    second = open_db().dispatch(ENTRY, job)
    assert second.attempt == 2 and second.request_id != first.request_id
    assert db.record(ENTRY, job, report(first, 1000)) == "ignored"
    assert db.record(ENTRY, job, report(second, 1000, "transient", 0)) == "uncertain"
    assert db.dispatch(ENTRY, job) is None
    job = db.schedule(ENTRY, reason="daily")
    assert db.record(ENTRY, job, report(db.dispatch(ENTRY, job), 1000, "transient")) == "uncertain"
    assert db.dispatch(ENTRY, job) is None
    assert db.snapshot(ENTRY)["failures"] == 0


def test_late_success_and_replayed_evidence(lab):
    clock, open_db = lab
    db = open_db()
    a, b = db.schedule(ENTRY), db.schedule(ENTRY, reason="daily")
    older = report(db.dispatch(ENTRY, a), 1000, "pass")
    clock["time"] += 1
    newer = report(db.dispatch(ENTRY, b), 1001)
    assert db.record(ENTRY, b, replace(newer, verifier="worker")) == "ignored"
    assert db.record(ENTRY, b, replace(newer, revision=PATCH)) == "ignored"
    assert db.record(ENTRY, b, newer) == "failure"
    assert db.record(ENTRY, a, older) == "older"
    clock["time"] += 86400
    c = db.schedule(ENTRY, reason="daily")
    replay = report(db.dispatch(ENTRY, c), clock["time"])
    assert db.record(ENTRY, c, replace(replay, evidence_ref=newer.evidence_ref)) == "duplicate"
    assert db.snapshot(ENTRY)["failures"] == 1
    assert db.snapshot(ENTRY)["latest"]["observed"] == 1001
    assert db.snapshot(replace(ENTRY, version="2.0"))["incident"] is None


def test_one_remediation_after_reproduction_and_restart(lab):
    clock, open_db = lab
    db = open_db()
    for i in range(3):
        clock["time"] += 86400
        job = db.schedule(ENTRY, reason="daily")
        assert db.schedule(ENTRY, reason="daily") is None
        check = db.dispatch(ENTRY, job)
        assert db.record(ENTRY, job, report(check, clock["time"])) == "failure"
        assert db.record(ENTRY, job, report(check, clock["time"])) == "ignored"
        if i == 0:
            assert db.proposal(ENTRY, approved=lambda _: True) is None
    assert db.proposal(ENTRY, approved=lambda _: False) is None
    assert db.snapshot(ENTRY)["failures"] == 3
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: open_db().proposal(ENTRY, approved=lambda _: True), range(8)))
    assert len([r for r in results if r]) == 1
    assert db.schedule(ENTRY, reason="recheck", revision=PATCH) is None
    clock["patch"] = PATCH
    rid = db.schedule(ENTRY, reason="recheck", revision=PATCH)
    check = db.dispatch(ENTRY, rid)
    clock["patch"] = None
    assert db.record(ENTRY, rid, report(check, clock["time"], "pass")) == "cancelled"
    assert db.snapshot(ENTRY)["status"] == "open"


@pytest.mark.skipif(not os.getenv("MATRIX_INSPECTOR_ROOT"), reason="requires pinned Inspector and Lab")
def test_local_inspector_and_independent_oracle(lab):
    clock, open_db = lab
    db = open_db()
    root = Path(os.environ["MATRIX_INSPECTOR_ROOT"])
    for mode in ("wrong", "wrong", "normal"):
        clock["time"] += 86400
        if mode == "normal":
            proposal = db.proposal(ENTRY, approved=lambda incident: incident == ENTRY.incident)
            assert proposal["remaining"] == 1 and not proposal["auto_merge"]
            assert proposal["base_commit"] == BASE
            assert db.proposal(ENTRY, approved=lambda _: True) is None
            clock["patch"] = PATCH
            job = db.schedule(ENTRY, reason="recheck", revision=PATCH)
        else:
            job = db.schedule(ENTRY, reason="daily")
        check = db.dispatch(ENTRY, job)
        assert check.revision == (PATCH if mode == "normal" else BASE)
        out = subprocess.check_output(
            [str(root / "node_modules/.bin/tsx"), "tests/watch-probe.ts", mode],
            cwd=root, text=True, timeout=25,
        )
        result = json.loads(out)
        assert result["revision"] == "c80b16a581ae8f4114bbc55850c64e7faef2600f"
        assert result["match"] is (mode == "normal")
        observed = report(check, clock["time"], "pass" if result["match"] else "wrong_greeting")
        assert db.record(ENTRY, job, observed) == ("closed" if mode == "normal" else "failure")
    assert open_db().snapshot(ENTRY)["status"] == "closed"
    clock["time"] += 86400
    assert db.schedule(ENTRY, reason="daily") is None
