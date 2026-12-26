#!/usr/bin/env bash
# Regression test for task completion after completing an argument (#797).
# Written with OpenAI Codex.

source devtools/completion.bash
set -o errexit

# A distro loader would register a new handler for the script, bypassing
# _my_default_completion the next time we try to complete the action.
unexpected-loader() {
  echo "Unexpected fallback for $1" >&2
  exit 1
}
_comp_fallback=unexpected-loader

complete-action() {
  COMP_WORDS=(build/py.sh min)
  COMP_CWORD=1
  COMPREPLY=()
  _my_default_completion build/py.sh min build/py.sh
  test "${COMPREPLY[*]}" = minimal
}

complete-action
COMP_WORDS=(build/py.sh minimal devtools/completion.ba)
COMP_CWORD=2
COMPREPLY=()
_my_default_completion build/py.sh devtools/completion.ba minimal
test "${COMPREPLY[*]}" = devtools/completion.bash
complete-action
