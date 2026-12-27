"""Recount paired first answers. Python 3.11+, standard library only, fully offline."""
from __future__ import annotations
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readout

MODEL = "gpt-5.4"
EXPECTED = {
    "attempts.jsonl": "91c5916fd9f832e640b60deae45022c29b96b79f83325847947f39afc0ddc919",
    "requests.json": "0475192231a96c9fd7f744fe77c9deb4e17717b0782800e3245a493da89cab7b",
    "verdicts.json": "0a6e7474afd68ee56cb215a0e97303e48debf693e2cd80dc9719e2dd0506173f",
}


def choose(names, full):
    """Use no task answer key here. Full was collected independently of names."""
    keep = bool(names["offered"] and names["schema"] is True)
    return (names if keep else full), names["input_tokens"] + (0 if keep else full["input_tokens"])


def replay(rows):
    sets = {}
    for r in rows:
        if r["panel"] != "six" or r["model_requested"] != MODEL:
            continue
        readout.check(r["source"] == readout.SOURCE and len(set(r["options"])) == 6
                      and r["available"], "Wrong source or candidate set")
        arms = sets.setdefault((r["case"], r["lang"]), {})
        readout.check(r["arm"] not in arms, "Duplicate response position")
        arms[r["arm"]] = r
    totals = Counter()
    kept_mismatch = []
    pairs = []
    for key, arms in sorted(sets.items()):
        readout.check(set(arms) == set(readout.ARMS["six"]), "Incomplete group")
        readout.check(len({tuple(r["options"]) for r in arms.values()}) == 1, "Different options")
        if any(r["status"] in readout.ABSENT for r in arms.values()):
            continue
        names, full, trim = (arms[a] for a in ("names", "full", "trim"))
        readout.check(all(type(a["input_tokens"]) is int for a in arms.values()), "Missing usage")
        picked, tokens = choose(names, full)
        hit = picked["category"] == "matched"
        if picked is names and not hit:
            kept_mismatch.append("/".join(key))
        totals.update(n=1, names_legal=int(picked is names), fallback=int(picked is full),
                      dispatch_match=int(hit), dispatch_inputs=tokens,
                      trim_match=int(trim["category"] == "matched"), trim_inputs=trim["input_tokens"])
        pairs.append(dict(question="/".join(key), picked=picked["arm"],
                          dispatch=picked["category"], dispatch_inputs=tokens,
                          trim=trim["category"], trim_inputs=trim["input_tokens"]))
    return dict(**totals, tasks=len({r["question"].split("/")[0] for r in pairs}),
                kept_mismatch=kept_mismatch, pairs=pairs)


def compute():
    for name, digest in EXPECTED.items():
        readout.check(hashlib.sha256((readout.STORE / name).read_bytes()).hexdigest() == digest,
                      "Changed compatible record file")
    rows = readout.load()
    trap = {r["arm"]: dict(options=r["options"], response=json.loads(r["response"]))
            for r in rows if (r["panel"], r["model_requested"], r["case"], r["lang"])
            == ("trap", MODEL, "C19", "en")}
    return dict(source=readout.SOURCE, model_requested=MODEL,
                method="Post-hoc splice of independent replies. No live retry or tool execution.",
                c19_en=trap, six=replay(rows))


if __name__ == "__main__":
    print(json.dumps(compute(), ensure_ascii=False, indent=2))
