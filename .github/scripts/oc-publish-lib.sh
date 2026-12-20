#!/usr/bin/env bash
# Shared controller-owned Git publication support.
#
# Authentication
# --------------
# Controller publication uses the same explicit, non-logging mechanism that
# GitHub's own actions/checkout uses: an Authorization header carrying a
# base64-encoded `x-access-token:<token>` on the git invocation itself. The
# header is scoped to a single git call with `-c`, so it never touches
# credential helpers, never is written into .git/config, and cannot collide
# with a stale credential helper from another tool. The token value itself is
# never printed, exported, or committed. The credential actually available to
# the workflow is used: GH_TOKEN (UNIVERSAL_TOKEN when configured, otherwise
# the scoped github.token), falling back to GITHUB_TOKEN.
#
# Publication guards
# ------------------
# Nested Git repositories (mode 160000 gitlinks) and temporary/test trees such
# as .octmp/ are refused so they can never be staged or published by accident.

set -euo pipefail

OC_PUBLISH_TOKEN=""
OC_PUBLISH_AUTH_HEADER=""

oc_publish_token() {
  if [[ -n "${GH_TOKEN:-}" ]]; then
    OC_PUBLISH_TOKEN="$GH_TOKEN"
  elif [[ -n "${GITHUB_TOKEN:-}" ]]; then
    OC_PUBLISH_TOKEN="$GITHUB_TOKEN"
  else
    echo "::error title=Publication credential missing::No GH_TOKEN or GITHUB_TOKEN is available for controller Git publication." >&2
    return 1
  fi
  if [[ "${#OC_PUBLISH_TOKEN}" -lt 20 ]]; then
    echo "::error title=Publication credential invalid::The available GitHub credential is too short to be a valid token." >&2
    return 1
  fi
}

# Populates OC_PUBLISH_AUTH_HEADER. Never echoed by this library.
oc_publish_auth_header() {
  oc_publish_token || return 1
  OC_PUBLISH_AUTH_HEADER="AUTHORIZATION: basic $(printf 'x-access-token:%s' "$OC_PUBLISH_TOKEN" | base64 | tr -d '\n')"
}

# Runs a git command authenticated only for this single invocation.
#   oc_git_authed fetch origin main
oc_git_authed() {
  oc_publish_auth_header || return 1
  local git_server="$GITHUB_SERVER_URL"
  [[ -n "$git_server" ]] || git_server="https://github.com"
  git config --local --unset-all "http.$git_server/.extraheader" 2>/dev/null || true
  git config --local --unset-all "http.extraheader" 2>/dev/null || true
  GIT_CONFIG_SYSTEM=/dev/null GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 git -c credential.helper= -c core.askPass= -c "http.$git_server/.extraheader=$OC_PUBLISH_AUTH_HEADER" "$@"
}

# Pushes using the explicit auth mechanism; never relies on credential helpers.
#   oc_git_push --set-upstream origin feature/x
oc_git_push() {
  oc_git_authed push "$@"
}

oc_unstage_oversize_files() {
  local dir="${1:-.}"
  local limit="${OC_CHECKPOINT_MAX_FILE_BYTES:-5000000}"
  local artifact_dir="${OC_GENERATED_ARTIFACT_DIR:-${RUNNER_TEMP:-/tmp}/oc-generated}/files"
  local rel size dest
  [[ "$limit" =~ ^[0-9]+$ ]] || limit=5000000
  local -a staged_paths=()
  mapfile -d '' -t staged_paths < <(git -C "$dir" diff --cached --name-only -z --diff-filter=AMR)
  for rel in "${staged_paths[@]}"; do
    [[ -f "$dir/$rel" && ! -L "$dir/$rel" ]] || continue
    size="$(stat -c '%s' -- "$dir/$rel" 2>/dev/null || printf 0)"
    [[ "$size" =~ ^[0-9]+$ ]] || size=0
    (( size > limit )) || continue
    dest="$artifact_dir/$rel"
    mkdir -p "$(dirname "$dest")"
    # The public packaging step handles these like all other outputs.
    if cp -p -- "$dir/$rel" "$dest"; then
      echo "::warning title=Large checkpoint file moved to artifact::File exceeds the $limit-byte Git checkpoint limit."
    else
      echo "::warning title=Large checkpoint file skipped::Could not copy file to the artifact."
    fi
    git -C "$dir" reset -q -- "$rel" >/dev/null 2>&1 || true
  done
}

