# Escalation Ren'Py Converter

This repository converts selected scenarios and assets from the original Unity
game into a playable Ren'Py project under `Escalation/`.

## Requirements

- Python 3.13, managed through `uv`.
- Ren'Py available as `renpy` on `PATH`, or set `RENPY_COMMAND` when translating
  or compiling.
- Raw Unity AssetBundles from the original game.
- Optional: a local HTTP/HTTPS proxy on `127.0.0.1:8118` for downloading missing
  production voice bundles.

Install Python dependencies with:

```sh
uv sync
```

## Asset Layout

Put raw Unity AssetBundles in `assets/`. The exporter expects each bundle to be
in the extracted bundle shape:

```text
assets/
  bundle_scenarioscript_char_80/
    __data
  bundle_bgimage_some_background/
    __data
  bundle_standimage_some_stand/
    __data
```

The exact bundle names matter. The exporter scans `assets/` for bundle
directories such as:

- `bundle_scenarioscript_*` for story JSON.
- `bundle_names_name_*` and character-related bundles for metadata.
- `bundle_bgimage_*`, `bundle_eventimage_*`, `bundle_standimage_*`, and
  `bundle_standimages_stand_*` for images.
- `bundle_music_*` and `bundle_sound_*` for non-voice audio.

Generated output is written to `export/`; treat that directory as build output.
Running the converter copies the needed generated files into `Escalation/game/`.

## Export Assets

Run the exporter from the repository root:

```sh
uv run python export.py
```

This extracts:

- scenario JSON to `export/json/`
- character and event metadata to `export/metadata/`
- images to `export/images/`
- audio to `export/audio/music/`, `export/audio/sound/`, and
  `export/audio/voice/`

Some missing voice references are expected and are skipped. Other failures are
printed at the end of the export and cause the command to exit non-zero.

Voice bundle downloads use up to 6 workers by default. To lower or raise that
number, set:

```sh
RENPY_EXPORT_DOWNLOAD_WORKERS=2 uv run python export.py
```

The maximum is 16.

## Voice Download Proxy

When a referenced voice bundle is not already present under `assets/`, the
exporter tries to download it from the production CDN. Those downloads are sent
through this proxy URL:

```text
http://127.0.0.1:8118
```

Before running `export.py`, start a local HTTP/HTTPS proxy on that address. The
proxy must support HTTPS `CONNECT` requests. For example, you can run Privoxy,
mitmproxy, or another local forwarding proxy on port `8118`.

If your upstream access is through a SOCKS proxy, put an HTTP proxy in front of
it. With Privoxy, configure a forward rule such as:

```text
forward-socks5t / 127.0.0.1:9050 .
listen-address 127.0.0.1:8118
```

Then start Privoxy and run:

```sh
uv run python export.py
```

Downloaded bundles are saved as `assets/<bundle_name>/__data`, so later exports
reuse the local copy.

## Generate the Ren'Py Project Files

After exporting assets, generate Ren'Py scripts and copy assets with:

```sh
uv run python main.py
```

This writes generated scene scripts to `Escalation/game/scenes/`, writes
character definitions to `Escalation/game/characters.rpy`, and copies referenced
images, audio, and metadata into `Escalation/game/`.

Do not manually edit generated files under `Escalation/game/scenes/`; update the
converter code and rerun `main.py`.

## Translate

Translations are generated with `translate.py`. Run `export.py` and `main.py`
first so the source JSON and Ren'Py scene files exist.

The default target languages are `english,schinese`. Supported language ids are:

- `english`
- `schinese`

### Ollama

Ollama is the default provider. Start Ollama locally, make sure the model is
available, then run:

```sh
uv run python translate.py --translation-model <ollama-model>
```

Equivalent environment variables are also supported:

```sh
OLLAMA_MODEL=<ollama-model> uv run python translate.py
```

By default, Ollama is called at `http://127.0.0.1:11434`. Override it with
`OLLAMA_URL` if needed.

### OpenRouter

To use OpenRouter, provide an API key through `OPENROUTER_API_KEY` or write it
to `keys/openrouter_api_key`, then run:

```sh
uv run python translate.py \
  --translation-provider openrouter \
  --openrouter-model <provider/model>
```

You can also use:

```sh
TRANSLATION_PROVIDER=openrouter \
OPENROUTER_MODEL=<provider/model> \
uv run python translate.py
```

### Translation Scope and Performance

Translate specific languages with:

```sh
uv run python translate.py --translation-languages english
```

To translate only one character's dialogue scenarios while still translating UI
strings and names, use:

```sh
uv run python translate.py --translation-character-id 80 --translation-model <model>
```

Batch size and concurrency can be tuned with:

```sh
uv run python translate.py \
  --translation-model <model> \
  --translation-batch-size 12 \
  --translation-parallel-batches 2
```

Translation cache files are written under `translations/cache/`. Delete cache
files when you want translations regenerated.

### Translation Overrides

Manual overrides live in `translations/overrides/english.json` and
`translations/overrides/schinese.json`. Use them to pin translations that should
not be left to the translation backend.

Override sections are:

- `names`: character and speaker display names.
- `terms`: glossary entries passed into dialogue translation.
- `dialogue`: exact source dialogue strings.
- `strings`: Ren'Py UI strings.

Overrides are applied before cached or newly generated translations.

## Verify

After changing converter code or generated Ren'Py scripts, compile the Ren'Py
project:

```sh
renpy --compile --compile-python Escalation quit
```

If Ren'Py is not on `PATH`, either set `RENPY_COMMAND` for translation-related
commands or run the same compile command with your local Ren'Py executable.
