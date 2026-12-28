#!/usr/bin/env bash
# Closes one reviewer comment (Codex or Claude) with the template of codex-comment-closeout/SKILL.md:
# reaction, answer with the variant's template inside the reviewer's own comment, and resolution of the
# inline thread. tools/answer-in-comment edits the comment, checks it and, only when GitHub rejects the
# edit, publishes a separate reply.
#
# Usage:
#   closeout.sh --repo OWNER/REPO --pr N --comment ID --kind inline|general|review
#               --variant resolved|no-change|failed [--sha SHA] [--summary TEXT] [--verification TEXT]
#               [--reason TEXT] [--details-file FILE] [--review-node-id NODE_ID] [--reviewer codex|claude]
#
#   --reviewer           the bot whose comment is closed (default codex); it names the bot in the answer.
#   --variant resolved   needs --sha (full commit sha), --summary and --verification; waits until that
#                        commit is in the PR head before publishing, so the link never points to a commit
#                        GitHub hides. --verification names the automated check that fails without the fix
#                        (a regression test, a lint rule, a pre-push or CI check, an e2e spec) or says
#                        «no aplica: <motivo>».
#   --variant no-change  takes --reason; reacts 👎 and resolves an inline thread.
#   --variant failed     takes --reason; no reaction and no resolution.
#   --details-file       Markdown (lists, sublists, code) for the collapsible «Más detalles» section.
#   --kind review        a review body: needs --review-node-id for the reaction.
#   --summary, --verification and --reason accept Markdown, so several changes can be a list.
#
# Environment: CLOSEOUT_WAIT_ATTEMPTS (default 12) and CLOSEOUT_WAIT_SECONDS (default 5) bound the wait
# for the commit. Exit code: 0 closed, 1 GitHub or verification failure, 2 bad usage.
set -euo pipefail

readonly EXIT_FAILURE=1
readonly EXIT_USAGE=2
readonly SHORT_SHA_LENGTH=7
readonly DEFAULT_REVIEWER=codex
# The templates of SKILL.md live in these files, the single source for the skill and this script.
TEMPLATE_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")/../templates" && pwd)"
readonly TEMPLATE_DIRECTORY
ANSWER_SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../tools/answer-in-comment" && pwd)/answer-in-comment.sh"
readonly ANSWER_SCRIPT
wait_attempts="${CLOSEOUT_WAIT_ATTEMPTS:-12}"
wait_seconds="${CLOSEOUT_WAIT_SECONDS:-5}"

repo="" pr="" comment="" kind="" variant="" sha="" summary="" verification="" reason="" details_file="" details="" review_node_id=""
reviewer="$DEFAULT_REVIEWER"

fail() { printf 'closeout: %s\n' "$1" >&2; exit "${2:-$EXIT_FAILURE}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --repo) repo="${2:-}"; shift 2 ;;
    --pr) pr="${2:-}"; shift 2 ;;
    --comment) comment="${2:-}"; shift 2 ;;
    --kind) kind="${2:-}"; shift 2 ;;
    --variant) variant="${2:-}"; shift 2 ;;
    --sha) sha="${2:-}"; shift 2 ;;
    --summary) summary="${2:-}"; shift 2 ;;
    --verification) verification="${2:-}"; shift 2 ;;
    --reason) reason="${2:-}"; shift 2 ;;
    --details-file) details_file="${2:-}"; shift 2 ;;
    --review-node-id) review_node_id="${2:-}"; shift 2 ;;
    --reviewer) reviewer="${2:-}"; shift 2 ;;
    *) fail "unexpected argument $1" "$EXIT_USAGE" ;;
  esac
done

