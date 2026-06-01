This project converts selected scenarios from an existing Unity game into a Ren'Py game.

## Project Layout

- `assets/` contains raw Unity assets from the original game.
- `export/` contains generated intermediate assets and JSON. Treat it as output, not source.
- `export.py` is the top-level export command. It should stay thin and delegate implementation to `exporter/`.
- `exporter/` contains the Unity asset extraction code.
- `main.py` converts exported JSON into Ren'Py scripts and copies exported assets into the Ren'Py project.
- `renpy_converter/` contains the JSON-to-Ren'Py conversion and asset-copying code used by `main.py`.
- `Escalation/` is the Ren'Py game directory.

## Workflow

1. Run `uv run python export.py` to extract needed assets from `assets/` into `export/`.
2. Run `uv run python main.py` to generate Ren'Py scripts and copy required assets into `Escalation/game/`.

## Export Conventions

- Scenario JSON is written under `export/json/`.
- Images are written under `export/images/`, including composed stand sprites in `export/images/sprites/`.
- Audio is written under `export/audio/`, split into `music/`, `sound/`, and `voice/`.
- Stand sprites may need to be composed from multiple Unity textures, typically a base body image plus a facial expression image.
- Missing voice assets are expected for some references and should be skipped without failing the export.

## Engineering Notes

- Prefer extending the existing `exporter/` modules over adding more logic to `export.py`.
- Use structured asset extraction via UnityPy rather than ad hoc binary parsing.
- Generated files in `export/` and copied Ren'Py assets can be large; avoid committing or deleting them unless explicitly requested.
- Keep changes scoped to the conversion pipeline unless the user asks for Ren'Py game logic changes.
- Generated Ren'Py scene scripts are written under `Escalation/game/scenes/`; update the generator instead of editing those scene files manually.

## Renpy

- After making changes to Renpy scripts, check your work with `renpy --compile --compile-python Escalation quit`. 
