"""Offline evaluator for the JSON Schema 2020-12 keywords used in schemas/."""

import operator
import re


def pointer(path, key):
    """Append a token to an RFC 6901 JSON Pointer."""
    return path + "/" + str(key).replace("~", "~0").replace("/", "~1")


def matches_type(value, kind):
    if kind == "number":
        return type(value) in (int, float)
    if kind == "integer":
        return type(value) is int or (type(value) is float and value.is_integer())
    return type(value) is {"object": dict, "array": list, "string": str, "boolean": bool}[kind]


def violations(value, schema, path="", root=None):
    """Yield (pointer, message) pairs. References are local $defs only."""
    if root is None:
        root = schema
    if "$ref" in schema:
        name = schema["$ref"].removeprefix("#/$defs/")
        yield from violations(value, root["$defs"][name], path, root)

    kinds = schema.get("type", [])
    if isinstance(kinds, str):
        kinds = [kinds]
    if kinds and not any(matches_type(value, k) for k in kinds):
        yield path, "expected " + " or ".join(kinds)
        return
    if "enum" in schema and value not in schema["enum"]:
        yield path, f"expected one of {schema['enum']!r}"
    for mode in ("anyOf", "oneOf"):
        if mode in schema:
            alternatives = schema[mode]
            matches = sum(not any(violations(value, s, path, root)) for s in alternatives)
            if matches == 0 or (mode == "oneOf" and matches != 1):
                options = [", ".join(s.get("required", [])) or s.get("description", "")
                           for s in alternatives]
                yield path, f"{mode} failed, alternatives are " + " | ".join(options)

    if isinstance(value, dict):
        yield from object_violations(value, schema, path, root)
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            yield path, f"expected at least {schema['minItems']} element(s)"
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            yield path, f"expected at most {schema['maxItems']} element(s)"
        prefix = schema.get("prefixItems", [])
        for i, item in enumerate(value):
            child = pointer(path, i)
            if schema.get("uniqueItems") and item in value[:i]:
                yield child, "duplicate array element"
            sub = prefix[i] if i < len(prefix) else schema.get("items")
            if sub is not None:
                yield from violations(item, sub, child, root)
    elif isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            yield path, f"expected {schema['description']} (pattern {schema['pattern']})"
    elif type(value) in (int, float):
        for key, op, invalid in (
            ("minimum", ">=", operator.lt), ("maximum", "<=", operator.gt),
            ("exclusiveMinimum", ">", operator.le), ("exclusiveMaximum", "<", operator.ge),
        ):
            if key in schema and invalid(value, schema[key]):
                yield path, f"expected value {op} {schema[key]}"


def object_violations(value, schema, path, root):
    if len(value) < schema.get("minProperties", 0):
        yield path, f"expected at least {schema['minProperties']} field(s)"
    if "maxProperties" in schema and len(value) > schema["maxProperties"]:
        yield path, f"expected at most {schema['maxProperties']} field(s)"
    required = set(schema.get("required", []))
    for key, keys in schema.get("dependentRequired", {}).items():
        if key in value:
            required.update(keys)
    for key in sorted(required - value.keys()):
        yield pointer(path, key), "missing required field"
    for key, item in value.items():
        child = pointer(path, key)
        if "propertyNames" in schema:
            yield from violations(key, schema["propertyNames"], child, root)
        sub = schema.get("properties", {}).get(key, schema.get("additionalProperties"))
        if sub is False:
            yield child, "unknown field"
        elif sub is not None:
            yield from violations(item, sub, child, root)
