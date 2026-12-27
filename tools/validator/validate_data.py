#!/usr/bin/env python3
"""Read-only LastTour data checks. Run with --help for CLI options."""

import argparse
import json
import math
from pathlib import Path

if __package__:
    from . import rules, schema
else:
    import rules
    import schema

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "schemas"
# Include the unreferenced review draft and finale alongside the loader targets.
FIXED = {
    "armory_sites.json", "item_defs.json", "journal_encounters.json",
    "run_config.json", "stories.json", "survival_config.json",
    "night_td/blueprint_catalog.json", "night_td/blueprint_catalog_draft.json",
    "night_td/energy.json", "night_td/enemy_defs.json",
    "night_td/tower_defs.json", "night_td/tower_upgrades.json",
}
WAVES = {
    f"night_td/waves/{name}.json" for name in (
        "night_wave_demo", "night_wave_mid", "night_wave_heavy",
        "night_wave_final_terminal", "night_wave_thunder_leiting", "tutorial_wave",
    )
}


def schema_name(name):
    path = Path(name)
    if name in FIXED:
        return path.stem.removesuffix("_draft")
    if path.suffix == ".json":
        return {"dialogues": "dialogue", "night_td/waves": "wave"}.get(path.parent.as_posix())


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def finite_number(token):
    if not math.isfinite(float(token)):
        raise ValueError("number outside finite JSON range")
    return float(token) if any(c in token for c in ".eE") else int(token)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_constant=finite_number, parse_float=finite_number, parse_int=finite_number)


def resources(value, path=""):
    """Find Godot resource literals, including values in open-ended maps."""
    if isinstance(value, str) and value.startswith("res://"):
        yield path, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from resources(child, schema.pointer(path, key))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from resources(child, schema.pointer(path, i))


def resource_exists(game, resource):
    relative = resource.removeprefix("res://")
    if "\\" in relative or any(part in ("", ".", "..") for part in relative.split("/")):
        return False
    try:
        target = (game / relative).resolve()
        return target.is_relative_to(game) and target.is_file()
    except (ValueError, RuntimeError, OSError):
        return False


def validate(root=ROOT):
    game = (Path(root) / "game").resolve()
    data = game / "data"
    errors = []
    documents = {}
    schemas = {}

    def report(name, path, code, message):
        errors.append(dict(file="game/data/" + name, path=path, code=code, message=message))

    names = {p.relative_to(data).as_posix() for p in data.rglob("*") if p.is_file()}
    for name in sorted((FIXED | WAVES) - names):
        report(name, "", "missing", "required data file is missing")
    for name in sorted(names):
        kind = schema_name(name)
        if kind is None:
            report(name, "", "unknown", "no schema assigned to this data file")
            continue
        try:
            source = data / name
            if not source.resolve().is_relative_to(game):
                report(name, "", "resource", "file resolves outside the Godot project")
                continue
            document = read_json(source)
        except OSError as exc:
            report(name, "", "io", exc.strerror)
            continue
        except (ValueError, RecursionError, RuntimeError) as exc:
            report(name, "", "parse", str(exc))
            continue
        if kind not in schemas:
            try:
                schemas[kind] = read_json(SCHEMAS / f"{kind}.schema.json")
            except (ValueError, OSError) as exc:
                report(name, "", "schema", f"cannot load {kind} schema ({exc})")
                continue
        issues = list(schema.violations(document, schemas[kind]))
        for path, message in issues:
            report(name, path, "schema", message)
        # Keep malformed objects out of the indexes and downstream rules.
        if not issues:
            for path, resource in resources(document):
                if not resource_exists(game, resource):
                    report(name, path, "resource", f"missing or invalid project file {resource!r}")
            documents[name] = document

    rules.check(documents, report)
    errors.sort(key=lambda e: (e["file"], e["path"], e["code"], e["message"]))
    return {"ok": not errors, "files": len(names), "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="repository containing game/data (defaults to this checkout)")
    parser.add_argument("--json", action="store_true", help="emit a single JSON report")
    args = parser.parse_args()
    result = validate(args.root)
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        for error in result["errors"]:
            print("{file}#{path} [{code}] {message}".format(**error))
        print(f"Checked {result['files']} files, {len(result['errors'])} error(s).")
    return int(not result["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
