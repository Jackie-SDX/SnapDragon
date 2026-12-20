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
  local rel size dest scan_status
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
    if grep -Eq '(nvapi-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|opencode_[A-Za-z0-9_-]{20,}|comp_[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{20,}|Bearer[[:space:]]+[A-Za-z0-9._-]{20,}|-----BEGIN (OPENSSH |RSA |EC |DSA )?PRIVATE KEY-----)' "$dir/$rel"; then
      echo "::warning title=Large file excluded from artifact::$rel exceeded the Git checkpoint limit and matched a credential pattern; it was not copied to the Actions artifact."
    else
      scan_status=$?
      if (( scan_status == 1 )); then
        if cp -p -- "$dir/$rel" "$dest"; then
          echo "::warning title=Large checkpoint file moved to artifact::$rel ($size bytes) exceeds the $limit-byte Git checkpoint limit; preserved in the short-lived Actions artifact."
        else
          echo "::warning title=Large checkpoint file skipped::$rel ($size bytes) exceeds the Git checkpoint limit and could not be copied to the artifact."
        fi
      else
        echo "::warning title=Large file excluded from artifact::$rel exceeded the Git checkpoint limit and could not be scanned for credentials; it was not copied to the Actions artifact."
      fi
    fi
    git -C "$dir" reset -q -- "$rel" >/dev/null 2>&1 || true
  done
}

# Stops publication when the staged tree contains structures that must never
# be staged or published: nested Git repositories (mode 160000 gitlinks) and
# temporary/test directories such as .octmp/. Also refuses high-confidence
# secret material. Runs `git add -A` itself so the check is authoritative, and
# unstages everything when it refuses.
#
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
  node "$(dirname "${BASH_SOURCE[0]}")/oc-deliverables.mjs" --check-index "$dir" || return 1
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
  if git -C "$dir" diff --cached --binary | grep -Ei "(nvapi-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|opencode_[A-Za-z0-9_-]{20,}|comp_[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{20,}|Bearer[[:space:]]+[A-Za-z0-9._-]{20,}|-----BEGIN (OPENSSH |RSA |EC |DSA )?PRIVATE KEY-----)" >/dev/null; then
    echo "::error title=Secret material detected::Refusing to publish a staged diff containing a high-confidence credential pattern." >&2
    git -C "$dir" reset -q || true
    return 1
  fi
  return 0
}

# Ensures a repository has the identity needed for committing.
oc_repo_identity() {
  local dir="${1:-.}"
  if [[ -z "$(git -C "$dir" config user.name 2>/dev/null || true)" ]]; then
    git -C "$dir" config user.name "github-actions[bot]"
    git -C "$dir" config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  fi
}
