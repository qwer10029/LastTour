"""Offline integrity checks, replaceable with a project validator."""

import json
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel


class DataIssue(BaseModel):
    path: str
    message: str


class ValidationResult(BaseModel):
    passed: bool
    validator: str
    files_checked: int
    issues: list[DataIssue]


def check_integrity(project: Path) -> ValidationResult:
    """Check JSON objects, dialogue entry points and the loot fallback item."""
    data = project / "data"
    files = sorted(data.rglob("*.json"))
    issues = []
    if not files:
        issues.append(DataIssue(path="data", message="No JSON data files found"))
    for file in files:
        path = file.relative_to(project).as_posix()
        try:
            obj = json.loads(file.read_text(encoding="utf-8-sig"))
            if not isinstance(obj, dict) or not obj:
                raise ValueError("Expected a non-empty JSON object")
            if file.parent == data / "dialogues":
                nodes, start = obj.get("nodes"), obj.get("start_node")
                if not isinstance(nodes, dict) or not isinstance(start, str) or start not in nodes:
                    raise ValueError("start_node must reference a dialogue node")
            if file == data / "item_defs.json":
                items, fallback = obj.get("items"), obj.get("loot_fallback_item")
                if not isinstance(items, dict) or not isinstance(fallback, str) or fallback not in items:
                    raise ValueError("loot_fallback_item must reference an item")
        except (OSError, ValueError) as exc:
            issues.append(DataIssue(path=path, message=str(exc)))
    return ValidationResult(
        passed=not issues, validator="integrity", files_checked=len(files), issues=issues
    )


def validate_project_data(
    project: Path, validator: Callable[[Path], ValidationResult] = check_integrity
) -> ValidationResult:
    """Run the selected validator on the Godot project directory."""
    return validator(project)
