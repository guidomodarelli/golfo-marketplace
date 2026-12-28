#!/usr/bin/env bash
# Answers a pull request comment inside that same comment: it keeps the author's text, adds a divider and
# a delimited answer block below it, and re-reads GitHub to check both. Running it again replaces the
# block, so a comment always shows one answer, the current one.
#
# Usage:
#   answer-in-comment.sh --repo OWNER/REPO --pr N --comment ID --kind inline|general|review --body-file FILE
#
#   --body-file   the answer, already filled from a template of the plugin (`-` reads stdin). Its
#                 first line must be the status header every template has (`✅ **Fix aplicado**…`): free-form
#                 answers are rejected.
#
# When GitHub rejects the edit (HTTP 403, 404 or 422), the same answer goes out as a separate reply: in the
# thread for an inline comment, or as a new comment that links the original for the other kinds. That reply
# carries a marker, so running it again edits the reply instead of posting another.
#
# Prints `answer-in-comment: comment <id> mode=edited|reply url=<url>`.
# Exit code: 0 answered, 1 GitHub or verification failure, 2 bad usage.
set -euo pipefail

readonly EXIT_FAILURE=1
readonly EXIT_USAGE=2
readonly BLOCK_START='<!-- golfo-closeout:start -->'
readonly BLOCK_END='<!-- golfo-closeout:end -->'
# awk reads both delimiters from the environment.
export BLOCK_START BLOCK_END
readonly BLOCK_HEADING='### 📝 Respuesta'
# Status header of the templates: emoji and bold state. The emoji may lack its variation selector.
readonly STATUS_HEADER_PATTERN='^(✅|ℹ|⚠|💬)[^ ]* [*][*][^*]+[*][*]'
# Rejections that mean "this comment cannot be edited": any other error is a failure, not a fallback.
readonly EDIT_REJECTED_PATTERN='HTTP (403|404|422)'

repo="" pr="" comment="" kind="" body_file=""

fail() { printf 'answer-in-comment: %s\n' "$1" >&2; exit "${2:-$EXIT_FAILURE}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --repo|--pr|--comment|--kind|--body-file) [ $# -ge 2 ] || fail "$1 needs a value" "$EXIT_USAGE" ;;
  esac
  case "$1" in
    --repo) repo="$2"; shift 2 ;;
    --pr) pr="$2"; shift 2 ;;
    --comment) comment="$2"; shift 2 ;;
    --kind) kind="$2"; shift 2 ;;
    --body-file) body_file="$2"; shift 2 ;;
    *) fail "unexpected argument $1" "$EXIT_USAGE" ;;
  esac
done

[ -n "$repo" ] && [ -n "$pr" ] && [ -n "$comment" ] && [ -n "$body_file" ] \
  || fail "--repo, --pr, --comment and --body-file are required" "$EXIT_USAGE"
case "$kind" in
  inline) endpoint="repos/$repo/pulls/comments/$comment"; edit_method=PATCH; list_endpoint="repos/$repo/pulls/$pr/comments"; reply_base="repos/$repo/pulls/comments" ;;
  general) endpoint="repos/$repo/issues/comments/$comment"; edit_method=PATCH; list_endpoint="repos/$repo/issues/$pr/comments"; reply_base="repos/$repo/issues/comments" ;;
  review) endpoint="repos/$repo/pulls/$pr/reviews/$comment"; edit_method=PUT; list_endpoint="repos/$repo/issues/$pr/comments"; reply_base="repos/$repo/issues/comments" ;;
  *) fail "--kind must be inline, general or review" "$EXIT_USAGE" ;;
esac
if [ "$body_file" = "-" ]; then answer=$(cat); else
  [ -r "$body_file" ] || fail "cannot read --body-file $body_file" "$EXIT_USAGE"
  answer=$(cat "$body_file")
fi
[[ "$answer" =~ $STATUS_HEADER_PATTERN ]] || fail "the answer must start with a template header such as '✅ **Fix aplicado**': fill a template of codex-comment-closeout or inline-thread-autofix" "$EXIT_USAGE"
case "$answer" in *"$BLOCK_START"*|*"$BLOCK_END"*) fail "the answer must not hold the block delimiters; this script adds them" "$EXIT_USAGE" ;; esac

reply_marker="<!-- golfo-closeout:reply-to:$kind:$comment -->"

