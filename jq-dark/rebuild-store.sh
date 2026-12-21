#!/usr/bin/env bash
# (Re)creates this checkout's store from nothing: the exe makes its own on first run, then the
# port's modules are loaded into it and it is given the permissions jq needs. Needed once per
# checkout, and again whenever the exe changes: the store must hold the stdlib the exe was built
# with, or every call fails with FnNotFound. About 20 s.
#
# The store lives on the container's own disk, not in /home/dark/app (see _store-home.sh).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=SCRIPTDIR/_store-home.sh
source "$here/_store-home.sh"

if [ -e "$STORE_HOME" ]; then
  rm -rf "$STORE_HOME.old"
  mv "$STORE_HOME" "$STORE_HOME.old"
fi
mkdir -p "$STORE_HOME/.jq"

cd "$here"
./dark version --local < /dev/null > /dev/null
./reload --all

# What jq may touch: files under this checkout, ~/.jq, and the environment
for p in "file read $here" "file read $STORE_HOME/.jq" "env read *"; do
  ./dark permissions allow "$p" < /dev/null > /dev/null
done

if echo '{"a":[1,2]}' | ./dark run Jq.Cli.main -c '[paths]' | grep -q '\[\["a"\],\["a",0\],\["a",1\]\]'; then
  echo "store ready: $STORE_HOME"
else
  echo "smoke test failed"
  exit 1
fi
