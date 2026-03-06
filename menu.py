"""Interactive menu flow."""

from __future__ import annotations

import os
from typing import Any, Dict, Optional, Tuple

from exporter import default_output_path, export_events_to_json
from mapping import list_profiles
from parser import SUPPORTED_EXTENSIONS, parse_score_file
from player import play_events


def _ask_float(prompt: str, default: float) -> float:
    raw = input(f"{prompt} [{default}]: ").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        print("Invalid number, using default.")
        return default
    return value


def _ask_int(prompt: str, default: int) -> int:
    raw = input(f"{prompt} [{default}]: ").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        print("Invalid integer, using default.")
        return default
    return value


def _resolve_output_path(input_path: str) -> str:
    raw = input(f"Output JSON path [{default_output_path(input_path)}]: ").strip()
    return raw if raw else default_output_path(input_path)


def _cache_key(
    score_path: str,
    profile: str,
    transpose: int,
    instruments: Tuple[str, ...],
) -> Tuple[str, str, int, Tuple[str, ...]]:
    return (score_path, profile, transpose, instruments)


def _parse_with_cache(
    cache: Dict[str, Any],
    score_path: str,
    profile: str,
    transpose: int,
    instruments: Tuple[str, ...],
) -> Dict[str, Any]:
    key = _cache_key(score_path, profile, transpose, instruments)
    if cache.get("key") == key and cache.get("parsed") is not None:
        return cache["parsed"]

    parsed = parse_score_file(
        score_path,
        profile=profile,
        transpose=transpose,
        instruments=instruments,
    )
    cache["key"] = key
    cache["parsed"] = parsed
    return parsed


def run_interactive_menu() -> None:
    cache: Dict[str, Any] = {"key": None, "parsed": None}
    score_path: Optional[str] = None

    available_profiles = list_profiles() or ["sky", "legacy"]
    profile = "sky" if "sky" in available_profiles else available_profiles[0]
    transpose = 0
    instruments: Tuple[str, ...] = ("harp", "guitar", "flute")

    while True:
        print("\n=== Keyboard Script Player ===")
        print(f"Current file: {score_path if score_path else '(none)'}")
        print(f"Mapping profile: {profile} | Transpose: {transpose}")
        print(f"Available profiles: {','.join(available_profiles)}")
        print(f"Selected instruments: {','.join(instruments) if instruments else '(all)'}")
        print("1) Select score file")
        print("2) Preview parse summary")
        print("3) Export JSON")
        print("4) Play")
        print("5) Settings")
        print("6) Exit")

        choice = input("Choose: ").strip()

        if choice == "1":
            candidate = input(
                "Enter score file (.mid/.midi/.xml/.musicxml/.mxl/.abc/.smm/.smmjson): "
            ).strip().strip('"')
            if not candidate:
                print("Path cannot be empty.")
                continue
            if not os.path.isfile(candidate):
                print("File not found.")
                continue
            ext = os.path.splitext(candidate)[1].lower()
            if ext not in SUPPORTED_EXTENSIONS:
                print("Invalid file type. Supported: .mid .midi .xml .musicxml .mxl .abc .smm .smmjson")
                continue
            score_path = os.path.abspath(candidate)
            cache["key"] = None
            cache["parsed"] = None
            print(f"Selected: {score_path}")

        elif choice == "2":
            if not score_path:
                print("Please select a score file first.")
                continue
            try:
                parsed = _parse_with_cache(cache, score_path, profile, transpose, instruments)
            except Exception as exc:
                print(f"Parse failed: {exc}")
                continue

            summary = parsed.get("summary", {})
            print("--- Summary ---")
            print(f"Format: {parsed.get('source_format', 'unknown')}")
            print(f"Duration: {parsed.get('duration_seconds', 0)}s")
            print(f"Track count: {parsed.get('track_count', 0)}")
            print(f"Detected instruments: {','.join(parsed.get('detected_instruments', [])) or '(none)'}")
            print(f"Selected instruments: {','.join(parsed.get('selected_instruments', [])) or '(all)'}")
            print(f"Total note events: {summary.get('total_note_events', 0)}")
            print(f"Mapped events: {summary.get('mapped_events', 0)}")
            print(f"Skipped events: {summary.get('skipped_events', 0)}")
            print(f"Mapping keys: {summary.get('mapping_key_count', 0)}")

        elif choice == "3":
            if not score_path:
                print("Please select a score file first.")
                continue
            try:
                parsed = _parse_with_cache(cache, score_path, profile, transpose, instruments)
                speed = _ask_float("Speed", 1.0)
                output_path = _resolve_output_path(score_path)
                saved_path = export_events_to_json(parsed, output_path, speed=speed)
                print(f"Exported JSON: {saved_path}")
            except Exception as exc:
                print(f"Export failed: {exc}")

        elif choice == "4":
            if not score_path:
                print("Please select a score file first.")
                continue
            try:
                parsed = _parse_with_cache(cache, score_path, profile, transpose, instruments)
                speed = _ask_float("Speed", 1.0)
                start_delay = _ask_float("Start delay (seconds)", 3.0)
                result = play_events(parsed.get("events", []), speed=speed, start_delay=start_delay)
                print(f"Playback status: {result.get('status')} - {result.get('reason')}")
            except Exception as exc:
                print(f"Playback failed: {exc}")

        elif choice == "5":
            available_profiles = list_profiles() or ["sky", "legacy"]
            raw_profile = input(
                f"Mapping profile [{profile}] (options: {','.join(available_profiles)}): "
            ).strip().lower()
            if raw_profile:
                if raw_profile in available_profiles:
                    profile = raw_profile
                else:
                    print("Invalid profile, keeping current.")

            transpose = _ask_int("Transpose (semitones)", transpose)

            raw_inst = input(
                "Instrument filter comma list (harp,guitar,flute), type 'all' for no filter "
                f"[{','.join(instruments)}]: "
            ).strip()
            if raw_inst.lower() == "all":
                instruments = tuple()
            elif raw_inst:
                instruments = tuple(
                    sorted({x.strip().lower() for x in raw_inst.split(",") if x.strip()})
                )

            cache["key"] = None
            cache["parsed"] = None
            print("Settings updated.")

        elif choice == "6":
            print("Bye.")
            return

        else:
            print("Invalid choice. Please choose 1-6.")
