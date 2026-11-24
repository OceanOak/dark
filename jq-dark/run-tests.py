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

# Exit codes as gojq numbers them
EXIT_DEFAULT_ERR = 5

# What we do not attempt yet; these are counted as skipped, not failed
SKIP_FLAGS = ("--yaml-input", "--yaml-output", "--seq", "--stream-errors")


# Tests that take 15 s or more on the Debug build (big arrays and objects updated in place, deep
# recursion); `--all` runs them too. Known by name, since adding a test renumbers the rest, and
# where several tests share a name, by a piece of their arguments as well
SLOW = {
    "function declaration and recursive call": "100000",
    "del function against large array with slicing": None,
    "del function against large array with select": None,
    "assignment operator against large array": None,
    "assignment operator against large array with slicing": None,
    "assignment operator against large array with select": None,
    "assignment operator against large array with range": None,
    "assignment operator against large object": None,
    "assignment operator constructing large array": None,
    "update-assignment operator against large array": None,
    "update-assignment operator against large array with select": None,
    "update-assignment operator against large object": None,
}


def is_slow(tc):
    name = tc["name"].rsplit(" #", 1)[0]
    if name not in SLOW:
        return False
    marker = SLOW[name]
    return marker is None or marker in json.dumps(tc.get("args"))


def skip_reason(tc, run_all=False):
    if not run_all and is_slow(tc):
        return "slow (--all runs it)"
    for a in tc.get("args") or []:
        if a in SKIP_FLAGS or any(a.startswith(f + "=") for f in SKIP_FLAGS if f.startswith("--")):
            return f"flag {a}"
    return None


def run_one(tc, timeout, jq):
    args = [*jq, *(tc.get("args") or [])]
    # gojq's own test run fixes the local zone at UTC-7 (cli_test.go); the port reads TZ
    env = dict(os.environ, TZ="UTC+7")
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
    err = p.stderr.decode("utf-8", "replace").replace("jq-dark: ", "").replace("gojq: ", "")
    code = p.returncode
    secs = round(time.time() - start, 2)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--filter", default="")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--show", type=int, default=0, help="print this many failures in full")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--tests", default=str(TESTS), help="the file of cases to run")
    ap.add_argument("--jq", default=f"{DARK} run Jq.Cli.main", help="the jq command to test")
    ap.add_argument("--all", action="store_true", help="also run the SLOW tests")
    opts = ap.parse_args()
    jq = shlex.split(opts.jq)

    cases = yaml.safe_load(pathlib.Path(opts.tests).read_text())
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
    with concurrent.futures.ThreadPoolExecutor(opts.jobs) as pool:
        futures = {pool.submit(run_one, tc, opts.timeout, jq): tc for tc in todo}
        for f in concurrent.futures.as_completed(futures):
            results[futures[f]["name"]] = f.result()

    by = {}
    for r in results.values():
        by[r["outcome"]] = by.get(r["outcome"], 0) + 1
    ran = len(todo)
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
