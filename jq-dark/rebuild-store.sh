#!/usr/bin/env bash
# Builds a fresh store for this checkout (see _store-home.sh): a copy of the dev store
# (rundir/data.db, which the last `scripts/dev/build` wrote), the port's modules loaded into it,
# and the permissions it runs with. Needed once per checkout, and again after any rebuild of the
# dark binary: the store must hold the stdlib the binary was built against, or every call fails
# with FnNotFound. About a minute.
#
# The old store is moved aside to <store>.old, not deleted.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=SCRIPTDIR/_store-home.sh
source "$here/_store-home.sh"
source_db=/home/dark/app/rundir/data.db

if [ -e "$STORE_HOME" ]; then
  rm -rf "$STORE_HOME.old"
  mv "$STORE_HOME" "$STORE_HOME.old"
fi
mkdir -p "$STORE_HOME/.darklang" "$STORE_HOME/.jq"
sqlite3 "$source_db" ".backup '$STORE_HOME/.darklang/data.db'"

# The ReadyToRun copy of the Debug CLI that ./dark prefers; a rebuild of dark makes it stale
(cd /home/dark/app && scripts/testing/_fast-cli --make > /dev/null)

cd "$here"
./reload

for p in "file read $here" "file read $STORE_HOME/.jq" "env read *"; do
  ./dark permissions allow "$p" < /dev/null > /dev/null
done

if echo '{"a":[1,2]}' | ./dark run Jq.Cli.main -c '[paths]' | grep -q '\[\["a"\],\["a",0\],\["a",1\]\]'; then
  echo "store ready: $STORE_HOME"
else
  echo "smoke test failed"
  exit 1
fi
