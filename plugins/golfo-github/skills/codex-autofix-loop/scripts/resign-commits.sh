#!/usr/bin/env bash
# resign-commits.sh
# Signs every commit of a pull request again and force-pushes the branch, without
# changing its content. It rewrites published history: codex-autofix-loop runs it only
# after the user authorized it for that pull request.
#
# It works in its own temporary clone and refuses to push unless all of these hold:
#   - the remote head is still --expected-head (checked before, and again by the push lease)
#   - the range has no merge commits, which a rebase would flatten
#   - each rewritten commit keeps its tree, author, author date and message, and is signed
#
# Usage:
#   resign-commits.sh --repo OWNER/REPO --pr NUMBER --expected-head SHA
#
# --expected-head is the full SHA of the head the user authorized to rewrite.
#
# Exit codes (one line on stdout, except for invalid usage):
#   0  RESIGNED <old-head> <new-head>   pushed; the new commits still need review and CI
#   1  FAILED <reason>                  nothing was pushed
#   2  invalid usage

set -uo pipefail

readonly EXIT_RESIGNED=0
readonly EXIT_FAILED=1
readonly EXIT_USAGE=2
readonly REPOSITORY_PATTERN='^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'
readonly PULL_REQUEST_PATTERN='^[1-9][0-9]*$'
readonly COMMIT_PATTERN='^[0-9a-f]{40}$'

repository=""
pull_request=""
expected_head=""

print_usage() {
  sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'
}

fail_usage() {
  echo "resign-commits: $1" >&2
  print_usage >&2
  exit "$EXIT_USAGE"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) repository="${2:-}"; shift 2 || shift ;;
    --pr) pull_request="${2:-}"; shift 2 || shift ;;
    --expected-head) expected_head="${2:-}"; shift 2 || shift ;;
    -h|--help) print_usage; exit 0 ;;
    *) fail_usage "unknown argument: $1" ;;
  esac
done

[[ "$repository" =~ $REPOSITORY_PATTERN ]] || fail_usage "--repo must be OWNER/REPO"
[[ "$pull_request" =~ $PULL_REQUEST_PATTERN ]] || fail_usage "--pr must be a pull request number"
[[ "$expected_head" =~ $COMMIT_PATTERN ]] || fail_usage "--expected-head must be a full commit SHA"

work_directory="$(mktemp -d)"
trap 'rm -rf "$work_directory"' EXIT
readonly CLONE="$work_directory/clone"
readonly ERROR_FILE="$work_directory/error"
export GIT_TERMINAL_PROMPT=0

fail() {
  echo "FAILED $1"
  exit "$EXIT_FAILED"
}

# One line with the last error, short enough for the notification of the loop.
last_error() {
  tr '\n' ' ' < "$ERROR_FILE" | cut -c1-300
}

# The credentials of gh, so HTTPS remotes work even without a configured git helper.
git_remote() {
  git -c credential.helper='!gh auth git-credential' "$@" 2>"$ERROR_FILE"
}

# What must survive the rewrite, for every commit of the range in order.
describe_commits() {
  git -C "$CLONE" log --reverse --format='%T%n%an <%ae> %at%n%B%x00' "$1" | git hash-object --stdin
}

pull_request_data="$(gh api "repos/${repository}/pulls/${pull_request}" \
  --jq '.head.sha, .head.ref, .head.repo.clone_url, .base.ref, .base.repo.clone_url' 2>"$ERROR_FILE")" ||
  fail "no se pudo leer el PR #${pull_request} de ${repository}: $(last_error)"
{ read -r remote_head; read -r head_branch; read -r head_url; read -r base_branch; read -r base_url; } <<<"$pull_request_data"

[[ "$remote_head" == "$expected_head" ]] ||
  fail "el head del PR es ${remote_head}, no ${expected_head}: la rama avanzó desde la autorización"

git_remote clone --quiet --no-tags --single-branch --branch "$head_branch" "$head_url" "$CLONE" ||
  fail "no se pudo clonar ${head_branch}: $(last_error)"
[[ "$(git -C "$CLONE" rev-parse HEAD)" == "$expected_head" ]] ||
  fail "la rama ${head_branch} ya no está en ${expected_head}: avanzó desde la autorización"
git_remote -C "$CLONE" fetch --quiet --no-tags "$base_url" "refs/heads/${base_branch}" ||
  fail "no se pudo traer ${base_branch}: $(last_error)"
merge_base="$(git -C "$CLONE" merge-base HEAD FETCH_HEAD)" ||
  fail "la rama ${head_branch} no comparte historia con ${base_branch}"

[[ -z "$(git -C "$CLONE" rev-list --merges "${merge_base}..HEAD")" ]] ||
  fail "la rama tiene merge commits y re-firmarla los aplanaría: hay que resolverlo a mano"

git -C "$CLONE" rebase --quiet --force-rebase -S "$merge_base" </dev/null >"$ERROR_FILE" 2>&1 ||
  fail "no se pudieron re-firmar los commits (revisá la clave de firma de git): $(last_error)"
new_head="$(git -C "$CLONE" rev-parse HEAD)"

[[ "$(describe_commits "${merge_base}..${new_head}")" == "$(describe_commits "${merge_base}..${expected_head}")" ]] ||
  fail "los commits re-firmados no conservan el contenido, el autor o el mensaje de los originales"
while read -r commit; do
  git -C "$CLONE" cat-file commit "$commit" | sed '/^$/q' | grep -q '^gpgsig' ||
    fail "el commit ${commit} quedó sin firmar"
done < <(git -C "$CLONE" rev-list "${merge_base}..${new_head}")

git_remote -C "$CLONE" push --quiet --force-with-lease="refs/heads/${head_branch}:${expected_head}" \
  origin "HEAD:refs/heads/${head_branch}" ||
  fail "GitHub rechazó el push de ${head_branch}: $(last_error)"

echo "RESIGNED ${expected_head} ${new_head}"
exit "$EXIT_RESIGNED"
