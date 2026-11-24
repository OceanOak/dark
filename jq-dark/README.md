# jq-dark: a port of gojq to Darklang

An experiment: port [gojq](https://github.com/itchyny/gojq) (itchyny/gojq @ 9520d92, MIT) to
Dark, then compare fixing the same jq issues in Go and in Dark. Not part of the Dark product;
this directory is untracked in the clone.

## Layout

    src/value.dark     Jq.Value    JSON values, jq ordering, gojq's encoder, a JSON stream parser
    src/lexer.dark     Jq.Lexer    tokens; string interpolation lexed recursively
    src/parser.dark    Jq.Parser   AST and recursive-descent parser (gojq's precedence)
    src/eval.dark      Jq.Eval     evaluator: lazy streams, paths, closures, label/break, try
    src/natives.dark   Jq.Natives  value functions: arithmetic, strings, paths, sort, math, formats
    src/extra.dark     Jq.Extra    regex (_match, _captures), dates (gmtime, mktime, strftime, strptime)
    src/specialmath.dark Jq.SpecialMath gamma, lgamma, erf, erfc, Bessel functions (Go's math, ported)
    src/check.dark     Jq.Check    compile-time checks: undefined functions, variables, labels
    src/modules.dark   Jq.Modules  import/include: finding and reading modules
    src/cli.dark       Jq.Cli      flags, inputs, output, exit codes
    src/builtin.jq     gojq's builtin.jq, unchanged; rebuild-store.sh embeds it as src/prelude.dark
    run-tests.py       runs gojq's cli/test.yaml (testdata/) and judges as gojq's cli_test.go does

## Running

The port has its own store (a copy of the dev store's `rundir/data.db`, made after the
Float64 math and DateTime.parseWith work on branch float-math-and-strptime), so
`scripts/dev/build` never wipes it. `./dark` is the Debug CLI pointed at that store.

    ./dark module /Jq.Eval - < src/eval.dark       # reload one module after editing
    echo '{"a":1}' | ./dark run Jq.Cli.main -c .a  # run jq
    python3 -I run-tests.py --jobs 12              # the suite, ~2.5 min; --filter, --show N

Pass `</dev/null` when running by hand: the CLI reads all of stdin, even with -n.

## Design notes

- A filter returns a lazy stream (`Yield(out, Unit -> Stream)`), since Dark has no mutation:
  infinite generators, `limit`, `first`, `label`/`break` all work; `try` sees only its body.
- Outputs carry their path (reversed) when path() or an update asks for it.
- builtin.jq's definitions live in `Env.library`; any call falls back to it, so they see each other.
- Argument combinations follow gojq: the first argument varies fastest.
- Numbers follow gojq (`Jq.Value.Num`): Int (Int64), Big (BigInt past Int64), Float, and Raw
  (an input number kept as written until something computes with it). Whole-number arithmetic
  is done in BigInt and narrowed back.

## Status, 2026-11-23 (end of day)

876/884 run tests pass (99.1%); 24 skipped (YAML only). run-tests.py lists the failures.
Left: 9 timeouts on 50k-element inputs or 100k-deep recursion (the Debug build's speed under
machine load; each passes alone in 10-30s), and 4 failures:
- `path($x.[0])` on a slice: gojq keeps a slice on the path while it shares the input's
  memory, and Dark values have no identity
- strptime's `%c` (DateTime.parseWith reads numeric directives only)
- a JSON error message shaped by gojq's 512-byte read buffer
- `ltrim` on text holding U+2000: Dark strings are always NFC, which turns it into U+2002

Special functions (gamma, lgamma, erf, Bessel j/y) are Go's math package ported line for line
in `src/specialmath.dark`, checked against Go's own test tables.
The gojq YAML fixtures (testdata/[1-4].yaml) are left out: they are malformed on purpose and
fail the repo's yamllint step in `scripts/dev/build`.

How some jq features map onto Dark:
- `input`/`inputs`/`input_filename`: a stream can `Ask` its reader (Jq.Cli) for the next
  input or the current file; the reader keeps what is left, since Dark has no mutable state
- modules: Jq.Modules finds and parses them; Jq.Cli turns them into closures
- the local zone comes from a POSIX `TZ` such as `UTC+7` (no time zone database in Dark);
  run-tests.py sets it, as gojq's own test run fixes UTC-7

The store lives in /home/dark/.jq-dark-home (see `./dark`). It needs `file read <this
directory>`, `file read /home/dark/.jq-dark-home/.jq` and `env read *` allowed; to rebuild it,
copy rundir/data.db there and load every module in `src/` twice.

## Dark problems found along the way

- Fixed (uncommitted): lambda calls copied the closure's permission list per stack level, and the
  lambda return-type check walked the whole stack per callback (both quadratic for deep lazy streams).
- A `val` that fails to evaluate during `dark module` is reported as "Nothing was saved", but its
  `package_values` row is kept with `rt_dval` NULL. Every later start then sees an unevaluated value,
  takes the store's upgrade lock, fails to evaluate it again, and parallel runs queue behind each
  other ("Waiting for another dark to finish upgrading the store"). Fixed here by deleting the row.
- A line starting with `-` parses as a new statement (negation), with an unhelpful runtime error.
- Package reload accepts duplicate declarations, which `module` rejects.
- Strings are NFC-normalized by design (`stdlib/string.dark`), so jq can't pass through text
  such as U+2000, which becomes U+2002 once concatenated. Yet `String.fromChar` of a single
  codepoint is not normalized, so the documented "always" does not quite hold.
- Output to a pipe has every SGR escape sequence stripped, unless `CLICOLOR_FORCE` is set
  (Prelude's NonBlockingConsole). So a Dark program cannot write arbitrary text to a pipe: jq's
  `-C` colours vanish, and so would escape sequences in `-r` output. `./dark` sets
  CLICOLOR_FORCE for `run`.
- On 2026-11-23 this port's store became corrupt ("database disk image is malformed": a
  trace_blobs index and the freelist) after many parallel runs and two direct deletes of
  unevaluated rows (now done by rebuild-store.sh). Cause not established. Rebuilt from a copy of
  rundir/data.db by reloading `src/` (every module twice, for the cross-references).
- `eval` in the dev store is denied stdin, though `docs for-ai` says stdin needs no permission.
