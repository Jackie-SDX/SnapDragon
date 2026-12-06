#!/usr/bin/env bash
# Decide whether a prior native OpenCode transcript is worth importing.
# Completed and checkpointed attempts resume from the durable Git branch +
# issue history. Re-importing a stopped transcript is redundant and can be
# prohibitively expensive on a fresh runner.
oc_should_restore_native_session() {
  local phase="${1:-}"
  local status="${2:-}"
  [[ "$phase" != "completed" && "$phase" != "checkpointed" && "$status" != "complete" ]]
}
