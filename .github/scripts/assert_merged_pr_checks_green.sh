#!/usr/bin/env bash
# Gate a main-tip release: the squash/merge commit must map to a merged PR
# whose head commit check rollup was SUCCESS (green) at CI time.
#
# Env:
#   GITHUB_REPOSITORY  owner/name (required)
#   GITHUB_SHA         commit on main to gate (required)
#   GH_TOKEN           token with pull-requests:read + checks:read (required)
#
# Exit 0 when the associated merged PR head rollup is SUCCESS.
# Exit 1 otherwise (no PR, not merged, rollup missing/failed/pending).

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

# Associated PRs for a squash commit are the PR that produced it (groot preview).
PRS_JSON="$(
  gh api \
    -H "Accept: application/vnd.github+json" \
    "repos/${REPO}/commits/${SHA}/pulls" \
    --paginate
)"

PR_COUNT="$(jq 'length' <<<"${PRS_JSON}")"
if [[ "${PR_COUNT}" -eq 0 ]]; then
  echo "::error::No pull request associated with ${SHA}."
  echo "Direct pushes to main cannot publish a release tag; merge via a green PR."
  exit 1
fi

# Prefer a merged PR whose merge_commit_sha matches this tip (squash/merge).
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
  echo "::warning::Tip ${SHA} is not the PR merge commit (${MERGE_SHA}); still checking PR head rollup."
fi

# statusCheckRollup on the PR head is the same aggregate the merge box used.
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

# Emit a short context table for the job summary / logs.
jq -r '
  .data.repository.object.statusCheckRollup.contexts.nodes // []
  | map(
      if .name then
        "- check \(.name): status=\(.status // "?") conclusion=\(.conclusion // "?")"
      else
        "- status \(.context): \(.state // "?")"
      end
    )
  | .[]
' <<<"${ROLLUP_JSON}" || true

case "${STATE}" in
  SUCCESS)
    echo "Merged PR #${PR_NUMBER} was green at head ${HEAD_SHA}; release gate passed."
    exit 0
    ;;
  *)
    echo "::error::Merged PR #${PR_NUMBER} head rollup is ${STATE} (need SUCCESS)."
    echo "Refusing to publish the release tag."
    exit 1
    ;;
esac
