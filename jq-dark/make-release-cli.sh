#!/usr/bin/env bash
# Builds a Release copy of the Dark CLI for the port, in backend/Build/out/Cli/jq-release: it runs
# jq about twice as fast as the Debug build. `./dark` uses it while it is at least as new as the
# Debug build, so after any rebuild of dark, run this again (about a minute) or `./dark` falls
# back to the Debug build. It leaves the Debug build alone, unlike `scripts/dev/build --optimize`.
set -euo pipefail
cd /home/dark/app
# A Release CLI embeds the package store it was built from; it must match the packages
scripts/run-local-exec export-seed rundir/seed.db > /dev/null
# Publishing for a runtime adds that runtime's entries to every packages.lock.json; put back the
# ones that were unchanged before, so the publish leaves the tree as it found it
dirty_locks=$(git diff --name-only -- 'backend/src/*packages.lock.json')
rid=linux-arm64
if [ "$(uname -m)" = x86_64 ]; then rid=linux-x64; fi
(cd backend && HOME="$(getent passwd "$(id -un)" | cut -d: -f6)" dotnet publish src/Cli/Cli.fsproj \
  --configuration Release --runtime "$rid" --self-contained false -p:PublishReadyToRun=true \
  --output Build/out/Cli/jq-release --verbosity quiet) < /dev/null
for f in $(git diff --name-only -- 'backend/src/*packages.lock.json'); do
  if ! grep -qxF "$f" <<< "$dirty_locks"; then git checkout -- "$f"; fi
done
echo "release CLI ready: backend/Build/out/Cli/jq-release/Cli"
