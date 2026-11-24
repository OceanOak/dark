# shellcheck shell=bash disable=SC2034  # STORE_HOME is read by the scripts that source this
# Sourced by the other scripts: sets STORE_HOME, the directory this checkout's store lives in.
# $JQ_DARK_HOME wins; else the path in .store, which new-agent.sh writes; else the shared default.
# Stores live on the container's own disk, never in /home/dark/app: that folder is shared from the
# host, where SQLite's locking does not hold, and parallel runs corrupted a store there twice.
_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -n "${JQ_DARK_HOME:-}" ]; then
  STORE_HOME="$JQ_DARK_HOME"
elif [ -f "$_here/.store" ]; then
  STORE_HOME="$(cat "$_here/.store")"
else
  STORE_HOME=/home/dark/.jq-dark-home
fi
