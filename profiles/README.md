# Keyboard Mapping Profiles

Place one JSON file per game/profile in this folder.

## Minimal format

{
  "name": "mygame",
  "description": "optional",
  "mapping": {
    "60": "a",
    "61": "s"
  }
}

- `mapping` keys are MIDI note numbers (as strings in JSON).
- `mapping` values are keyboard keys used by `pyautogui`.
- Use CLI `--profile <name>` where `<name>` is the file name without `.json`.

Examples included:
- `legacy.json`
- `sky.json`
