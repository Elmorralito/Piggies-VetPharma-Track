#!/usr/bin/env bash
# Unit checks for is_gitops_only_subject.sh (no network, no gh).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="${ROOT}/is_gitops_only_subject.sh"

fail=0
assert_exit() {
  local want="$1"
  local subject="$2"
  local label="$3"
  set +e
  "${BIN}" "${subject}"
  local got=$?
  set -e
  if [[ "${got}" -ne "${want}" ]]; then
    echo "FAIL: ${label}: subject='${subject}' want=${want} got=${got}"
    fail=1
  else
    echo "OK: ${label}"
  fi
}

assert_exit 0 "chore(gitops): bump prod image tag to 1.46.5" "gitops bump"
assert_exit 0 "chore(gitops): anything else" "gitops prefix only"
assert_exit 1 "chore: bump something" "plain chore"
assert_exit 1 "fix: release gate" "fix commit"
assert_exit 1 "feat: add feature (#123)" "feat with PR ref"
assert_exit 1 "" "empty subject"
assert_exit 1 "Chore(gitops): wrong case" "case sensitive"

if [[ "${fail}" -ne 0 ]]; then
  echo "test_is_gitops_only_subject.sh failed"
  exit 1
fi
echo "test_is_gitops_only_subject.sh passed"
