#!/usr/bin/env bash
# Evaluate the saved phase before preparation changes the branch state.
oc_should_restore_native_session() {
  case "${OC_REQUEST_MODE:-}" in
    new|restart|remember|forget) return 1 ;;
    recover) return 0 ;;
  esac
  [[ "${1:-}" != completed && "${2:-}" != complete ]]
}
