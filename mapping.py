"""MIDI note-to-key mapping profile loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

_PROFILES_DIR = Path(__file__).resolve().parent / "profiles"
_DEFAULT_PROFILE = "sky"


class MappingProfileError(RuntimeError):
    """Raised when mapping profile cannot be loaded or parsed."""


def profiles_dir() -> Path:
    return _PROFILES_DIR


def list_profiles() -> List[str]:
    if not _PROFILES_DIR.exists():
        return []
    return sorted(p.stem for p in _PROFILES_DIR.glob("*.json"))


def _profile_path(profile: str) -> Path:
    name = (profile or _DEFAULT_PROFILE).strip().lower()
    return _PROFILES_DIR / f"{name}.json"


def _load_profile_raw(profile: str) -> Dict[str, object]:
    path = _profile_path(profile)
    if not path.exists():
        available = ", ".join(list_profiles()) or "(none)"
        raise MappingProfileError(f"Profile '{profile}' not found. Available: {available}")

    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise MappingProfileError(f"Failed to parse profile '{profile}': {exc}") from exc

    if not isinstance(data, dict) or "mapping" not in data:
        raise MappingProfileError(f"Profile '{profile}' is invalid: missing 'mapping'")

    return data


def get_mapping(profile: str = _DEFAULT_PROFILE, transpose: int = 0) -> Dict[int, str]:
    data = _load_profile_raw(profile)
    raw_mapping = data.get("mapping")
    if not isinstance(raw_mapping, dict):
        raise MappingProfileError(f"Profile '{profile}' has invalid 'mapping' format")

    mapping: Dict[int, str] = {}
    for note_str, key in raw_mapping.items():
        try:
            note = int(note_str)
        except Exception as exc:
            raise MappingProfileError(
                f"Profile '{profile}' contains non-integer note key: {note_str}"
            ) from exc

        if not isinstance(key, str) or not key:
            raise MappingProfileError(
                f"Profile '{profile}' contains invalid key for note {note}"
            )

        mapping[note + int(transpose)] = key

    return mapping


def map_note_to_key(note: int, profile: str = _DEFAULT_PROFILE, transpose: int = 0) -> Optional[str]:
    """Return keyboard key for a MIDI note, or None if unmapped."""
    return get_mapping(profile=profile, transpose=transpose).get(note)

