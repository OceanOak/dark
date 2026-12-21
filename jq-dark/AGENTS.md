# Working on jq-dark

jq-dark is gojq (Go's jq) ported to Darklang. Fix the jq issue you were given, changing only
`src/` and `testdata/`. For Dark's syntax, read `./dark docs for-ai </dev/null` once.

## The loop

    ./reload                                         # load what you changed in src/, 1 to 2 s
    echo '{"a":[1,2]}' | ./dark run Jq.Cli.main -c '.a | add'   # run jq
    ./dark run Jq.Cli.main -n '1 + 1'                # no input
    python3 -I run-tests.py                          # the suite, 2 s
    python3 -I run-tests.py --filter 'strptime'      # tests whose name contains the text
    python3 -I run-tests.py --show 5                 # print the first 5 failures in full

You are done when your own test passes and the suite fails only these four, which fail before
any change:

    ltrim function
    path function with binding array slicing
    strftime, strptime functions
    json input error json with multibyte character in the error line

The suite runs 13 slow tests at a small size. At full size (`--all`, 15 s) they check that large
inputs stay fast: run that once at the end, and only if you changed `del`, `delpaths`, assignment,
paths or recursion.

A jq run by hand stops after 10 seconds. jq-dark is much slower than gojq, so to see how time
grows, time small inputs with the shell's `time`: n=200, 400 and 800 where an issue uses
n=1000 to 8000. `JQ_DARK_TIMEOUT=60 ./dark run ...` allows longer.

## Where things are

Most builtins are jq code in `src/builtin.jq` or a Dark function in `src/natives.dark`; look in
both.

| File | What it holds |
| --- | --- |
| `src/cli.dark` | flags, inputs, output, exit codes |
| `src/lexer.dark`, `src/parser.dark` | tokens, syntax tree, parser |
| `src/check.dark` | compile errors: undefined functions, variables, labels. A new native is registered here |
| `src/eval.dark` | the evaluator: lazy streams, paths, closures, `try`, `label` |
| `src/natives.dark` | builtins in Dark: arithmetic, strings, paths, math, formats |
| `src/extra.dark` | regex, dates |
| `src/value.dark` | values, numbers, comparing, JSON reading and printing |
| `src/modules.dark`, `src/specialmath.dark` | `import` and `include`; gamma, erf, Bessel |

A file `src/name.dark` is the module `Jq.Name`.

## Tests

`testdata/test.yaml` is gojq's CLI test file. Add your test next to related ones:

    - name: what it checks
      args:
        - '-c'
        - '.a | add'
      input: '{"a":[1,2]}'
      expected: |
        3

A case that should fail has `error:` and `exit_code:` in place of `expected:`.

## How the port works

- A filter returns a lazy stream: `Done`, `Failed(error)`, `Yield(value, next)`, `Last(value)`
  or `Ask(question, answer)`. Dark has no mutable state, so `input` asks the CLI for the next
  value through `Ask`.
- Numbers are `Int` (Int64), `Big` (BigInt), `Float`, or `Raw`: an input number kept as written
  until something computes with it.
- Where a builtin takes several streams, the first argument varies fastest, as in gojq.

## Dark traps

- A lambda with several parameters is `fun (a, b) -> ...`.
- A line that starts with `-` begins a new statement. End the line above with the operator.
- A top-level constant is `val name: Type = ...`, not `let`.
- A function of no arguments is called `f(())`.
- A float literal must be exactly representable: `9223372036854775808.0`.
- `null`, `true` and `false` can't be record field names.
- Use `match`, not `?`, inside a tuple `let`.
- A String is counted in characters, so `"\r\n"` is one `Char`, and slicing a string walks it
  from the start every time: don't slice inside a loop over a long string.
- Don't use `git stash`: checkouts can share one stash list. Copy files aside instead.
