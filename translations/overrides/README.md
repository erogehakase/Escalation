# Translation Overrides

Edit `english.json` or `schinese.json` to pin translations that should not be
left to the local LLM.

- `names`: character and speaker display names.
- `terms`: source terms that should be passed to dialogue translation as glossary entries.
- `dialogue`: full source dialogue strings.
- `strings`: Ren'Py UI strings.

Overrides are applied before cached translations from the selected backend.

Automatic translation cache files are written under `translations/cache/`.
They are safe to delete if you want to force translations to be requested again.
Dialogue cache files are grouped by scenario, for example
`translations/cache/schinese/dialogue/scenes/adv/char/80_0.json`.
