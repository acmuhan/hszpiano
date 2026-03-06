"""Score parsing logic for MIDI / MusicXML / ABC / SMM."""

from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from mapping import get_mapping

INSTRUMENT_PROGRAMS = {
    "harp": {46},
    "guitar": set(range(24, 32)),
    "flute": {73},
}

SUPPORTED_EXTENSIONS = {
    ".mid",
    ".midi",
    ".xml",
    ".musicxml",
    ".mxl",
    ".abc",
    ".smm",
    ".smmjson",
}


@dataclass
class RawNoteEvent:
    time: float
    action: str
    note: int
    channel: int = 0
    velocity: int = 64
    instrument_program: int = 0
    instrument_names: Optional[List[str]] = None


def _event_priority(action: str) -> int:
    return 0 if action == "up" else 1


def _normalize_instruments(names: Optional[Iterable[str]]) -> Set[str]:
    if not names:
        return set()
    result = set()
    for name in names:
        key = str(name).strip().lower()
        if key in INSTRUMENT_PROGRAMS:
            result.add(key)
    return result


def _program_to_names(program: int) -> Set[str]:
    names = set()
    for name, programs in INSTRUMENT_PROGRAMS.items():
        if program in programs:
            names.add(name)
    return names


def _finalize_result(
    source_path: str,
    profile: str,
    transpose: int,
    track_count: int,
    duration_seconds: float,
    raw_events: List[RawNoteEvent],
    selected_instruments: Set[str],
    detected_instruments: Set[str],
    mapping: Dict[int, str],
) -> Dict[str, Any]:
    events: List[Dict[str, Any]] = []
    skipped_notes: List[Dict[str, Any]] = []

    for ev in raw_events:
        key = mapping.get(int(ev.note))
        payload = {
            "time": round(float(ev.time), 6),
            "note": int(ev.note),
            "channel": int(ev.channel),
            "velocity": int(ev.velocity),
            "instrument_program": int(ev.instrument_program),
            "instrument_names": list(ev.instrument_names or []),
        }

        if key is None:
            skipped_notes.append(payload)
            continue

        payload["action"] = ev.action
        payload["key"] = key
        events.append(payload)

    events.sort(key=lambda e: (e["time"], _event_priority(e["action"]), e["note"]))

    return {
        "source": os.path.abspath(source_path),
        "source_format": "unknown",
        "profile": profile,
        "transpose": transpose,
        "track_count": int(track_count),
        "ticks_per_beat": None,
        "duration_seconds": round(duration_seconds, 6),
        "selected_instruments": sorted(selected_instruments),
        "detected_instruments": sorted(detected_instruments),
        "events": events,
        "skipped_notes": skipped_notes,
        "summary": {
            "total_note_events": len(events) + len(skipped_notes),
            "mapped_events": len(events),
            "skipped_events": len(skipped_notes),
            "mapping_key_count": len(mapping),
        },
    }


def _parse_midi_raw(
    file_path: str, selected_instruments: Set[str]
) -> Tuple[List[RawNoteEvent], float, int, int, Set[str]]:
    try:
        from mido import MidiFile

        midi = MidiFile(file_path, clip=True)
    except Exception as exc:
        raise ValueError(f"Failed to read MIDI file: {exc}") from exc

    channel_program: Dict[int, int] = {ch: 0 for ch in range(16)}
    detected_instruments: Set[str] = set()

    current_time = 0.0
    raw_events: List[RawNoteEvent] = []

    for msg in midi:
        current_time += float(msg.time)
        channel = int(getattr(msg, "channel", 0))

        if msg.type == "program_change":
            channel_program[channel] = int(msg.program)
            detected_instruments |= _program_to_names(int(msg.program))
            continue

        if msg.type == "note_on":
            action = "up" if int(msg.velocity) == 0 else "down"
        elif msg.type == "note_off":
            action = "up"
        else:
            continue

        current_program = channel_program.get(channel, 0)
        names = _program_to_names(current_program)
        detected_instruments |= names

        if selected_instruments and names.isdisjoint(selected_instruments):
            continue

        raw_events.append(
            RawNoteEvent(
                time=current_time,
                action=action,
                note=int(msg.note),
                channel=channel,
                velocity=int(getattr(msg, "velocity", 0)),
                instrument_program=current_program,
                instrument_names=sorted(names),
            )
        )

    return raw_events, current_time, len(midi.tracks), int(midi.ticks_per_beat), detected_instruments


def _local_name(tag: str) -> str:
    return tag.split("}")[-1]


