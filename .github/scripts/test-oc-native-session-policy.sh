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
assert_restore checkpointed active
assert_restore checkpointed checkpointed
assert_skip working complete
assert_restore working active
assert_restore waiting waiting
assert_restore "" ""
OC_REQUEST_MODE=restart assert_skip working active
OC_REQUEST_MODE=new assert_skip working active
OC_REQUEST_MODE=remember assert_skip working active
OC_REQUEST_MODE=forget assert_skip working active
OC_REQUEST_MODE=recover assert_restore completed complete
echo "native OpenCode restore policy: OK"
