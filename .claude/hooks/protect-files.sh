#!/bin/sh
# PreToolUse guard for Edit/Write: exit 2 blocks the tool call and shows stderr to Claude.
f=$(jq -r '.tool_input.file_path // empty')
[ -n "$f" ] || exit 0
root=${CLAUDE_PROJECT_DIR:-$(pwd)}

case "$(basename "$f")" in
  .env.example) ;;
  .env|.env.*)
    echo "Blocked: $f holds generated local secrets (setup.sh / start.sh own it, and the database volume depends on it). Ask the user to change it by hand; edit .env.example for documented defaults." >&2
    exit 2 ;;
esac

case "$f" in
  */migrations/versions/*.py)
    # Only committed-or-staged revisions are frozen; a revision being written now is still editable.
    if git -C "$root" ls-files --error-unmatch -- "$f" >/dev/null 2>&1; then
      echo "Blocked: $f is an existing Alembic revision that may already be applied. Add a new revision in db/migrations/versions/ instead (routine: .claude/skills/new-migration/SKILL.md)." >&2
      exit 2
    fi ;;
esac
exit 0