def _load_musicxml_root(file_path: str) -> ET.Element:
    ext = Path(file_path).suffix.lower()
    if ext == ".mxl":
        with zipfile.ZipFile(file_path, "r") as zf:
            xml_candidates = [n for n in zf.namelist() if n.lower().endswith(".xml")]
            if not xml_candidates:
                raise ValueError("Invalid MXL: no XML entry found")
            data = zf.read(xml_candidates[0])
        return ET.fromstring(data)

    return ET.parse(file_path).getroot()


def _pitch_to_midi(step: str, alter: int, octave: int) -> int:
    step_val = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    return (octave + 1) * 12 + step_val[step] + alter


def _parse_musicxml_raw(
    file_path: str, selected_instruments: Set[str]
) -> Tuple[List[RawNoteEvent], float, int, Set[str]]:
    try:
        root = _load_musicxml_root(file_path)
    except Exception as exc:
        raise ValueError(f"Failed to parse MusicXML: {exc}") from exc

    part_names: Dict[str, str] = {}
    for child in root:
        if _local_name(child.tag) != "part-list":
            continue
        for score_part in child:
            if _local_name(score_part.tag) != "score-part":
                continue
            pid = score_part.attrib.get("id", "")
            pname = ""
            for n in score_part:
                if _local_name(n.tag) == "part-name" and n.text:
                    pname = n.text.strip().lower()
                    break
            part_names[pid] = pname

    raw_events: List[RawNoteEvent] = []
    duration_seconds = 0.0
    detected_instruments: Set[str] = set()

    parts = [p for p in root if _local_name(p.tag) == "part"]
    for part_idx, part in enumerate(parts):
        part_id = part.attrib.get("id", f"p{part_idx}")
        part_name = part_names.get(part_id, "")

        part_inst = {name for name in INSTRUMENT_PROGRAMS if name in part_name}
        detected_instruments |= part_inst

        if selected_instruments and part_inst and part_inst.isdisjoint(selected_instruments):
            continue
        if selected_instruments and not part_inst:
            continue

        tempo = 120.0
        divisions = 1
        time_cursor = 0.0
        last_note_start = 0.0

        for measure in [m for m in part if _local_name(m.tag) == "measure"]:
            for elem in list(measure):
                name = _local_name(elem.tag)

                if name == "attributes":
                    for c in elem:
                        if _local_name(c.tag) == "divisions" and c.text:
                            divisions = max(1, int(float(c.text)))

                if name == "direction":
                    for c in elem.iter():
                        lname = _local_name(c.tag)
                        if lname == "sound" and c.attrib.get("tempo"):
                            tempo = float(c.attrib["tempo"])
                        if lname == "per-minute" and c.text:
                            tempo = float(c.text)

                if name != "note":
                    continue

                is_rest = any(_local_name(c.tag) == "rest" for c in elem)
                is_chord = any(_local_name(c.tag) == "chord" for c in elem)

                duration_div = 0
                step = None
                alter = 0
                octave = None
                velocity = 80

                for c in elem:
                    lname = _local_name(c.tag)
                    if lname == "duration" and c.text:
                        duration_div = int(float(c.text))
                    elif lname == "pitch":
                        for p in c:
                            pl = _local_name(p.tag)
                            if pl == "step" and p.text:
                                step = p.text.strip().upper()
                            elif pl == "alter" and p.text:
                                alter = int(float(p.text))
                            elif pl == "octave" and p.text:
                                octave = int(float(p.text))
                    elif lname == "velocity" and c.text:
                        velocity = int(float(c.text))

                note_duration = (duration_div / max(1, divisions)) * (60.0 / tempo)
                start_t = last_note_start if is_chord else time_cursor

                if not is_rest and step and octave is not None:
                    note_value = _pitch_to_midi(step, alter, octave)
                    raw_events.append(
                        RawNoteEvent(
                            time=start_t,
                            action="down",
                            note=note_value,
                            channel=part_idx % 16,
                            velocity=velocity,
                            instrument_names=sorted(part_inst),
                        )
                    )
                    raw_events.append(
                        RawNoteEvent(
                            time=start_t + note_duration,
                            action="up",
                            note=note_value,
                            channel=part_idx % 16,
                            velocity=0,
                            instrument_names=sorted(part_inst),
                        )
                    )

                if not is_chord:
                    last_note_start = time_cursor
                    time_cursor += note_duration

                duration_seconds = max(duration_seconds, start_t + note_duration)

    return raw_events, duration_seconds, len(parts), detected_instruments


def _parse_abc_duration(token: str, unit_len: float) -> float:
    if not token:
        return unit_len
    if token == "/":
        return unit_len / 2.0
    if token.startswith("/"):
        denom = int(token[1:]) if token[1:].isdigit() else 2
        return unit_len / max(1, denom)
    if "/" in token:
        left, right = token.split("/", 1)
        num = int(left) if left else 1
        den = int(right) if right else 2
        return unit_len * (num / max(1, den))
    return unit_len * int(token)


