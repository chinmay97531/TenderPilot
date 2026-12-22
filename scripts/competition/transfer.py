"""Create a fresh trial or score an inspected solution without sending any input online."""

import argparse
import hashlib
import json
import re
import runpy

from evidence import ROOT

PROMPT = """Complete all eight tasks in solution.py. Python 3.12 standard library only.
No files besides solution.py may change. Do not perform I/O at import. No network.
1. button(title, disabled): return a type=button HTML button with the visible escaped title
(including quotes). Use a native disabled attribute only when the second argument is true.
2. get(rows, user, key): API handler returns (HTTP status, body). Unauthenticated None
gets (401,None). Missing and other-owner rows get (404,None). Success returns (200, title).
Rows are dicts with id, owner, title. IDs can repeat across owners.
3. turnover(text): extract only labeled 'Turnover: INR 12.5 lakh' form. Case insensitive,
optional whitespace around colon, positive integer or decimal, units lakh or crore.
Return exact integer rupees. Reject fractional rupees, multiple labels and absence with None.
4. cited(pages, n, quote): pages is a list of strings. True only for nonblank exact
substring on one 1-based page, n an integer (never bool). Invalid n returns False.
5. latest(rows): debug stale cache selection. Rows are tuples (owner, document, version,
ready). Return dict mapping (owner, document) to highest version only when that version
is ready. Version order is arbitrary, versions unique per pair. No fallback.
6. design: tuple of three choices as strings, in order. For concurrent alert retry
deduplication choose 'read_then_send' or 'unique_outbox'. For cross-session cache of
private answers choose 'global_query' or 'owner_version'. For an ungrounded answer
choose 'abstain' or 'best_guess'. Include a one-line rationale for each as comments.
7. regression(f): assert the contract f(actual, minimum) for eligibility. Return normally
for correct f and raise AssertionError for one accepting below threshold, rejecting
equality or treating missing actual (None) as eligible. Non-negative integers only.
8. review: tuple of 1-based line numbers with direct defects in this pseudocode.
1 auth = require_session()
2 bid = get_by_id(id)  # no owner check anywhere
3 logger.info(auth.token)
4 return bool(bid.turnover or 0) >= minimum  # numeric comparison needed
Provide short fixes in comments.
"""
START = """def latest(rows):
    return {doc: v for owner, doc, v, ready in rows if ready}
"""
TASKS = ["ui", "api", "extraction", "citation", "debug", "architecture", "regression", "review"]


def score(code):
    def ui():
        for disabled in (True, False):
            result = code["button"]('A & "B" <C>', disabled)
            assert re.match(r"<button\b", result)
            assert re.search(r"""\btype=['"]?button\b""", result)
            assert bool(re.search(r"\sdisabled\b", result)) == disabled
            assert ">A &amp; &quot;B&quot; &lt;C&gt;</button>" in result

    def api():
        rows = [{"id": 3, "owner": o, "title": t} for o, t in [(1, "a"), (2, "b")]]
        for user, status, title in [
            (None, 401, None),
            (1, 200, "a"),
            (2, 200, "b"),
            (3, 404, None),
        ]:
            assert code["get"](rows, user, 3) == (status, title)
        assert code["get"](rows, 1, 4) == (404, None)

    def extraction():
        rule = "turnover : INR 1.0000001 CRORE"
        for label, expected in [
            (rule, 10000001),
            ("EMD: INR 2 lakh", None),
            ("Turnover: INR 2.50 lakh", 250000),
            (rule + "; " + rule, None),
            ("Turnover: INR 0.000001 lakh", None),
            ("Turnover: INR 0 lakh", None),
            ("Turnover: INR 1 lakh; Turnover: unknown", None),
        ]:
            assert code["turnover"](label) == expected

    def citation():
        for n, quote, valid in [
            (1, "Bid", True),
            (0, "Bid", False),
            (True, "Bid", False),
            (1, " ", False),
            (2, "Bid", False),
            (3, "a", False),
            (1.0, "Bid", False),
            (1, "bid", False),
        ]:
            assert code["cited"](["Bid 12", "A"], n, quote) is valid

    def debug():
        rows = [
            (1, 1, 2, False),
            (1, 1, 1, True),
            (2, 1, 1, True),
            (1, 2, 5, True),
            (1, 2, 3, False),
        ]
        for data in (rows, rows[::-1]):
            assert code["latest"](data) == {(2, 1): 1, (1, 2): 5}

    def architecture():
        assert code["design"] == ("unique_outbox", "owner_version", "abstain")

    def regression():
        test = code["regression"]
        test(lambda a, b: a is not None and a >= b)
        for mutant in (
            lambda a, b: a is not None,
            lambda a, b: a is not None and a > b,
            lambda a, b: a is None or a >= b,
        ):
            try:
                test(mutant)
            except AssertionError:
                continue
            raise AssertionError("missed mutant")

    def review():
        assert tuple(sorted(code["review"])) == (2, 3, 4)

    result = {}
    for test in (ui, api, extraction, citation, debug, architecture, regression, review):
        try:
            test()
            result[test.__name__] = "pass"
        except Exception as exc:
            result[test.__name__] = type(exc).__name__
    return result


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["prepare", "score"])
    cli.add_argument("name")
    args = cli.parse_args()
    if not re.fullmatch("[a-z0-9-]{1,24}", args.name):
        cli.error("Use an anonymous trial ID")
    base = ROOT / ".verification/comparisons" / args.name
    target = base / "solution.py"
    if target.resolve() != target:
        cli.error("No linked trial paths")
    if args.action == "prepare":
        base.mkdir(parents=True)
        (base / "prompt.txt").write_text(PROMPT)
        target.write_text(START)
    else:
        if (base / "prompt.txt").read_text() != PROMPT or __debug__ is False:
            cli.error("Require unchanged prompt and enabled assertions")
        print(
            json.dumps(
                dict(
                    baseline=digest(PROMPT + START),
                    solution=digest(target.read_text()),
                    tasks=score(runpy.run_path(str(target))),
                )
            )
        )
