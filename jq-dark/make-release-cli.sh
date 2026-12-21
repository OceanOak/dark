#!/usr/bin/env bash
# Builds the Dark exe the port runs on: the released kind, compiled ahead of time, which is what
# a user has. It is built from this branch because the port uses two Dark additions that are
# not in a release yet (`Stdlib.printAsWritten` and a regex match's `codepointRange`). `./dark`
# uses the copy this leaves in backend/Build/out/Cli/jq-aot. Run it again after any change to
# Dark itself (about two minutes), then ./rebuild-store.sh.
set -euo pipefail
cd /home/dark/app
rid=linux-arm64
if [ "$(uname -m)" = x86_64 ]; then rid=linux-x64; fi
scripts/build/build-release-cli-exes.sh --mode=aot --runtimes="$rid" > /dev/null
built="clis/darklang-alpha-$(git rev-parse --short=10 HEAD)-$rid"
mkdir -p backend/Build/out/Cli/jq-aot
cp "$built" backend/Build/out/Cli/jq-aot/Cli
echo "release CLI ready: backend/Build/out/Cli/jq-aot/Cli"
