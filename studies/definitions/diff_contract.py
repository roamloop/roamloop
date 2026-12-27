"""Offline replay for the public definition study. Only aggregate counts leave the study."""
from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter
from importlib.metadata import version
from pathlib import Path

from jsonschema import Draft202012Validator as Draft
from jsonschema.validators import extend


def node(groups):
    command = ["node", str(Path(__file__).with_suffix(".cjs"))]
    response = subprocess.run(command, input=json.dumps(groups, allow_nan=False),
                              text=True, capture_output=True, check=True, timeout=90)
    return json.loads(response.stdout)


def load(capture):
    schemas = []
    sets = 0
    for path in sorted(capture.glob("*.json")):
        if path.name.endswith(".meta.json"):
            continue
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 2**20:
            raise ValueError("Expected small regular files")
        tools = json.loads(path.read_bytes())["tools"]
        sets += 1
        schemas.extend(tool["inputSchema"] for tool in tools)
        if sets > 64 or len(schemas) > 500:
            raise ValueError("Unexpected capture size")
    if not schemas:
        raise ValueError("Empty capture")
    if any(not isinstance(s, dict) or len(json.dumps(s)) > 16384 for s in schemas):
        raise ValueError("Unexpected schema size")
    # Validate both graphs before following any pointer or running an oracle.
    node([dict(schema=s, values=[]) for s in schemas])
    return sets, schemas


def patterns(s):
    if isinstance(s, bool):
        return
    if "pattern" in s:
        yield s["pattern"]
    for k in ("properties", "$defs"):
        for sub in s.get(k, {}).values():
            yield from patterns(sub)
    for k in ("anyOf", "oneOf", "allOf", "prefixItems"):
        for sub in s.get(k, []):
            yield from patterns(sub)
    for k in ("propertyNames", "items", "additionalProperties", "not"):
        if k in s:
            yield from patterns(s[k])


def make(root, s, mode=0, budget=None):
    """Small deterministic probes for this corpus. Only the validators assign truth."""
    if budget is None:
        budget = [512]
    budget[0] -= 1
    if budget[0] < 0:
        raise ValueError("Candidate expansion exceeded the study limit")
    if isinstance(s, bool):
        return "v"
    if "$ref" in s:
        ref = s["$ref"]
        if not ref.startswith("#/$defs/") or "%" in ref:
            raise ValueError("Unexpected study pointer")
        target = root
        for k in ref[2:].split("/"):
            target = target[k.replace("~1", "/").replace("~0", "~")]
        return make(root, target, mode, budget)
    for k in ("anyOf", "oneOf"):
        if k in s:
            return make(root, s[k][mode % len(s[k])], mode, budget)
    if "const" in s:
        return s["const"]
    if s.get("enum"):
        return s["enum"][mode % len(s["enum"])]
    kind = s.get("type")
    if isinstance(kind, list):
        kind = kind[mode % len(kind)]
    if kind == "object":
        props = s.get("properties", {})
        names = s.get("required", []) if not mode else props.keys()
        return {k: make(root, props.get(k, {}), mode, budget) for k in names
                if not list(patterns(props.get(k, {})))}
    if kind == "array":
        n = min(4, int(s.get("minItems", 1)))
        return [make(root, s.get("items", {}), mode, budget) for _ in range(n)]
    if kind == "string":
        return "v" * min(1024, max(1, int(s.get("minLength", 0))))
    if kind == "boolean":
        return bool(mode % 2)
    if kind in ("number", "integer"):
        return min(s.get("maximum", 999999), max(1, s.get("minimum", 0), s.get("exclusiveMinimum", 0) + 1))
    return None if kind == "null" else "v"


def cases(s):
    base = make(s, s)
    yield from ({}, None, [], "v", base, {**base, "test_extra": 0})
    for mode in range(1, 4):
        yield make(s, s, mode)
    for k, prop in s.get("properties", {}).items():
        yield {a: b for a, b in base.items() if a != k}
        if list(patterns(prop)):
            continue
        for x in [None, True, 0, -1, 1.5, "", "abc", [], {}, make(s, prop), make(s, prop, 1)]:
            yield {**base, k: x}
        for bound in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
            if isinstance(prop, dict) and bound in prop:
                for offset in [-1, 0, 1]:
                    val = prop[bound] + offset
                    if abs(val) <= 9007199254740991:
                        yield {**base, k: val}


