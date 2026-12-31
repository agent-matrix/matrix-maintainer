"""Opt-in local health checks. No discovery, workflow dispatch or GitHub credentials."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


def _key(*parts) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class Enrollment:
    canonical_id: str
    version: str
    transport: str
    artifact: str
    fixture: str
    owner: str
    environment: str
    revision: str
    expires: int
    daily: bool = False

    @classmethod
    def from_catalog(cls, row: dict, *, owner: str, environment: str, revision: str, daily=False):
        """Use an eligible LM-015 row and private, separately approved operating metadata."""
        expiry = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
        if (row["support_scope"] != "read-only-health" or expiry.utcoffset() is None
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", row["manifest_digest"])):
            raise ValueError("unapproved health scope")
        return cls(row["publisher"] + "/" + row["product_id"], row["version"], row["transport"],
                   row["artifact_digest"], row["fixture_id"], owner, environment,
                   revision, int(expiry.timestamp()), daily)

    def __post_init__(self):
        if not (
            re.fullmatch(r"[\w.-]+/[\w.-]+", self.canonical_id)
            and re.fullmatch(r"\d+(\.\d+)+([-+][\w.-]+)?", self.version)
            and self.transport in ("streamable-http", "stdio")
            and re.fullmatch(r"sha256:[a-f0-9]{64}", self.artifact)
            and re.fullmatch(r"[\w.-]+@sha256:[a-f0-9]{64}", self.fixture)
            and re.fullmatch(r"[\w.-]+", self.environment)
            and re.fullmatch(r"[\w.-]+(/[\w.-]+)?", self.owner)
            and re.fullmatch("[a-f0-9]{40}", self.revision)
            and type(self.daily) is bool and type(self.expires) is int
        ):
            raise ValueError("invalid enrollment")

    @property
    def key(self):
        return _key(self.canonical_id, self.version, self.transport, self.artifact,
                    self.fixture, self.owner, self.environment, self.revision)

    @property
    def incident(self):
        return _key(self.key, "wrong_greeting")


@dataclass(frozen=True)
class Check:
    request_id: str
    enrollment: str
    revision: str
    deadline: int
    attempt: int
    max_calls: int = 1
    max_tokens: int = 0


@dataclass(frozen=True)
class Observation:
    request_id: str
    revision: str
    observed: int
    verdict: str
    calls: int
    verifier: str
    evidence_ref: str


class Watch:
    """One local ledger per tenant. The injected readers and clock are operator-owned."""

    def __init__(self, path: Path, *, now: Callable[[], int],
                 consent: Callable[[Enrollment], bool],
                 recheck: Callable[[str, str], bool]):
        self.path, self.now, self.consent, self.recheck = path, now, consent, recheck
        with self.transaction() as db:
            # Keep the schema check and any upgrade under the same writer lock.
            db.execute("CREATE TABLE IF NOT EXISTS pause (id INTEGER PRIMARY KEY)")
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                  id TEXT PRIMARY KEY, enrollment TEXT, revision TEXT,
                  deadline INTEGER, state TEXT, attempt INTEGER, created INTEGER, reason TEXT)""")
            if "reason" not in {row[1] for row in db.execute("PRAGMA table_info(jobs)")}:
                # Legacy jobs retain NULL. Never infer permission for those requests.
                db.execute("ALTER TABLE jobs ADD COLUMN reason TEXT")
            db.execute("CREATE TABLE IF NOT EXISTS evidence (ref TEXT PRIMARY KEY)")
            db.execute("""CREATE TABLE IF NOT EXISTS latest (
                  enrollment TEXT PRIMARY KEY, observed INTEGER, report TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS incidents (
                  id TEXT PRIMARY KEY, failures INTEGER, state TEXT, proposed INTEGER)""")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def _active(self, db, entry, revision, reason):
        return (reason in ("release", "daily", "recheck")
                and (reason != "daily" or entry.daily is True)
                and (reason == "recheck") == (revision != entry.revision)
                and not db.execute("SELECT 1 FROM pause").fetchone()
                and not db.execute("SELECT 1 FROM incidents WHERE id=? AND state='closed'",
                                   (entry.incident,)).fetchone()
                and self.now() < entry.expires and self.consent(entry) is True
                and (revision == entry.revision or self.recheck(entry.incident, revision) is True))

    def pause(self):
        with self.transaction() as db:
            db.execute("INSERT OR IGNORE INTO pause VALUES (1)")
            db.execute("UPDATE jobs SET state='cancelled' WHERE state IN ('queued','running')")

    def schedule(self, entry: Enrollment, *, reason="release", revision=None):
        now = self.now()
        revision = entry.revision if revision is None else revision
        if reason not in ("release", "daily", "recheck") or not re.fullmatch("[a-f0-9]{40}", revision):
            return None
        request = _key(entry.key, reason, revision, now // 86400 if reason == "daily" else 0)
        with self.transaction() as db:
            if not self._active(db, entry, revision, reason):
                return None
            if reason == "recheck" and not db.execute(
                "SELECT 1 FROM incidents WHERE id=? AND state='open' AND proposed=1", (entry.incident,)
            ).fetchone():
                return None
            added = db.execute(
                """INSERT OR IGNORE INTO jobs (id,enrollment,revision,deadline,state,attempt,created,reason)
                   VALUES (?,?,?,?,'queued',0,?,?)""",
                (request, entry.key, revision, min(now + 60, entry.expires), now, reason),
            ).rowcount
            return request if added else None

    def dispatch(self, entry: Enrollment, request: str) -> Check | None:
        with self.transaction() as db:
            row = db.execute(
                "SELECT revision,deadline,attempt,reason FROM jobs WHERE id=? AND enrollment=? AND state='queued'",
                (request, entry.key),
            ).fetchone()
            if not row:
                return None
            revision, deadline, attempt, reason = row
            if not self._active(db, entry, revision, reason) or self.now() >= deadline:
                db.execute("UPDATE jobs SET state='cancelled' WHERE id=?", (request,))
                return None
            db.execute("UPDATE jobs SET state='running', attempt=attempt+1 WHERE id=?", (request,))
            return Check(_key(request, attempt + 1), entry.key, revision, deadline, attempt + 1)

    def record(self, entry: Enrollment, request: str, result: Observation) -> str:
        with self.transaction() as db:
            row = db.execute(
                """SELECT revision,deadline,attempt,created,reason FROM jobs
                   WHERE id=? AND enrollment=? AND state='running'""",
                (request, entry.key),
            ).fetchone()
            if not row:
                return "ignored"
            revision, deadline, attempt, created, reason = row
            if not self._active(db, entry, revision, reason) or self.now() >= deadline:
                db.execute("UPDATE jobs SET state='cancelled' WHERE id=?", (request,))
                return "cancelled"
            if (result.request_id != _key(request, attempt) or result.revision != revision
                    or result.verifier != "matrixlab-observer" or type(result.observed) is not int
                    or not created <= result.observed <= self.now() or type(result.calls) is not int
                    or not re.fullmatch("sha256:[a-f0-9]{64}", result.evidence_ref)):
                return "ignored"
            if result.verdict == "transient" and result.calls == 0 and attempt == 1:
                db.execute("UPDATE jobs SET state='queued' WHERE id=?", (request,))
                return "retry"
            db.execute("UPDATE jobs SET state='finished' WHERE id=?", (request,))
            if result.calls != 1 or result.verdict not in ("pass", "wrong_greeting"):
                return "uncertain"
            if not db.execute("INSERT OR IGNORE INTO evidence VALUES (?)", (result.evidence_ref,)).rowcount:
                return "duplicate"
            # BEGIN IMMEDIATE serializes receipt order for distinct evidence in the
            # same clock second. The job and evidence checks above reject replays.
            written = db.execute(
                """INSERT INTO latest VALUES (?,?,?) ON CONFLICT(enrollment) DO UPDATE SET
                   observed=excluded.observed,report=excluded.report
                   WHERE excluded.observed >= latest.observed""",
                (entry.key, result.observed, json.dumps(asdict(result), sort_keys=True)),
            ).rowcount
            if not written:
                return "older"
            if result.verdict == "wrong_greeting" and revision == entry.revision:
                db.execute(
                    """INSERT INTO incidents VALUES (?,1,'open',0) ON CONFLICT(id) DO UPDATE
                       SET failures=failures+1 WHERE state='open'""", (entry.incident,),
                )
                return "failure"
            if result.verdict == "pass" and revision != entry.revision:
                db.execute("UPDATE incidents SET state='closed' WHERE id=? AND proposed=1", (entry.incident,))
                return "closed"
            return "observed"

    def proposal(self, entry: Enrollment, *, approved: Callable[[str], bool]) -> dict | None:
        """Reserve one redacted handoff. Separate repair approval is mandatory."""
        with self.transaction() as db:
            if not self._active(db, entry, entry.revision, "release") or approved(entry.incident) is not True:
                return None
            report = db.execute("SELECT report FROM latest WHERE enrollment=?", (entry.key,)).fetchone()
            if not report or json.loads(report[0])["verdict"] != "wrong_greeting":
                return None
            claimed = db.execute(
                """UPDATE incidents SET proposed=1 WHERE id=? AND state='open'
                   AND failures>=2 AND proposed=0""", (entry.incident,),
            ).rowcount
            if claimed:
                return {"incident": entry.incident, "base_commit": entry.revision,
                        "failure": "wrong_greeting", "evidence_ref": json.loads(report[0])["evidence_ref"],
                        "remaining": 1, "human_approval": True, "auto_merge": False}
            return None

    def snapshot(self, entry: Enrollment):
        with self.transaction() as db:
            report = db.execute("SELECT report FROM latest WHERE enrollment=?", (entry.key,)).fetchone()
            case = db.execute("SELECT state,failures,proposed FROM incidents WHERE id=?", (entry.incident,)).fetchone()
            return {"latest": json.loads(report[0]) if report else None,
                    "incident": entry.incident if case else None, "status": case[0] if case else None,
                    "failures": case[1] if case else 0, "claimed": bool(case and case[2])}
