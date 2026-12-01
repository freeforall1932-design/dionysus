#!/usr/bin/env python3
"""validate_schemas.py - stdlib JSON-Schema check for this project's fixtures.

No third-party dependency: the subset of JSON Schema this project uses is
implemented here (type, required, properties, additionalProperties, items,
enum, const, pattern, minimum, maximum, minItems, allOf, if/then, format).

It does three things:
  1. proves every schemas/*.json file parses and has $schema/title/type,
  2. validates every committed fixture in fixtures/ against probe.schema.json,
  3. --selftest: feeds deliberately broken documents to the validator and fails
     unless they are rejected (a validator that cannot fail proves nothing).

Usage: python3 tools/validate_schemas.py [--selftest] [-v]
Exit 0 = clean, 1 = at least one failure.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
SCHEMAS = PROJECT / "schemas"
FIXTURES = PROJECT / "fixtures"
SPECS = PROJECT / "specs"

DATE_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

TYPE_MAP = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "number": (int, float),
    "integer": int,
    "null": type(None),
}


def is_type(value, name: str) -> bool:
    if name in ("number", "integer") and isinstance(value, bool):
        return False
    expected = TYPE_MAP.get(name)
    return expected is not None and isinstance(value, expected)


def validate(value, schema: dict, path: str, errors: list[str]) -> None:
    if not isinstance(schema, dict):
        return

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")
        return

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in enum {schema['enum']}")

    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(is_type(value, t) for t in types):
            errors.append(f"{path}: expected type {types}, got {type(value).__name__}")
            return

    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: {value!r} does not match {schema['pattern']}")
        fmt = schema.get("format")
        if fmt == "date-time" and not DATE_TIME_RE.match(value):
            errors.append(f"{path}: {value!r} is not an RFC 3339 date-time")
        if fmt == "date" and not DATE_RE.match(value):
            errors.append(f"{path}: {value!r} is not a YYYY-MM-DD date")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} > maximum {schema['maximum']}")

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required property {key!r}")
        props = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                validate(item, props[key], f"{path}.{key}", errors)
            elif extra is False:
                errors.append(f"{path}: unexpected property {key!r}")
            elif isinstance(extra, dict):
                validate(item, extra, f"{path}.{key}", errors)

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: {len(value)} items < minItems {schema['minItems']}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for i, item in enumerate(value):
                validate(item, item_schema, f"{path}[{i}]", errors)

    for sub in schema.get("allOf", []):
        validate(value, sub, path, errors)

    if "if" in schema and "then" in schema:
        probe: list[str] = []
        validate(value, schema["if"], path, probe)
        if not probe:
            validate(value, schema["then"], path, errors)


def load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except json.JSONDecodeError as exc:
        return None, f"{path.name}: invalid JSON: {exc}"


def check_schema_files() -> list[str]:
    errors: list[str] = []
    names = sorted(SCHEMAS.glob("*.json"))
    if not names:
        return [f"no schemas found under {SCHEMAS.name}/"]
    for path in names:
        doc, err = load(path)
        if err:
            errors.append(err)
            continue
        for key in ("$schema", "title", "type"):
            if key not in doc:
                errors.append(f"{path.name}: missing {key}")
        if doc.get("type") != "object":
            errors.append(f"{path.name}: root type should be object")
    return errors


def check_fixtures(schema: dict) -> list[str]:
    errors: list[str] = []
    files = sorted(FIXTURES.glob("*.json"))
    if not files:
        return [f"no fixtures found under {FIXTURES.name}/"]
    seen_ids: dict[str, str] = {}
    for path in files:
        doc, err = load(path)
        if err:
            errors.append(err)
            continue
        found: list[str] = []
        validate(doc, schema, path.name, found)
        errors.extend(found)
        fid = doc.get("id") if isinstance(doc, dict) else None
        if isinstance(fid, str):
            if fid in seen_ids:
                errors.append(f"{path.name}: duplicate probe id {fid!r} (also {seen_ids[fid]})")
            seen_ids[fid] = path.name
        if doc.get("indicator") and not (PROJECT / "specs" / f"{doc['indicator']}.md").exists():
            # Soft at CP-0; a fixture must point at a spec once specs land. Warn only.
            print(f"  note: {path.name} references specs/{doc['indicator']}.md (not written yet)")
    return errors


def check_specs(spec_schema: dict) -> list[str]:
    """Every specs/<n>.json must validate, and name the study the engine knows."""
    errors: list[str] = []
    files = sorted(SPECS.glob("*.json"))
    for path in files:
        doc, err = load(path)
        if err:
            errors.append(err)
            continue
        found: list[str] = []
        validate(doc, spec_schema, path.name, found)
        errors.extend(found)
        engine = PROJECT / "ui" / "src" / "indicators.js"
        if engine.exists() and f"{doc.get('indicator')}:" not in engine.read_text(encoding="utf-8"):
            errors.append(f"{path.name}: indicator {doc.get('indicator')!r} has no implementation in ui/src/indicators.js")
        md = path.with_suffix(".md")
        if not md.exists():
            errors.append(f"{path.name}: missing prose page {md.name}")
    return errors


def selftest(probe_schema: dict) -> list[str]:
    """The validator must reject bad documents, not just accept good ones."""
    good = {
        "schema_version": 1, "id": "x-y", "indicator": "sma", "symbol": "BINANCE:BTCUSDT",
        "interval": "1h", "source": {"kind": "synthetic"}, "captured_at": "2026-11-30T00:00:00Z",
        "bars": [{"t": 0, "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 1}],
        "expected": [{"t": 0, "output": "sma", "value": None}],
    }
    problems = validate_doc(good, probe_schema)
    if problems:
        return [f"selftest: valid document rejected: {problems}"]

    cases = {
        "missing bars": {k: v for k, v in good.items() if k != "bars"},
        "bad symbol": {**good, "symbol": "BTCUSDT"},
        "bad timestamp": {**good, "captured_at": "2026-11-30"},
        "string value": {**good, "expected": [{"t": 0, "output": "sma", "value": "1.0"}]},
        "extra property": {**good, "colour": "red"},
        "consent bypass": {**good, "source": {"kind": "own-session-reading", "plan_tier": "plus"}},
        "duplicate-style id": {**good, "id": "Bad_ID"},
        "bar missing close": {**good, "bars": [{"t": 0, "o": 1, "h": 2, "l": 0.5}]},
        "empty expected": {**good, "expected": []},
    }
    errors = []
    for name, doc in cases.items():
        if not validate_doc(doc, probe_schema):
            errors.append(f"selftest: validator accepted an invalid document ({name})")

    # And a prepared own-session-reading document with consent must pass.
    consented = {**good, "source": {"kind": "own-session-reading", "plan_tier": "plus", "consented_by_owner": True}}
    if validate_doc(consented, probe_schema):
        errors.append("selftest: consented own-session-reading rejected")
    return errors


def validate_doc(doc, schema) -> list[str]:
    found: list[str] = []
    validate(doc, schema, "doc", found)
    return found


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    errors = check_schema_files()
    probe_path = SCHEMAS / "probe.schema.json"
    if not probe_path.exists():
        errors.append("schemas/probe.schema.json is missing")
        probe = None
    else:
        probe, err = load(probe_path)
        if err:
            errors.append(err)
            probe = None

    if probe:
        errors.extend(check_fixtures(probe))
        if args.selftest:
            errors.extend(selftest(probe))

    spec_path = SCHEMAS / "spec.schema.json"
    if spec_path.exists():
        spec_doc, spec_err = load(spec_path)
        if spec_err:
            errors.append(spec_err)
        else:
            errors.extend(check_specs(spec_doc))

    if args.verbose:
        for path in sorted(FIXTURES.glob("*.json")):
            print(f"  fixture: {path.name}")

    if errors:
        print("FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1
    n_schemas = len(list(SCHEMAS.glob("*.json")))
    n_fixtures = len(list(FIXTURES.glob("*.json")))
    n_specs = len(list(SPECS.glob("*.json")))
    print(f"ok: {n_schemas} schemas, {n_fixtures} fixtures, {n_specs} specs validate" + (" (validator selftest passed)" if args.selftest else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