def block_pattern(_validator, _rule, instance, _schema):
    if isinstance(instance, str):
        raise ValueError("Use the independent finite pattern probes")
    return ()


def oracle(schema, values):
    # Pattern strings get independent positive and negative probes below. Ensure
    # these instance paths never reach Python's native regular expression engine.
    if list(patterns(schema)):
        guard = extend(Draft, {"pattern": block_pattern})(schema)
        for value in values:
            guard.is_valid(value)
    validator = Draft(schema)
    return [validator.is_valid(x) for x in values]


def pattern_cases(source):
    """Expand literal choices and probe the two ends of the ASCII digit range."""
    exact = source.endswith("$")
    body = source[1:-1] if exact else source[1:]
    words = [""]
    while body:
        if body.startswith("("):
            group, body = body[1:].split(")", 1)
            choices = group.split("|")
            if body.startswith("?"):
                choices.append("")
                body = body[1:]
        elif body.startswith("\\d"):
            choices = ["0", "9"]
            body = body[2:]
        else:
            choices = [body[0]]
            body = body[1:]
        if len(words) * len(choices) > 128:
            raise ValueError("Pattern exceeds the study grammar")
        words = [z + y for z in words for y in choices]
    expected = {x: True for x in words}
    expected.update({x + "!": not exact for x in words})
    expected.update({"!" + x: False for x in words})
    expected[""] = "" in words
    return expected


def compare(capture):
    sets, schemas = load(capture)
    groups = []
    remaining = 16 * 1024 * 1024
    for schema in schemas:
        unique = {}
        for x in cases(schema):
            key = json.dumps(x, sort_keys=True)
            remaining -= 1 + len(key)
            if len(key) > 4096 or remaining < 0:
                raise ValueError("Candidate data exceeded the study limit")
            unique[key] = x
        groups.append(dict(schema=schema, values=list(unique.values())))
    response = node(groups)
    scores = Counter()
    for g, result in zip(groups, response["results"], strict=True):
        values = g["values"]
        original = oracle(g["schema"], values)
        projected = oracle(result["projected"], values)
        scores["schemas_with_positive"] += any(original)
        scores["schemas_with_negative"] += not all(original)
        scores["schemas_trimmed"] += result["removed"] > 0
        scores["definitions_removed"] += result["removed"]
        scores["trim_skipped"] += result["skipped"]
        for (a, b), x, y in zip(result["pairs"], original, projected, strict=True):
            scores["cases"] += 1
            scores["reference_valid"] += x
            scores["reference_invalid"] += not x
            scores["unknown_original"] += a is None
            scores["unknown_projected"] += b is None
            scores["original_mismatches"] += a is not x
            scores["projected_mismatches"] += b is not y
            scores["reference_projection_changes"] += x is not y
            scores["node_projection_changes"] += a is not b
    masks = [p for s in schemas for p in patterns(s)]
    probes = [pattern_cases(m) for m in masks]
    jobs = [dict(schema={"pattern": m}, values=list(expected))
            for m, expected in zip(masks, probes, strict=True)]
    scores["patterns"] = len(masks)
    scores["independent_pattern_cases"] = sum(map(len, probes))
    scores["pattern_mismatches"] = 0
    for result, expected in zip(node(jobs)["results"], probes, strict=True):
        for (a, b), truth in zip(result["pairs"], expected.values(), strict=True):
            scores["pattern_mismatches"] += a is not truth or b is not truth
    return dict(sets=sets, schemas=len(schemas), node=response["node"],
                jsonschema=version("jsonschema"), format="annotation", **scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True,
                        help="Local directory of saved tools/list JSON snapshots")
    args = parser.parse_args()
    try:
        report = compare(args.capture)
    except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError, RecursionError):
        parser.exit(2, "Cannot replay these snapshots. Check the capture structure and study dependencies.\n")
    print(json.dumps(report, sort_keys=True, indent=2))
    if (report["schemas_with_positive"] != report["schemas"]
            or report["schemas_with_negative"] != report["schemas"]
            or any(v for k, v in report.items() if k.endswith(("_changes", "_mismatches")))):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
