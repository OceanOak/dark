"""Runs gojq's CLI tests (cli/test.yaml) against the Dark port, judged as gojq's
cli_test.go judges them: stdout exactly; for an error case, stderr starting or ending
with the expected message, and the exit code.

    python3 -I run-tests.py [--filter TEXT] [--jobs N] [--show N] [--timeout S]
                            [--tests FILE] [--jq COMMAND]

--tests runs another file of cases in the same format; --jq runs another jq, such as a gojq
binary, so both can be judged the same way. The SLOW tests below are left out unless --all is
given: together they take more than half the suite's time.

Writes results.json beside this script and prints a summary by outcome.
"""
import argparse
import concurrent.futures
import json
import os
import pathlib
import shlex
import subprocess
import sys
import time

import yaml

HERE = pathlib.Path(__file__).resolve().parent
TESTS = HERE / "testdata" / "test.yaml"
DARK = HERE / "dark"
DEFAULT_JQ = f"{DARK} run Jq.Cli.main"
# How many Dark processes share the cases that can run in a batch
BATCHES = 8

# Exit codes as gojq numbers them
EXIT_DEFAULT_ERR = 5

# What we do not attempt yet; these are counted as skipped, not failed
SKIP_FLAGS = ("--yaml-input", "--yaml-output")


# Tests that take 15 s or more on the Debug build (big arrays and objects updated in place);
# `--all` runs them too. Known by name, since adding a test renumbers the rest
SLOW = {
    "del function against large array with slicing",
    "del function against large array with select",
    "assignment operator against large array",
    "assignment operator against large array with slicing",
    "assignment operator against large array with select",
    "assignment operator against large array with range",
    "assignment operator against large object",
    "assignment operator constructing large array",
    "update-assignment operator against large array",
    "update-assignment operator against large array with select",
    "update-assignment operator against large object",
}

# Slow cases whose name other, quick cases share: known by their query. 100,000 levels of
# recursion, 7 to 10 s each
SLOW_QUERIES = {
    "def f: . as $x | $x, ($x + 1 | f); last(limit(100000; f))",
    "100000 as $x | def f: if . == $x then . else . + 1 | f end; f",
}


def is_slow(tc):
    return (tc["name"].rsplit(" #", 1)[0] in SLOW
            or any(a in SLOW_QUERIES for a in tc.get("args") or []))


def skip_reason(tc, run_all=False):
    if not run_all and is_slow(tc):
        return "slow (--all runs it)"
    for a in tc.get("args") or []:
        if a in SKIP_FLAGS or any(a.startswith(f + "=") for f in SKIP_FLAGS if f.startswith("--")):
            return f"flag {a}"
    return None


def run_one(tc, timeout, jq):
    """One case in a process of its own."""
    args = [*jq, *(tc.get("args") or [])]
    # gojq's own test run fixes the local zone at UTC-7 (cli_test.go); the port reads TZ
    # JQ_DARK_TIMEOUT=0: ./dark's own limit is for runs by hand; each test has the limit below
    env = dict(os.environ, TZ="UTC+7", JQ_DARK_TIMEOUT="0")
    for e in tc.get("env") or []:
        k, v = e.split("=", 1)
        env[k] = v
    start = time.time()
    try:
        p = subprocess.run(args, input=(tc.get("input") or "").encode(), capture_output=True,
                           timeout=timeout, env=env, cwd=HERE)
    except subprocess.TimeoutExpired:
        return {"outcome": "timeout", "seconds": timeout}
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    return judge(tc, out, err, p.returncode, round(time.time() - start, 2))


def judge(tc, out, err, code, secs):
    err = err.replace("jq-dark: ", "").replace("gojq: ", "")
    expected = tc.get("expected") or ""
    want_err = tc.get("error") or ""
    problems = []
    if not want_err:
        if code != (tc.get("exit_code") or 0):
            problems.append(f"exit {code}, want {tc.get('exit_code') or 0}")
        if out != expected:
            problems.append("stdout differs")
        if err:
            problems.append("unexpected stderr")
    else:
        want_code = tc.get("exit_code") or EXIT_DEFAULT_ERR
        if "DEBUG:" not in err and code != want_code:
            problems.append(f"exit {code}, want {want_code}")
        if out != expected:
            problems.append("stdout differs")
        if not (err.startswith(want_err) or err.endswith(want_err)):
            problems.append("stderr differs")
    return {"outcome": "pass" if not problems else "fail", "problems": problems,
            "stdout": out, "stderr": err, "exit": code, "seconds": secs}


def run_batch(cases, number, timeout):
    """Many cases in one Dark process (Jq.Cli.batch): a few milliseconds each, against about
    40 ms for a process each. Returns the results of the cases that passed; the caller runs the
    rest on their own, so a batch can only make a run quicker, never change what it finds.

    A case that stops the Dark process (a runtime error the port does not catch) ends its
    batch early. It is left for the caller, and a new batch takes the cases after it."""
    results = {}
    left = cases
    while left:
        lines, secs = batch_lines(left, number, timeout)
        for tc, line in zip(left, lines):
            try:
                got = json.loads(line)
                r = judge(tc, got["out"], got["err"], got["code"], secs)
            except (ValueError, KeyError, TypeError):
                lines = lines[:left.index(tc)]
                break
            if r["outcome"] == "pass":
                results[tc["name"]] = r
        # the case after the last line is the one that stopped the batch: skip it
        left = left[len(lines) + 1:]
    return results


