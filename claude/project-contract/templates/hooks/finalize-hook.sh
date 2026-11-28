#!/bin/sh
PRAXION_HOOK_NAME=$(basename "$0"); export PRAXION_HOOK_NAME
exec "$(dirname "$0")/praxion-run" git-finalize-hook.sh "$@"
