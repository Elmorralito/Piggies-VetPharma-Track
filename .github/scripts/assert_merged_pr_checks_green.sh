#!/usr/bin/env bash
# Gate a main-tip release: the squash/merge commit must map to a merged PR
# whose head commit had every individual check green (not only a SUCCESS rollup).
#
# Required check jobs (must be present and conclusion/state == success):
#   - Unittests Python (job: unittests-python)
#   - Code Quality Control (job: quality-control)
#   - Frontend Quality (job: frontend)
#   - Branch sync with main (job name: Not behind main)
#
# Env:
#   GITHUB_REPOSITORY  owner/name (required)
#   GITHUB_SHA         commit on main to gate (required)
#   GH_TOKEN           token with pull-requests:read + checks:read (required)
#
# Individual verdicts come from GraphQL statusCheckRollup contexts (needs
# checks:read). Do not call Checks REST check-runs — that 403s for
# GITHUB_TOKEN even with checks:write.
#
# Exit 0 only when the rollup is SUCCESS, every check/status is success, and
# all required jobs are present. Exit 1 otherwise (no tag published).
# Special case: subjects matching is_gitops_only_subject.sh exit 0 (skip gate).

set -euo pipefail

REPO="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}"
SHA="${GITHUB_SHA:?GITHUB_SHA is required}"
: "${GH_TOKEN:?GH_TOKEN is required}"

OWNER="${REPO%%/*}"
NAME="${REPO#*/}"

if [[ -z "${OWNER}" || -z "${NAME}" || "${OWNER}" == "${NAME}" ]]; then
  echo "::error::GITHUB_REPOSITORY must be owner/name, got '${REPO}'"
  exit 1
fi

echo "Resolving merged PR for commit ${SHA}…"

PRS_JSON="$(
  gh api \
    -H "Accept: application/vnd.github+json" \
    "repos/${REPO}/commits/${SHA}/pulls" \
    --paginate
)"