def batch_lines(cases, number, timeout):
    """The JSON lines one Jq.Cli.batch process printed, one for each case it finished, and
    the seconds a case took on average."""
    path = HERE / f".batch-{os.getpid()}-{number}.json"
    path.write_text(json.dumps([{"args": tc["args"], "input": tc.get("input") or ""}
                                for tc in cases]))
    env = dict(os.environ, TZ="UTC+7", JQ_DARK_TIMEOUT="0")
    start = time.time()
    try:
        p = subprocess.run([str(DARK), "run", "Jq.Cli.batch", path.name], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=timeout, env=env, cwd=HERE)
        text = p.stdout
    except subprocess.TimeoutExpired as e:
        text = e.stdout or b""
    finally:
        path.unlink(missing_ok=True)
    # not splitlines(): that also breaks at characters a case may print, such as U+0085
    lines = text.decode("utf-8", "replace").split("\n")[:-1]
    return lines, round((time.time() - start) / max(len(lines), 1), 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--filter", default="")
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--show", type=int, default=0, help="print this many failures in full")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--tests", default=str(TESTS), help="the file of cases to run")
    ap.add_argument("--jq", default=DEFAULT_JQ, help="the jq command to test")
    ap.add_argument("--no-batch", action="store_true",
                    help="a process for every case, as gojq's tests are judged")
    ap.add_argument("--all", action="store_true", help="also run the SLOW tests")
    opts = ap.parse_args()
    jq = shlex.split(opts.jq)

    # the C loader, where PyYAML has it: 0.02 s against 0.2 s
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    cases = yaml.load(pathlib.Path(opts.tests).read_text(), Loader=loader)
    # jq-dark's own small versions of the slow tests, so the quick suite covers their code
    small = HERE / "testdata" / "slow-small.yaml"
    if pathlib.Path(opts.tests).resolve() == (HERE / "testdata" / "test.yaml").resolve() and small.exists():
        cases += yaml.load(small.read_text(), Loader=loader)
    # Names repeat in test.yaml, so a case is known by its name and position
    for i, c in enumerate(cases):
        c["name"] = f"{c['name']} #{i}"
    cases = [c for c in cases if opts.filter in c["name"]]
    for c in cases:
        # YAML reads a bare 1 or true as a number or bool; the CLI sees words
        c["args"] = [a if isinstance(a, str) else json.dumps(a) for a in c.get("args") or []]
    results = {}
    todo = []
    for tc in cases:
        reason = skip_reason(tc, opts.all)
        if reason:
            results[tc["name"]] = {"outcome": "skip", "reason": reason}
        else:
            todo.append(tc)

    started = time.time()
    ran = len(todo)
    with concurrent.futures.ThreadPoolExecutor(opts.jobs) as pool:
        # jq-dark's own cases go through Jq.Cli.batch first, a few processes for all of them.
        # Not the slow ones, nor one that sets the environment, which a batch shares
        if opts.jq == DEFAULT_JQ and not opts.no_batch:
            quick = [tc for tc in todo if not tc.get("env") and not is_slow(tc)]
            # dealt out in turn, so that the slower cases, which sit together, are spread
            chunks = [quick[i::BATCHES] for i in range(BATCHES) if quick[i::BATCHES]]
            for done in pool.map(lambda c: run_batch(c[1], c[0], 120), enumerate(chunks)):
                results.update(done)
            todo = [tc for tc in todo if tc["name"] not in results]
        futures = {pool.submit(run_one, tc, opts.timeout, jq): tc for tc in todo}
        for f in concurrent.futures.as_completed(futures):
            results[futures[f]["name"]] = f.result()

    by = {}
    for r in results.values():
        by[r["outcome"]] = by.get(r["outcome"], 0) + 1
    passed = by.get("pass", 0)
    (HERE / "results.json").write_text(json.dumps(results, indent=1, sort_keys=True))

    shown = 0
    for tc in cases:
        r = results[tc["name"]]
        if r["outcome"] in ("fail", "timeout") and shown < opts.show:
            shown += 1
            print(f"--- {tc['name']}: {r.get('problems', r['outcome'])}")
            print(f"    args: {tc.get('args')}\n    input: {tc.get('input')!r}")
            print(f"    want: {(tc.get('expected') or tc.get('error') or '')!r}")
            print(f"    got:  {r.get('stdout', '')!r} / err {r.get('stderr', '')[:300]!r}")
    failing = [n for n, r in results.items() if r["outcome"] in ("fail", "timeout")]
    for name in failing:
        print(f"{results[name]['outcome']:8} {name}")
    print(f"{len(cases)} cases: {passed}/{ran} run passed ({100 * passed / max(ran, 1):.1f}%), "
          f"{by.get('fail', 0)} failed, {by.get('timeout', 0)} timed out, {by.get('skip', 0)} skipped; "
          f"{time.time() - started:.0f}s")


if __name__ == "__main__":
    sys.exit(main())
