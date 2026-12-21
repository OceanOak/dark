# jq-dark: a port of gojq to Darklang

An experiment: port [gojq](https://github.com/itchyny/gojq) (itchyny/gojq @ 9520d92, MIT; its
license is `src/LICENSE-gojq`) to Dark, then compare fixing the same jq issues in Go and in Dark.
Not part of the Dark product. It lives on the `jq-port` branch, which merges the three Dark fixes
it needs: `math-fns`, `interpreter-perf` and `datetime-parse-with`.

`AGENTS.md` is how to work on it: the edit-reload-test loop, where things are, and Dark's traps.

## Setup

    ./make-release-cli.sh       # the fast CLI, ~2 min; again after any rebuild of dark
    ./rebuild-store.sh          # this checkout's store, ~20 s; again after any rebuild of dark
    jq-dark/new-agent.sh alice  # an agent's own worktree (branch agent/alice) and store

`./dark` is the Dark exe a user would run (compiled ahead of time; a jq run takes about 25 ms),
never a dev-container build, and the store is the one that exe makes for itself. Until the three
fixes are released, the exe is built from this branch by `make-release-cli.sh`. It runs with
`--no-trace`: this container's environment turns tracing on, and every run then wrote to the
store.

Each checkout has its own store, named in `.store` (default `/home/dark/.jq-dark-home`), on the
container's own disk: `/home/dark/app` is shared from the host, and parallel runs corrupted a
store there twice.

## Status, 2026-12-07

893/897 run tests pass (99.6%); 24 YAML tests are skipped. The quick suite takes about 1 s
and runs 13 slow tests at a small size; `--all` runs them at full size, in about 12 s. Left:
- `path($x.[0])` on a slice: gojq keeps a slice on the path while it shares the input's memory,
  and Dark values have no identity
- `strptime`'s `%c`: `DateTime.parseWith` reads numeric directives only
- a JSON error message shaped by gojq's 512-byte read buffer
- `ltrimstr` on text holding U+2000: Dark strings are always NFC, which turns it into U+2002
- not ported: YAML input and output. gojq uses a Go library for YAML and Dark has none

gojq's YAML fixtures (`testdata/[1-4].yaml`) are left out: they are malformed on purpose and fail
the repo's yamllint step.

## Dark problems found along the way

Fixed in Dark since:

- Deep recursion through callbacks slowed down with depth (#7002).
- A `val` that failed to evaluate left a row with no value behind, and every later start tried
  it again (#7035).
- A package reload accepted a name declared twice (#7037).
- `Char.fromCodepoint` returned a Char that was not NFC, unlike every String (#7040).
- `dark format` wrote small floats out in full: `5e-324` became 324 digits (#7036).
- An empty regex pattern failed on text with an emoji (#7041).

Open:

- Output to a pipe loses its colour codes. The port prints with `Stdlib.printAsWritten` (#7044).
- A regex match's `range` counts characters, so it can be wider than the match. The port reads
  `codepointRange` (#7045).
- Every String is NFC, so text cannot pass through unchanged: `ltrim` fails its test on U+2000.

Not Dark's: the SQLite store corrupted twice under parallel runs on the host-shared folder, so
each checkout keeps its store on the container's own disk.