def _abc_note_to_midi(letter: str, accidental: int, octave_marks: str) -> int:
    base = {"C": 60, "D": 62, "E": 64, "F": 65, "G": 67, "A": 69, "B": 71}
    key = letter.upper()
    midi = base[key] + (12 if letter.islower() else 0) + accidental

    for ch in octave_marks:
        if ch == "'":
            midi += 12
        elif ch == ",":
            midi -= 12

    return midi


def _parse_abc_raw(
    file_path: str, selected_instruments: Set[str]
) -> Tuple[List[RawNoteEvent], float, int, Set[str]]:
    text = Path(file_path).read_text(encoding="utf-8-sig", errors="ignore")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("%")]

    tempo_bpm = 120.0
    unit_len = 0.5
    detected_instruments: Set[str] = set()
    body_lines: List[str] = []

    for ln in lines:
        if re.match(r"^[A-Za-z]:", ln):
            tag = ln[0].upper()
            value = ln[2:].strip()
            if tag == "Q":
                m = re.search(r"(\d+(?:/\d+)?)\s*=\s*(\d+)", value)
                if m:
                    ref = m.group(1)
                    bpm = float(m.group(2))
                    if "/" in ref:
                        a, b = ref.split("/", 1)
                        beat = float(a) / float(b)
                    else:
                        beat = float(ref)
                    tempo_bpm = bpm / max(0.001, beat * 4.0)
                elif value.isdigit():
                    tempo_bpm = float(value)
            elif tag == "L":
                if "/" in value:
                    a, b = value.split("/", 1)
                    unit_len = float(a) / float(b) * 4.0
                else:
                    unit_len = float(value)
            elif tag == "I":
                lowered = value.lower()
                for name in INSTRUMENT_PROGRAMS:
                    if name in lowered:
                        detected_instruments.add(name)
            continue

        body_lines.append(ln)

    if selected_instruments and detected_instruments and detected_instruments.isdisjoint(selected_instruments):
        return [], 0.0, 1, detected_instruments

    body = " ".join(body_lines).replace("|", " ")
    sec_per_quarter = 60.0 / tempo_bpm
    sec_per_unit = unit_len * sec_per_quarter

    pattern = re.compile(
        r"\[(?P<chord>[^\]]+)\](?P<chord_len>(?:\d+/?\d*|/\d*)?)"
        r"|(?P<rest>z)(?P<rest_len>(?:\d+/?\d*|/\d*)?)"
        r"|(?P<acc>\^{1,2}|_{1,2}|=)?(?P<note>[A-Ga-g])(?P<oct>[',]*)(?P<len>(?:\d+/?\d*|/\d*)?)"
    )

    raw_events: List[RawNoteEvent] = []
    t = 0.0

    for m in pattern.finditer(body):
        if m.group("chord") is not None:
            chord_len = _parse_abc_duration(m.group("chord_len") or "", sec_per_unit)
            chord_text = m.group("chord")
            for n in re.finditer(r"(\^{1,2}|_{1,2}|=)?([A-Ga-g])([',]*)", chord_text):
                acc_txt, note_txt, oct_txt = n.groups()
                accidental = 0
                if acc_txt == "^":
                    accidental = 1
                elif acc_txt == "^^":
                    accidental = 2
                elif acc_txt == "_":
                    accidental = -1
                elif acc_txt == "__":
                    accidental = -2
                note_value = _abc_note_to_midi(note_txt, accidental, oct_txt or "")
                raw_events.append(RawNoteEvent(time=t, action="down", note=note_value, instrument_names=sorted(detected_instruments)))
                raw_events.append(RawNoteEvent(time=t + chord_len, action="up", note=note_value, velocity=0, instrument_names=sorted(detected_instruments)))
            t += chord_len
            continue

        if m.group("rest") is not None:
            t += _parse_abc_duration(m.group("rest_len") or "", sec_per_unit)
            continue

        note_txt = m.group("note")
        if note_txt is None:
            continue

        acc_txt = m.group("acc") or ""
        accidental = 0
        if acc_txt == "^":
            accidental = 1
        elif acc_txt == "^^":
            accidental = 2
        elif acc_txt == "_":
            accidental = -1
        elif acc_txt == "__":
            accidental = -2

        duration = _parse_abc_duration(m.group("len") or "", sec_per_unit)
        note_value = _abc_note_to_midi(note_txt, accidental, m.group("oct") or "")

        raw_events.append(RawNoteEvent(time=t, action="down", note=note_value, instrument_names=sorted(detected_instruments)))
        raw_events.append(RawNoteEvent(time=t + duration, action="up", note=note_value, velocity=0, instrument_names=sorted(detected_instruments)))
        t += duration

    return raw_events, t, 1, detected_instruments


