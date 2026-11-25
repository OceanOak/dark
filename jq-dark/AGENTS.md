# Working on jq-dark

jq-dark is gojq (Go's jq) ported to Darklang. You are here to fix a jq issue in it. Work only in
`src/` and `testdata/`: the Dark runtime and stdlib in the rest of this repo are not yours to
change, so if Dark lacks something, write it in the port.

Read `./dark docs for-ai </dev/null` once for Dark's syntax. This file covers the port.

## The loop

    ./reload Eval                                    # after editing src/eval.dark (seconds)
    echo '{"a":[1,2]}' | ./dark run Jq.Cli.main -c '.a | add'   # run jq
    ./dark run Jq.Cli.main -n '1 + 1'                # no input
    python3 -I run-tests.py --filter 'strptime'      # tests whose name contains the text
    python3 -I run-tests.py --jobs 12                # the suite, about 30 s
    python3 -I run-tests.py --all --jobs 12          # with the 11 slow tests too, about a minute

The quick suite leaves out 11 slow tests (big arrays and objects updated in place: the `SLOW`
list in `run-tests.py`); run `--all` before you finish if your change could affect
them. `./reload` with no names reloads every module. A module that fails to load prints why, and
nothing else changes. `run-tests.py --show 5` prints the first 5 failures in full.

Four tests fail before any change, and nothing else does; there is no need to run the suite
first to find out. A fix is done when nothing else fails and your issue's test passes.

    ltrim function
    path function with binding array slicing
    strftime, strptime functions
    json input error json with multibyte character in the error line

The slow tests can time out when the machine is busy; one that passes when rerun on its own
(`--filter`) is fine, and needs no checking against the unchanged code.

Don't use `git stash`: every agent's checkout is a worktree of one repository, and they all
share its stash list. To compare with the unchanged code, copy files aside instead.

## Where things are

| File | Module | What it holds |
| --- | --- | --- |
| `src/cli.dark` | `Jq.Cli` | flags, inputs, output, exit codes |
| `src/lexer.dark` | `Jq.Lexer` | tokens, with offsets for error carets |
| `src/parser.dark` | `Jq.Parser` | syntax tree and parser, in gojq's precedence |
| `src/check.dark` | `Jq.Check` | compile errors: undefined functions, variables, labels |
| `src/eval.dark` | `Jq.Eval` | the evaluator: lazy streams, paths, closures, `try`, `label` |
| `src/natives.dark` | `Jq.Natives` | builtins written in Dark: arithmetic, strings, paths, math, formats |
| `src/extra.dark` | `Jq.Extra` | regex, dates (`strftime`, `strptime`, `mktime`) |
| `src/specialmath.dark` | `Jq.SpecialMath` | gamma, erf, Bessel functions, from Go's math package |
| `src/modules.dark` | `Jq.Modules` | `import` and `include` |
| `src/value.dark` | `Jq.Value` | values, numbers, JSON reading and printing, colors |
| `src/builtin.jq` | `Jq.Prelude` | gojq's `builtin.jq`: builtins written in jq. `./reload Prelude` after editing |

Most builtins are either jq code in `builtin.jq` or a Dark function in `natives.dark`; look in
both. gojq's Go source is the reference: the port follows its structure and error messages.

## Tests

`testdata/test.yaml` is gojq's CLI test file, and `run-tests.py` judges it as gojq does. Add a
test for your fix there, next to related ones:

    - name: what it checks
      args:
        - '-c'
        - '.a | add'
      input: '{"a":[1,2]}'
      expected: |
        3

A failing case uses `error:` and `exit_code:` instead of `expected:`.

## How the port works

- **Streams.** A filter returns a lazy stream: `Done`, `Failed(error)`, `Yield(value, next)`,
  `Last(value)` (a final value, which a pipe passes on without wrapping), or
  `Ask(question, answer)`. Dark has no mutable state, so `input` and `input_filename` ask the
  CLI for the next value through `Ask`.
- **Numbers.** As in gojq: `Int` (Int64), `Big` (BigInt), `Float`, and `Raw` (an input number
  kept as written until something computes with it).
- **Paths.** Outputs carry their path when `path()` or an update needs it.
- **Argument order.** Where a builtin takes several streams, the first argument varies fastest,
  as in gojq.

## Dark traps that cost time

- A line that starts with `-` begins a new statement. Put the operator at the end of the line
  above, or wrap the expression in parentheses.
- A top-level constant is `val name: Type = ...`, not `let`.
- Float literals must be exactly representable: `9223372036854775808.0`, not
  `9223372036854775807.0`.
- `null`, `true` and `false` can't be record field names.
- `?` (early return) is unreliable inside tuple `let`s; use `match`.
- Strings are NFC-normalized when joined, and `String.toList` returns grapheme clusters, so
  `"\r\n"` is one `Char`.
- A function of no arguments is called `f(())`.
- Generic `Stdlib.abs` is slow (it goes through a trait); write `if x < 0.0 then -x else x` in
  hot code.
- If `./dark` says `FnNotFound` on everything, the Dark binary was rebuilt: run
  `./rebuild-store.sh` (about a minute).
- Never touch `/home/dark/app/rundir` or another agent's store. Yours is named in `.store`.

## Setup (done for you)

`new-agent.sh <name>` made this checkout: a git worktree on branch `agent/<name>` and a store of
its own, named in `.store`. `./dark`, `./reload`, `run-tests.py` and `./rebuild-store.sh` all use
that store.
