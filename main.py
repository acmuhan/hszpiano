"""CLI entrypoint for MIDI to keyboard script converter/player."""

from __future__ import annotations

import argparse

from exporter import default_output_path, export_events_to_json
from mapping import list_profiles
from menu import run_interactive_menu
from parser import parse_score_file
from player import play_events


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert MIDI into keyboard key events and optionally auto-play."
    )
    available_profiles = list_profiles() or ["sky", "legacy"]

    parser.add_argument("--input", help="Input score file (.mid/.midi/.xml/.musicxml/.mxl/.abc/.smm/.smmjson)")
    parser.add_argument("-o", "--output", help="Output JSON path")
    parser.add_argument("--play", action="store_true", help="Auto-play after parsing/export")
    parser.add_argument("--speed", type=float, default=1.0, help="Playback speed multiplier")
    parser.add_argument(
        "--start-delay",
        type=float,
        default=3.0,
        help="Seconds to wait before playback starts",
    )
    parser.add_argument(
        "--profile",
        choices=available_profiles,
        default="sky" if "sky" in available_profiles else available_profiles[0],
        help="Key mapping profile name from profiles/*.json",
    )
    parser.add_argument(
        "--transpose",
        type=int,
        default=0,
        help="Transpose semitones applied before mapping",
    )
    parser.add_argument(
        "--instruments",
        default="harp,guitar,flute",
        help="Comma-separated filter: harp,guitar,flute. Use 'all' for no filter.",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Run interactive menu mode",
    )
    return parser


def _parse_instruments(raw: str) -> list[str]:
    text = (raw or "").strip().lower()
    if not text or text == "all":
        return []
    return [x.strip() for x in text.split(",") if x.strip()]


def run_cli(args: argparse.Namespace) -> int:
    parsed = parse_score_file(
        args.input,
        profile=args.profile,
        transpose=args.transpose,
        instruments=_parse_instruments(args.instruments),
    )

    output_path = args.output or default_output_path(args.input)
    exported = export_events_to_json(parsed, output_path, speed=args.speed)
    print(f"Exported JSON: {exported}")

    if args.play:
        result = play_events(parsed.get("events", []), speed=args.speed, start_delay=args.start_delay)
        print(f"Playback status: {result.get('status')} - {result.get('reason')}")

    summary = parsed.get("summary", {})
    print(
        "Summary: "
        f"tracks={parsed.get('track_count', 0)}, "
        f"selected={','.join(parsed.get('selected_instruments', [])) or 'all'}, "
        f"total={summary.get('total_note_events', 0)}, "
        f"mapped={summary.get('mapped_events', 0)}, "
        f"skipped={summary.get('skipped_events', 0)}"
    )

    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.interactive or not args.input:
        run_interactive_menu()
        return 0

    return run_cli(args)


if __name__ == "__main__":
    raise SystemExit(main())


