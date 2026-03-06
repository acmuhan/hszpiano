# Supported Input Formats

The tool now accepts:

- MIDI: `.mid`, `.midi`
- MusicXML: `.xml`, `.musicxml`, `.mxl`
- ABC notation: `.abc`
- SMM custom score: `.smm`, `.smmjson`

## SMM JSON format

```json
{
  "bpm": 120,
  "notes": [
    {"beat": 0, "length_beats": 0.5, "note": 60, "velocity": 90, "instrument": "harp"},
    {"time": 1.2, "duration": 0.3, "note": 64, "instrument": "flute"}
  ]
}
```

Fields per note:
- `note` (int, required): MIDI note number
- `time` (seconds) OR `beat` (beats)
- `duration` (seconds) OR `length_beats` (beats)
- `velocity` (optional, default 80)
- `channel` (optional, default 0)
- `instrument` (optional, for filter: `harp/guitar/flute`)

## SMM text format

Each non-comment line:

```text
time,note,duration,instrument
```

Example:

```text
# t,note,dur,inst
0.0,60,0.4,harp
0.4,64,0.4,flute
```