def _parse_smm_raw(
    file_path: str, selected_instruments: Set[str]
) -> Tuple[List[RawNoteEvent], float, int, Set[str]]:
    text = Path(file_path).read_text(encoding="utf-8-sig", errors="ignore").strip()
    raw_events: List[RawNoteEvent] = []
    detected_instruments: Set[str] = set()

    bpm = 120.0

    def include_instrument(inst_name: str) -> bool:
        name = (inst_name or "").strip().lower()
        if name:
            detected_instruments.add(name)
        if not selected_instruments:
            return True
        return bool(name and name in selected_instruments)

    if text.startswith("{") or text.startswith("["):
        data = json.loads(text)
        if isinstance(data, dict):
            bpm = float(data.get("bpm", 120.0))
            notes = data.get("notes", [])
        elif isinstance(data, list):
            notes = data
        else:
            raise ValueError("Invalid SMM JSON format")

        sec_per_beat = 60.0 / bpm
        for item in notes:
            if not isinstance(item, dict):
                continue
            inst = str(item.get("instrument", "")).lower()
            if not include_instrument(inst):
                continue

            if "time" in item:
                start = float(item.get("time", 0.0))
            else:
                start = float(item.get("beat", 0.0)) * sec_per_beat

            if "duration" in item:
                duration = float(item.get("duration", 0.25))
            else:
                duration = float(item.get("length_beats", 0.5)) * sec_per_beat

            note_value = int(item.get("note", 60))
            velocity = int(item.get("velocity", 80))
            channel = int(item.get("channel", 0))

            raw_events.append(RawNoteEvent(time=start, action="down", note=note_value, velocity=velocity, channel=channel, instrument_names=[inst] if inst else []))
            raw_events.append(RawNoteEvent(time=start + duration, action="up", note=note_value, velocity=0, channel=channel, instrument_names=[inst] if inst else []))

        duration_seconds = max((e.time for e in raw_events), default=0.0)
        return raw_events, duration_seconds, 1, detected_instruments

    for line in text.splitlines():
        row = line.strip()
        if not row or row.startswith("#"):
            continue
        parts = [x.strip() for x in row.split(",")]
        if len(parts) < 3:
            continue

        start = float(parts[0])
        note_value = int(parts[1])
        duration = float(parts[2])
        inst = parts[3].lower() if len(parts) > 3 else ""

        if not include_instrument(inst):
            continue

        raw_events.append(RawNoteEvent(time=start, action="down", note=note_value, instrument_names=[inst] if inst else []))
        raw_events.append(RawNoteEvent(time=start + duration, action="up", note=note_value, velocity=0, instrument_names=[inst] if inst else []))

    duration_seconds = max((e.time for e in raw_events), default=0.0)
    return raw_events, duration_seconds, 1, detected_instruments


def parse_score_file(
    file_path: str,
    profile: str = "sky",
    transpose: int = 0,
    instruments: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Parse supported score files into normalized key events."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"Input file not found: {file_path}")

    ext = Path(file_path).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            "Unsupported input format. "
            "Use one of: .mid .midi .xml .musicxml .mxl .abc .smm .smmjson"
        )

    mapping = get_mapping(profile=profile, transpose=transpose)
    selected_instruments = _normalize_instruments(instruments)

    if ext in {".mid", ".midi"}:
        raw_events, duration_seconds, track_count, ticks_per_beat, detected = _parse_midi_raw(file_path, selected_instruments)
        result = _finalize_result(file_path, profile, transpose, track_count, duration_seconds, raw_events, selected_instruments, detected, mapping)
        result["ticks_per_beat"] = ticks_per_beat
        result["source_format"] = "midi"
        return result

    if ext in {".xml", ".musicxml", ".mxl"}:
        raw_events, duration_seconds, track_count, detected = _parse_musicxml_raw(file_path, selected_instruments)
        result = _finalize_result(file_path, profile, transpose, track_count, duration_seconds, raw_events, selected_instruments, detected, mapping)
        result["source_format"] = "musicxml"
        return result

    if ext == ".abc":
        raw_events, duration_seconds, track_count, detected = _parse_abc_raw(file_path, selected_instruments)
        result = _finalize_result(file_path, profile, transpose, track_count, duration_seconds, raw_events, selected_instruments, detected, mapping)
        result["source_format"] = "abc"
        return result

    raw_events, duration_seconds, track_count, detected = _parse_smm_raw(file_path, selected_instruments)
    result = _finalize_result(file_path, profile, transpose, track_count, duration_seconds, raw_events, selected_instruments, detected, mapping)
    result["source_format"] = "smm"
    return result


# Backward compatible alias
parse_midi_file = parse_score_file