[ -n "$repo" ] && [ -n "$pr" ] && [ -n "$comment" ] || fail "--repo, --pr and --comment are required" "$EXIT_USAGE"
case "$kind" in inline|general|review) ;; *) fail "--kind must be inline, general or review" "$EXIT_USAGE" ;; esac
case "$variant" in resolved|no-change|failed) ;; *) fail "--variant must be resolved, no-change or failed" "$EXIT_USAGE" ;; esac
# Name the templates give the reviewer bot.
case "$reviewer" in
  codex) reviewer_name="Codex" ;;
  claude) reviewer_name="Claude" ;;
  *) fail "--reviewer must be codex or claude, got '$reviewer'" "$EXIT_USAGE" ;;
esac
if [ "$variant" = "resolved" ]; then
  [ -n "$sha" ] && [ -n "$summary" ] || fail "--variant resolved needs --sha and --summary" "$EXIT_USAGE"
  # A fixed finding says which automated check keeps it from coming back, or why none applies.
  [ -n "$verification" ] || fail "--variant resolved needs --verification: the check that fails without the fix (test, lint rule, pre-push or CI check, e2e spec), or 'no aplica: <motivo>'" "$EXIT_USAGE"
fi
if [ -n "$details_file" ]; then
  [ -r "$details_file" ] || fail "cannot read --details-file $details_file" "$EXIT_USAGE"
  details=$(cat "$details_file")
fi
if [ "$kind" = "review" ] && [ -z "$review_node_id" ]; then fail "--kind review needs --review-node-id" "$EXIT_USAGE"; fi

# The commit must be in the PR head (identical to it or behind it) before the answer links it.
wait_for_commit_in_head() {
  local attempt head status
  for attempt in $(seq 1 "$wait_attempts"); do
    head=$(gh pr view "$pr" --repo "$repo" --json headRefOid -q .headRefOid 2>/dev/null || true)
    if [ -n "$head" ]; then
      status=$(gh api "repos/$repo/compare/$sha...$head" --jq .status 2>/dev/null || true)
      case "$status" in identical|ahead) return 0 ;; esac
    fi
    [ "$attempt" -lt "$wait_attempts" ] && sleep "$wait_seconds"
  done
  fail "commit ${sha:0:$SHORT_SHA_LENGTH} is not in the head of PR #$pr after $wait_attempts attempts (repo $repo)"
}

# Fills the variant's template like SKILL.md says: a section (a `####` heading, the `<details>` block or the
# run link, up to the next one) whose value is empty is dropped whole; outside the Action there is no run. Values reach awk through the environment, so their text is never read as escapes or regex
# replacements.
build_body() {
  local template="$TEMPLATE_DIRECTORY/$variant.md"
  [ -r "$template" ] || fail "template $template is missing"
  CLOSEOUT_SHORT_SHA="${sha:0:$SHORT_SHA_LENGTH}" CLOSEOUT_COMMIT_URL="https://github.com/$repo/commit/$sha" \
    CLOSEOUT_SUMMARY="$summary" CLOSEOUT_VERIFICATION="$verification" CLOSEOUT_REASON="$reason" CLOSEOUT_DETAILS="$details" CLOSEOUT_RUN_URL="${CLOSEOUT_RUN_URL:-}" \
    CLOSEOUT_REVIEWER_NAME="$reviewer_name" \
    awk '
      BEGIN {
        values["sha_corto"] = ENVIRON["CLOSEOUT_SHORT_SHA"]; values["commit_url"] = ENVIRON["CLOSEOUT_COMMIT_URL"]
        values["resumen"] = ENVIRON["CLOSEOUT_SUMMARY"]; values["motivo"] = ENVIRON["CLOSEOUT_REASON"]
        values["verificacion"] = ENVIRON["CLOSEOUT_VERIFICATION"]; values["detalles"] = ENVIRON["CLOSEOUT_DETAILS"]
        values["run_url"] = ENVIRON["CLOSEOUT_RUN_URL"]; values["revisor"] = ENVIRON["CLOSEOUT_REVIEWER_NAME"]
        optional_count = split("resumen motivo verificacion detalles run_url", optional, " ")
      }
      # One left-to-right pass over the template line: an inserted value is never scanned again, so a
      # summary or reason that mentions "{{motivo}}" stays literal instead of expanding forever.
      function fill(text,    output, start, finish, name) {
        output = ""
        while ((start = index(text, "{{")) > 0) {
          output = output substr(text, 1, start - 1)
          text = substr(text, start + 2)
          finish = index(text, "}}")
          name = finish ? substr(text, 1, finish - 1) : ""
          if (finish && (name in values)) { output = output values[name]; text = substr(text, finish + 2) }
          else output = output "{{"
        }
        return output text
      }
      function flush_section() { if (!dropped) printf "%s", section; section = ""; dropped = 0 }
      /^#### / || /^<details>/ || /^🔗 / { flush_section() }
      {
        line = $0
        for (position = 1; position <= optional_count; position++)
          if (index(line, "{{" optional[position] "}}") && values[optional[position]] == "") dropped = 1
        section = section fill(line) "\n"
      }
      END { flush_section() }' "$template"
}

