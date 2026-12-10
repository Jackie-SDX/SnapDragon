#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=.github/scripts/oc-native-session-policy.sh
source "$(dirname "$0")/oc-native-session-policy.sh"

assert_restore() {
  if ! oc_should_restore_native_session "$1" "$2"; then
    echo "FAIL: expected restore for phase=$1 status=$2" >&2
    exit 1
  fi
}
assert_skip() {
  if oc_should_restore_native_session "$1" "$2"; then
    echo "FAIL: expected skip for phase=$1 status=$2" >&2
    exit 1
  fi
}

assert_skip completed complete
assert_skip completed active
assert_skip checkpointed active
assert_skip checkpointed checkpointed
assert_skip working complete
assert_restore working active
assert_restore waiting waiting
assert_restore "" ""
echo "native OpenCode restore policy: OK"
