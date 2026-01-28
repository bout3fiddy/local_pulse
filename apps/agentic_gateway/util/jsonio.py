from __future__ import annotations

import json
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def json_dumps(data: Any, *, indent: int | None = 2) -> str:
    return json.dumps(data, ensure_ascii=False, indent=indent, default=_json_default)


def print_json(data: Any, *, indent: int | None = 2) -> None:
    sys.stdout.write(json_dumps(data, indent=indent))
    sys.stdout.write("\n")


def read_json_file(path: str | Path) -> Any:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8"))


def read_json_stdin() -> Any:
    raw = sys.stdin.read()
    if not raw.strip():
        raise ValueError("stdin is empty")
    return json.loads(raw)


def parse_optional_string_list(value: str | Path | None) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    if isinstance(value, Path) or Path(value).exists():
        payload = read_json_file(value)
        if isinstance(payload, list):
            items = [str(item).strip() for item in payload if str(item).strip()]
            return items if items else None
        return None
    raw = str(value)
    items = [part.strip() for part in raw.split(",") if part.strip()]
    return items if items else None
