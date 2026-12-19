# OpenCode run records

[The controller](../../.github/workflows/opencode.yml) runs [oc-deliverables.mjs](../../.github/scripts/oc-deliverables.mjs) after the attempt. The public `opencode-generated-<run_id>-<attempt>` Actions artifact contains `run.json` and any staged deliverables under `deliverables/`. Retention is 90 days. No per-run files are committed here.

## Schema version 2

| Field | Meaning |
|---|---|
| `schema_version` | Integer `2` |
| `run_id`, `attempt`, `issue` | Workflow run ID and rerun attempt as strings, thread number as a number |
| `version`, `controller_sha` | Resolved OpenCode version and controller revision when available |
| `start_sha`, `checkpoint_sha` | Session starting revision and confirmed new remote checkpoint, or null for no new checkpoint |
| `agent_outcome`, `termination` | Attempt outcome and stop reason. A setup failure can produce `not_started` and `setup_failed`. |
| `setup_seconds`, `first_event_seconds` | Job start to agent launch and agent launch to first content or tool event. Missing measurements are null. |
| `delivery_digest` | SHA-256 of the sorted file names and SHA-256 values, or null when there are no files |
| `attempt_seconds`, `deliverables` | Elapsed attempt seconds and number of staged files |

This record precedes result publication. For the final workflow status inspect the run, the bot reply and the saved session revision. A verified checkpoint confirms remote persistence only. Test and CI evidence must refer to the delivered revision.

The native session uses a separate encrypted draft release asset. Its verified location is indexed on `oc/ledger`. The task record there adds `trigger` and an ordered list of `deliveries` with asset IDs and SHA-256 checksums. The controller keeps raw transcripts, tool traces and logs out of the public run record.