PR_COUNT="$(jq 'length' <<<"${PRS_JSON}")"
if [[ "${PR_COUNT}" -eq 0 ]]; then
  # GitHub occasionally returns an empty association list for merge commits
  # even when the tip is a merged PR (seen on #238). Fall back to parsing the
  # merge/squash subject before refusing to release.
  echo "commits/${SHA}/pulls returned no associations; trying commit-subject fallback…"
  SUBJECT="$(
    gh api \
      -H "Accept: application/vnd.github+json" \
      "repos/${REPO}/commits/${SHA}" \
      --jq '.commit.message' | head -n 1
  )"
  PR_NUMBER_FALLBACK=""
  if [[ "${SUBJECT}" =~ Merge\ pull\ request\ #([0-9]+) ]]; then
    PR_NUMBER_FALLBACK="${BASH_REMATCH[1]}"
  elif [[ "${SUBJECT}" =~ \(#([0-9]+)\)$ ]]; then
    PR_NUMBER_FALLBACK="${BASH_REMATCH[1]}"
  fi
  if [[ -z "${PR_NUMBER_FALLBACK}" ]]; then
    # argo-prod-deploy.yml pushes chore(gitops): image pins directly to main.
    # Those must not fail the release gate; Semantic Release skips them too.
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    if /bin/bash "${SCRIPT_DIR}/is_gitops_only_subject.sh" "${SUBJECT}"; then
      echo "::notice::Gitops-only commit on main (${SUBJECT}); skipping PR gate (no release tag)."
      exit 0
    fi
    echo "::error::No pull request associated with ${SHA}."
    echo "Direct pushes to main cannot publish a release tag; merge via a green PR."
    exit 1
  fi
  echo "Resolved PR #${PR_NUMBER_FALLBACK} from commit subject: ${SUBJECT}"
  PRS_JSON="$(
    gh api \
      -H "Accept: application/vnd.github+json" \
      "repos/${REPO}/pulls/${PR_NUMBER_FALLBACK}" \
      --jq '[.]'
  )"
fi

PR_JSON="$(
  jq -c --arg sha "${SHA}" '
    map(select(.merged_at != null and .merge_commit_sha == $sha))
    | if length > 0 then .[0]
      else map(select(.merged_at != null)) | .[0] // empty
      end
  ' <<<"${PRS_JSON}"
)"

if [[ -z "${PR_JSON}" || "${PR_JSON}" == "null" ]]; then
  echo "::error::Associated PR(s) for ${SHA} are not merged."
  jq -r '.[] | "- #\(.number) state=\(.state) merge_commit_sha=\(.merge_commit_sha // "null")"' <<<"${PRS_JSON}"
  exit 1
fi

PR_NUMBER="$(jq -r '.number' <<<"${PR_JSON}")"
MERGE_SHA="$(jq -r '.merge_commit_sha // empty' <<<"${PR_JSON}")"
PR_URL="$(jq -r '.html_url' <<<"${PR_JSON}")"
HEAD_SHA="$(jq -r '.head.sha' <<<"${PR_JSON}")"

echo "PR #${PR_NUMBER} (${PR_URL})"
echo "merge_commit_sha=${MERGE_SHA:-none}"
echo "head_sha=${HEAD_SHA}"

if [[ -n "${MERGE_SHA}" && "${MERGE_SHA}" != "${SHA}" ]]; then
  echo "::warning::Tip ${SHA} is not the PR merge commit (${MERGE_SHA}); still checking PR head checks."
fi

# --- Rollup + per-check contexts (GraphQL; works with GITHUB_TOKEN) ----------
ROLLUP_JSON="$(
  # GraphQL query is a literal; shellcheck SC2016 is expected.
  # shellcheck disable=SC2016
  gh api graphql \
    -f owner="${OWNER}" \
    -f name="${NAME}" \
    -f sha="${HEAD_SHA}" \
    -f query='
      query($owner: String!, $name: String!, $sha: GitObjectID!) {
        repository(owner: $owner, name: $name) {
          object(oid: $sha) {
            ... on Commit {
              statusCheckRollup {
                state
                contexts(first: 100) {
                  nodes {
                    ... on StatusContext {
                      context
                      state
                    }
                    ... on CheckRun {
                      name
                      conclusion
                      status
                    }
                  }
                }
              }
            }
          }
        }
      }
    '
)"

STATE="$(jq -r '.data.repository.object.statusCheckRollup.state // empty' <<<"${ROLLUP_JSON}")"
if [[ -z "${STATE}" ]]; then
  echo "::error::No statusCheckRollup on PR head ${HEAD_SHA}."
  echo "Refusing to publish a release tag without a green PR check rollup."
  jq . <<<"${ROLLUP_JSON}" >&2 || true
  exit 1
fi
echo "PR head statusCheckRollup.state=${STATE}"
if [[ "${STATE}" != "SUCCESS" ]]; then
  echo "::error::Merged PR #${PR_NUMBER} head rollup is ${STATE} (need SUCCESS)."
  echo "Refusing to publish the release tag."
  exit 1
fi

# Normalize GraphQL nodes into the same shapes the gate historically used.
CHECKS_JSON="$(
  jq '
    [
      .data.repository.object.statusCheckRollup.contexts.nodes[]?
      | select(.name != null)
      | {
          name: .name,
          status: ((.status // "COMPLETED") | ascii_downcase),
          conclusion: ((.conclusion // "") | ascii_downcase)
        }
    ]
    | group_by(.name)
    | map(.[-1])
    | {check_runs: .}
  ' <<<"${ROLLUP_JSON}"
)"

STATUSES_JSON="$(
  jq '
    {
      statuses: [
        .data.repository.object.statusCheckRollup.contexts.nodes[]?
        | select(.context != null)
        | {
            context: .context,
            state: ((.state // "") | ascii_downcase)
          }
      ]
    }
  ' <<<"${ROLLUP_JSON}"
)"

echo "Individual checks:"
jq -r '
  .check_runs
  | sort_by(.name)
  | .[]
  | "- \(.name): status=\(.status) conclusion=\(.conclusion // "null")"
' <<<"${CHECKS_JSON}"

echo "Commit statuses:"
jq -r '
  (.statuses // [])
  | if length == 0 then "- (none)"
    else
      sort_by(.context)
      | .[]
      | "- \(.context): state=\(.state)"
    end
' <<<"${STATUSES_JSON}"

FAILED_INDIVIDUAL="$(
  jq -r '
    [
      .check_runs[]
      | select(
          (.status != "completed")
          or ((.conclusion // "") != "success")
        )
      | "\(.name) [status=\(.status) conclusion=\(.conclusion // "null")]"
    ] | .[]
  ' <<<"${CHECKS_JSON}"
)"

FAILED_STATUSES="$(
  jq -r '
    [
      (.statuses // [])[]
      | select((.state // "") != "success")
      | "\(.context) [state=\(.state)]"
    ] | .[]
  ' <<<"${STATUSES_JSON}"
)"

GATE_FAIL=0

if [[ -n "${FAILED_INDIVIDUAL}" ]]; then
  echo "::error::One or more check runs were not individually green:"
  while IFS= read -r line; do
    [[ -z "${line}" ]] && continue
    echo "  - ${line}"
  done <<<"${FAILED_INDIVIDUAL}"
  GATE_FAIL=1
fi

if [[ -n "${FAILED_STATUSES}" ]]; then
  echo "::error::One or more commit statuses were not individually green:"
  while IFS= read -r line; do
    [[ -z "${line}" ]] && continue
    echo "  - ${line}"
  done <<<"${FAILED_STATUSES}"
  GATE_FAIL=1
fi

# Required release gate jobs — match job id or workflow/job display name.
# Each entry is a jq regex (case-insensitive) against check_run.name.
REQUIRED_PATTERNS=(
  '^(unittests-python|Unittests Python(/unittests-python)?)$'
  '^(quality-control|Code Quality Control(/quality-control)?)$'
  '^(frontend|Frontend Quality(/frontend)?)$'
  '^(Not behind main|branch-sync|Branch sync with main(/branch-sync)?)$'
)

MISSING_REQUIRED=()
for pattern in "${REQUIRED_PATTERNS[@]}"; do
  MATCHED="$(
    jq -r --arg re "${pattern}" '
      [
        .check_runs[]
        | select(.name | test($re; "i"))
        | .name
      ] | unique | .[]
    ' <<<"${CHECKS_JSON}"
  )"
  if [[ -z "${MATCHED}" ]]; then
    MISSING_REQUIRED+=("${pattern}")
    continue
  fi
  BAD_REQUIRED="$(
    jq -r --arg re "${pattern}" '
      [
        .check_runs[]
        | select(.name | test($re; "i"))
        | select(
            (.status != "completed")
            or ((.conclusion // "") != "success")
          )
        | "\(.name) [status=\(.status) conclusion=\(.conclusion // "null")]"
      ] | .[]
    ' <<<"${CHECKS_JSON}"
  )"
  if [[ -n "${BAD_REQUIRED}" ]]; then
    echo "::error::Required gate check is not green:"
    while IFS= read -r line; do
      [[ -z "${line}" ]] && continue
      echo "  - ${line}"
    done <<<"${BAD_REQUIRED}"
    GATE_FAIL=1
  else
    echo "Required OK: ${MATCHED}"
  fi
done

if [[ "${#MISSING_REQUIRED[@]}" -gt 0 ]]; then
  echo "::error::Required gate check(s) missing on PR head ${HEAD_SHA}:"
  for pattern in "${MISSING_REQUIRED[@]}"; do
    echo "  - pattern ${pattern}"
  done
  echo "Unittests, Code Quality Control, Frontend Quality, and Branch sync must all run and succeed before a release tag."
  GATE_FAIL=1
fi

CHECK_COUNT="$(jq '.check_runs | length' <<<"${CHECKS_JSON}")"
if [[ "${CHECK_COUNT}" -eq 0 ]]; then
  echo "::error::No check runs found on PR head ${HEAD_SHA}."
  GATE_FAIL=1
fi

if [[ "${GATE_FAIL}" -ne 0 ]]; then
  echo "Refusing to publish the release tag."
  exit 1
fi

echo "Merged PR #${PR_NUMBER}: rollup SUCCESS and all ${CHECK_COUNT} check run(s) individually green; release gate passed."
exit 0
