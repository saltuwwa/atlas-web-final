#!/bin/sh
# PostToolUse check for Edit/Write: exit 2 feeds the syntax error back to Claude.
f=$(jq -r '.tool_response.filePath // .tool_input.file_path // empty')
[ -f "$f" ] || exit 0

case "$f" in
  *.py)
    # ast.parse instead of py_compile so no __pycache__ is written.
    out=$(python3 -I -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read(),sys.argv[1])' "$f" 2>&1) || {
      echo "Python syntax error in $f:" >&2
      echo "$out" | tail -n 6 >&2
      exit 2
    } ;;
  *.js|*.cjs|*.mjs)
    out=$(node --check "$f" 2>&1) || {
      echo "JavaScript syntax error in $f:" >&2
      echo "$out" | head -n 8 >&2
      exit 2
    } ;;
esac
exit 0
