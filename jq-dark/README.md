# jq-dark: a port of gojq to Darklang

An experiment: port [gojq](https://github.com/itchyny/gojq) (itchyny/gojq @ 9520d92, MIT; its
license is `src/LICENSE-gojq`) to Dark, then compare fixing the same jq issues in Go and in Dark.
Not part of the Dark product. It lives on the `jq-port` branch, which merges the three Dark fixes
it needs: `math-fns`, `interpreter-perf` and `datetime-parse-with`.

`AGENTS.md` is how to work on it: the edit-reload-test loop, where things are, and Dark's traps.

## Setup

    ./rebuild-store.sh          # this checkout's store, ~1 min; again after any rebuild of dark
    ./make-release-cli.sh       # a Release CLI, about twice as fast; again after any rebuild
    jq-dark/new-agent.sh alice  # an agent's own worktree (branch agent/alice) and store

`./dark` picks the fastest current CLI: the Release copy, then a ReadyToRun copy of the Debug
CLI, then the Debug CLI. It runs with tracing off: the dev container turns it on, and every
run then wrote to the store.

Each checkout has its own store, named in `.store` (default `/home/dark/.jq-dark-home`), on the
container's own disk: `/home/dark/app` is shared from the host, and parallel runs corrupted a
store there twice.

## Status, 2026-11-24

879/884 run tests pass (99.4%); 24 YAML tests are skipped. The quick suite takes about 30 s
and leaves out 13 slow tests; `--all` runs them too, in about 80 s on the Release CLI. Left:
- a timeout on 100,000-deep recursion through a pipe (`def f: ., (. + 1 | f)`): every pipe level
  wraps the stream, so a value produced n levels deep passes n wrappers, and the time is
  quadratic in the depth
- `path($x.[0])` on a slice: gojq keeps a slice on the path while it shares the input's memory,
  and Dark values have no identity
- `strptime`'s `%c`: `DateTime.parseWith` reads numeric directives only
- a JSON error message shaped by gojq's 512-byte read buffer
- `ltrimstr` on text holding U+2000: Dark strings are always NFC, which turns it into U+2002
- not ported: YAML input and output, `--seq`, `--stream-errors`

gojq's YAML fixtures (`testdata/[1-4].yaml`) are left out: they are malformed on purpose and fail
the repo's yamllint step.

## Dark problems found along the way

- Fixed on `interpreter-perf`: deep recursion through callbacks slowed down with depth (a stack
  walk per callback check, and permission restrictions copied at every level).
- A `val` that fails to evaluate during `dark module` is reported as not saved, but its row stays
  with no value, and every later start waits on the store's upgrade lock. `./reload` deletes
  such rows.
- A line starting with `-` parses as a new statement, with errors that never mention the minus.
- Package reload accepts duplicate declarations that `dark module` rejects.
- Strings are NFC-normalized when joined, yet `String.fromChar` of one codepoint is not.
- Output to a pipe loses its escape sequences unless `CLICOLOR_FORCE` is set; `./dark` sets it.
- The SQLite store corrupted twice under parallel runs on the host-shared folder.
- `eval` in the dev store is denied stdin, though `docs for-ai` says stdin needs no permission.
- `dark format` writes floats with negative exponents in full: `5e-324` becomes 324 digits.