# Prints the author's text: the body without earlier answer blocks and without the back-link that older
# versions of the skill appended. A block without its end is an error, since cutting there could drop text
# of the author.
author_text() {
  awk '
    function bare(text) { sub(/\r$/, "", text); return text }
    { lines[NR] = $0 }
    END {
      kept = 0
      for (i = 1; i <= NR; i++) {
        if (bare(lines[i]) == ENVIRON["BLOCK_START"]) {
          for (finish = i + 1; finish <= NR && bare(lines[finish]) != ENVIRON["BLOCK_END"]; finish++) { }
          if (finish > NR) exit 3
          i = finish
          continue
        }
        if (bare(lines[i]) == "---" && index(lines[i + 1], "↪️ Respondido en [") == 1 && index(lines[i + 3], "<!-- inline-thread-autofix: issuecomment-backlink:") == 1) { i += 3; continue }
        output[++kept] = lines[i]
      }
      while (kept > 0 && bare(output[kept]) ~ /^[ \t]*$/) kept--
      for (i = 1; i <= kept; i++) print output[i]
    }'
}

without_carriage_returns() { printf '%s' "$1" | tr -d '\r'; }

# Prints the author's text of the given body plus the current answer block.
with_answer() {
  local original
  original=$(printf '%s\n' "$1" | author_text) || fail "$kind comment $comment in PR #$pr has an answer block without its end; fix it by hand, this edit was not published"
  printf '%s' "$original"$'\n\n'"$BLOCK_START"$'\n\n---\n\n'"$BLOCK_HEADING"$'\n\n'"$answer"$'\n\n'"$BLOCK_END"
}

# Edits the comment and checks the published body. Returns 1 when GitHub rejects the edit. On a mismatch the
# next attempt starts from the text just read, never from the earlier copy: the author may have edited the
# comment in between, and resending the old text would delete that.
edit_original() {
  local error_output attempt published new_body
  for attempt in 1 2 3; do
    new_body=$(with_answer "$current_body") || exit "$EXIT_FAILURE"
    if ! error_output=$(gh api -X "$edit_method" "$endpoint" -f body="$new_body" 2>&1 >/dev/null); then
      if [[ "$error_output" =~ $EDIT_REJECTED_PATTERN ]]; then return 1; fi
      fail "editing $kind comment $comment in PR #$pr (repo $repo) failed: $error_output"
    fi
    published=$(gh api "$endpoint" --jq .body) || fail "could not re-read $kind comment $comment in PR #$pr after editing it"
    if [ "$(without_carriage_returns "$published")" = "$(without_carriage_returns "$new_body")" ]; then return 0; fi
    current_body="$published"
  done
  fail "$kind comment $comment in PR #$pr does not hold the original text plus the answer after editing it"
}

# Publishes the answer apart, or edits the one a previous run published. Prints its URL.
publish_reply() {
  local original_url="$1" reply_body="$answer" previous_reply
  if [ "$kind" != "inline" ]; then
    reply_body="↩️ En respuesta a [este comentario]($original_url)."$'\n\n---\n\n'"$answer"
  fi
  reply_body="$reply_body"$'\n\n'"$reply_marker"
  previous_reply=$(gh api --paginate "$list_endpoint" --jq ".[] | select(.body // \"\" | contains(\"$reply_marker\")) | .id") \
    || fail "could not look for an earlier reply to $kind comment $comment in PR #$pr"
  previous_reply=$(printf '%s\n' "$previous_reply" | sed -n '1p')
  if [ -n "$previous_reply" ]; then
    gh api -X PATCH "$reply_base/$previous_reply" -f body="$reply_body" --jq .html_url
  elif [ "$kind" = "inline" ]; then
    gh api -X POST "repos/$repo/pulls/$pr/comments/$comment/replies" -f body="$reply_body" --jq .html_url
  else
    gh api -X POST "$list_endpoint" -f body="$reply_body" --jq .html_url
  fi
}

original_url=$(gh api "$endpoint" --jq .html_url) || fail "$kind comment $comment in PR #$pr (repo $repo) could not be read; nothing was published"
# Read right before the edit: GitHub replaces the whole body, so an older copy would undo the author's changes.
current_body=$(gh api "$endpoint" --jq .body) || fail "$kind comment $comment in PR #$pr (repo $repo) could not be read; nothing was published"

if edit_original; then
  mode=edited answer_url="$original_url"
else
  mode=reply
  answer_url=$(publish_reply "$original_url") || fail "GitHub rejected both the edit and the separate reply for $kind comment $comment in PR #$pr"
  [ -n "$answer_url" ] || fail "GitHub did not return the URL of the reply to $kind comment $comment in PR #$pr"
fi
printf 'answer-in-comment: comment %s mode=%s url=%s\n' "$comment" "$mode" "$answer_url"