react() {
  local content
  case "$variant" in resolved) content="+1" ;; no-change) content="-1" ;; failed) return 0 ;; esac
  case "$kind" in
    inline) gh api -X POST "repos/$repo/pulls/comments/$comment/reactions" -f content="$content" >/dev/null ;;
    general) gh api -X POST "repos/$repo/issues/comments/$comment/reactions" -f content="$content" >/dev/null ;;
    review)
      local graphql_content="THUMBS_UP"
      [ "$content" = "-1" ] && graphql_content="THUMBS_DOWN"
      gh api graphql -f query='mutation($id:ID!,$content:ReactionContent!){addReaction(input:{subjectId:$id,content:$content}){reaction{content}}}' -F id="$review_node_id" -F content="$graphql_content" >/dev/null
      ;;
  esac
}

needs_thread() { [ "$kind" = "inline" ] && [ "$variant" != "failed" ]; }

# The thread of an inline comment, through every page of review threads ($endCursor, as `gh api
# --paginate` requires for GraphQL). It runs before anything is published: a comment without a thread
# fails without a reaction or an answer.
find_thread() {
  local owner="${repo%%/*}" name="${repo#*/}"
  gh api graphql --paginate -f query='query($owner:String!,$repo:String!,$pr:Int!,$endCursor:String){repository(owner:$owner,name:$repo){pullRequest(number:$pr){reviewThreads(first:100,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{id comments(first:100){nodes{databaseId}}}}}}}' -F owner="$owner" -F repo="$name" -F pr="$pr" --jq ".data.repository.pullRequest.reviewThreads.nodes[] | select(any(.comments.nodes[]; .databaseId == $comment)) | .id"
}

resolve_thread() {
  needs_thread || { printf 'false'; return 0; }
  gh api graphql -f query='mutation($threadId:ID!){resolveReviewThread(input:{threadId:$threadId}){thread{isResolved}}}' -F threadId="$thread_id" --jq .data.resolveReviewThread.thread.isResolved
}

[ "$variant" = "resolved" ] && wait_for_commit_in_head
thread_id=""
if needs_thread; then
  thread_id=$(find_thread) || true
  # A comment belongs to one thread; keep the first line if the lookup printed more.
  thread_id=$(printf '%s\n' "$thread_id" | sed -n '1p')
  [ -n "$thread_id" ] || fail "no review thread holds comment $comment in PR #$pr (repo $repo); nothing was published"
fi
body=$(build_body)
react
answer_result=$(printf '%s\n' "$body" | bash "$ANSWER_SCRIPT" --repo "$repo" --pr "$pr" --comment "$comment" --kind "$kind" --body-file -) \
  || fail "the answer to comment $comment in PR #$pr could not be published"
resolved=$(resolve_thread)
printf 'closeout: comment %s %s resolved=%s %s\n' "$comment" "$variant" "$resolved" "${answer_result#*comment "$comment" }"