# Match exact runner tokens in staged blobs only. A PEM label in a library
# is ordinary content. Keep the tokens out of argv and the logs.
oc_unstage_runner_tokens() {
  local dir="$1" key status matches
  local -a tokens=() paths=()
  for key in NVIDIA_API_KEY UNIVERSAL_TOKEN OPENCODE_API_KEY COMPOSIO_API_KEY GH_TOKEN GITHUB_TOKEN; do
    [[ -z "${!key:-}" ]] || tokens+=("${!key}")
  done
  (( ${#tokens[@]} )) || return 0
  mapfile -d '' -t paths < <(git -C "$dir" diff --cached --name-only -z --diff-filter=ACMRT)
  (( ${#paths[@]} )) || return 0
  local offset
  matches="$(mktemp)" || return 1
  for ((offset=0; offset<${#paths[@]}; offset+=256)); do
    if printf '%s\n' "${tokens[@]}" | git -C "$dir" --literal-pathspecs grep --cached --no-textconv -F -l -z -f - -- "${paths[@]:offset:256}" >> "$matches"; then
      continue
    else
      status=$?
      if (( status != 1 )); then rm -f "$matches"; return 1; fi
    fi
  done
  if [[ -s "$matches" ]]; then
    git -C "$dir" --literal-pathspecs reset -q --pathspec-from-file="$matches" --pathspec-file-nul || { rm -f "$matches"; return 1; }
    echo "::warning::Omitted staged files containing a runner token. Other changes will be checkpointed."
  fi
  rm -f "$matches"
}

# Stage the worktree, omitting transient files and keeping nested repo checks.
# Usage: oc_guard_repo_publication [repo-dir]
oc_guard_repo_publication() {
  local dir="${1:-.}"
  if [[ ! -d "$dir/.git" && ! -f "$dir/.git" ]]; then
    echo "::error title=Publication guard error::$dir is not a Git repository." >&2
    return 1
  fi
  git -C "$dir" add -A >/dev/null || return 1
  git -C "$dir" reset -q -- .opencode/NEEDS_CLARIFICATION.md .opencode/needs-clarification.md || return 1
  if [[ -n "${OC_SDK_IGNORE_BASELINE:-}" ]] &&
     cmp -s "$OC_SDK_IGNORE_BASELINE" "$dir/.opencode/.gitignore" &&
     ! git -C "$dir" cat-file -e HEAD:.opencode/.gitignore 2>/dev/null; then
    git -C "$dir" reset -q -- .opencode/.gitignore || return 1
  fi
  oc_unstage_oversize_files "$dir"

  if git -C "$dir" ls-files -s | grep -E '^160000 ' >/dev/null; then
    echo "::error title=Nested repository publication blocked::Refusing to publish a nested Git repository (mode 160000 gitlink). Remove the nested .git directory and re-run." >&2
    git -C "$dir" reset -q || true
    return 1
  fi
  if git -C "$dir" ls-files | grep -E '(^|/)\.octmp(/|$)|(^|/)\.oc-tmp(/|$)' >/dev/null; then
    echo "::error title=Temporary tree publication blocked::Refusing to publish paths under .octmp/ or .oc-tmp/." >&2
    git -C "$dir" reset -q || true
    return 1
  fi
  oc_unstage_runner_tokens "$dir"
}

# Ensures a repository has the identity needed for committing.
oc_repo_identity() {
  local dir="${1:-.}"
  if [[ -z "$(git -C "$dir" config user.name 2>/dev/null || true)" ]]; then
    git -C "$dir" config user.name "github-actions[bot]"
    git -C "$dir" config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  fi
}
