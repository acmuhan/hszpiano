"""JSON export helpers."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict


def default_output_path(input_path: str) -> str:
    base, _ = os.path.splitext(input_path)
    return f"{base}.json"


def export_events_to_json(parsed: Dict[str, Any], output_path: str, speed: float = 1.0) -> str:
    payload = {
        "meta": {
            "source": parsed.get("source"),
            "source_format": parsed.get("source_format"),
            "profile": parsed.get("profile"),
            "transpose": parsed.get("transpose", 0),
            "track_count": parsed.get("track_count", 0),
            "selected_instruments": parsed.get("selected_instruments", []),
            "detected_instruments": parsed.get("detected_instruments", []),
            "ticks_per_beat": parsed.get("ticks_per_beat"),
            "duration_seconds": parsed.get("duration_seconds"),
            "speed": speed,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        },
        "summary": parsed.get("summary", {}),
        "events": parsed.get("events", []),
        "skipped_notes": parsed.get("skipped_notes", []),
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    return os.path.abspath(output_path)
