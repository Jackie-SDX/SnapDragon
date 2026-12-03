#!/usr/bin/env bash
# Decide whether a prior native OpenCode transcript is worth importing.
# Completed tasks should resume from the durable Git branch + issue history,
# not re-import their finished transcript.
oc_should_restore_native_session() {
  local phase="${1:-}"
  local status="${2:-}"
  [[ "$phase" != "completed" && "$status" != "complete" ]]
}
