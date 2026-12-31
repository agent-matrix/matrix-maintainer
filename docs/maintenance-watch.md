# Owner-enrolled maintenance watch

This private Python interface is dormant. A local operator opens one Watch per
tenant with a protected SQLite path, a trusted epoch-seconds clock, a reader
for current signed-off owner scope and a reader for exact approved repair
revisions. Supply a validated LM-015 eligible row via Enrollment.from_catalog.
Approval must match the full enrollment, including artifact, fixture, revision,
environment, owner, expiry and daily permission. Repository discovery supplies
none of these permissions.

Call schedule on a release or at most once per approved UTC day. Immediately
before the isolated read use dispatch. Enforce the returned revision, deadline,
single invocation and zero tokens in the runner. Only the trusted observer
adapter may call record. It must authenticate evidence and bind a unique
evidence reference to the returned request_id. The ledger has no public
endpoint and cannot authenticate arbitrary input. An inconclusive read with
no invocation permits one explicit retry within the original deadline.
A lost reply remains unresolved. Inspect and reconcile manually.

Two distinct independent wrong greetings allow one atomic proposal reservation
after a separate approval. This returns a redacted incident reference, evidence
reference and base commit. An operator must resolve that reference privately
and supply LM-043 with an approved Case, scoped paths, fixture, independent
regression controls and its own grant. A handoff is never authority to run a
patch. A newer passing independently approved revision closes the original
watch. Enroll a new release separately. A failed or interrupted handoff needs
manual reconciliation.

Run `python -m pytest -q tests/test_lm_maintenance_watch.py`. The paired workflow
also runs two wrong greetings and one corrected response through a pinned
LM-047 inspector and the LM-010 oracle in a separate process. The HTTP calls
are real and loopback-only. The checkout selection, candidate revision and
approval are synthetic. This test cannot certify a repaired server.

For rollback call pause, stop supplying jobs, cancel pending runner activity
and retain the private file for reconciliation. The original scanner,
dispatcher and repository workflows never import this module.
