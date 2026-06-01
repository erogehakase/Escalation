from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

from renpy_converter.scenario_parser import (
    collect_event_scenario_filenames,
    collect_main_scenario_filenames,
    collect_scenario_filenames,
    collect_speaker_names,
    parse_characters_json,
    parse_scenario,
)
from renpy_converter.renpy_writer import (
    build_character_map,
)
from renpy_converter.translation import generate_translations, options_from_env
from renpy_converter.models import Scenario

DEFAULT_JSON_DIR = Path("export/json")
DEFAULT_CHARACTERS_JSON = Path("export/metadata/characters.json")
DEFAULT_GAME_DIR = Path("Escalation/game")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate Ren'Py translations from exported scenario JSON."
    )
    parser.add_argument(
        "--json-dir",
        default=str(DEFAULT_JSON_DIR),
        help=f"Directory containing exported scenario JSON. Default: {DEFAULT_JSON_DIR}",
    )
    parser.add_argument(
        "--characters-json",
        default=str(DEFAULT_CHARACTERS_JSON),
        help=f"Path to characters.json. Default: {DEFAULT_CHARACTERS_JSON}",
    )
    parser.add_argument(
        "--game-dir",
        default=str(DEFAULT_GAME_DIR),
        help=f"Ren'Py game directory. Default: {DEFAULT_GAME_DIR}",
    )
    parser.add_argument(
        "--translation-provider",
        choices=("ollama", "openrouter"),
        default=None,
        help=(
            "Translation backend to use. Defaults to TRANSLATION_PROVIDER, then ollama."
        ),
    )
    parser.add_argument(
        "--translation-languages",
        default="english,schinese",
        help="Comma-separated Ren'Py language ids to translate. Default: english,schinese",
    )
    parser.add_argument(
        "--translation-model",
        default=None,
        help=(
            "Model name for translation. Can also be supplied with "
            "TRANSLATION_MODEL, OLLAMA_MODEL, or OPENROUTER_MODEL."
        ),
    )
    parser.add_argument(
        "--ollama-model",
        dest="ollama_model",
        default=None,
        help="Legacy alias for --translation-model.",
    )
    parser.add_argument(
        "--openrouter-model",
        dest="openrouter_model",
        default=None,
        help="Model name when using OpenRouter.",
    )
    parser.add_argument(
        "--translation-character-id",
        type=int,
        default=None,
        help=(
            "Only translate dialogue from this character's adv_char scenarios. "
            "Interface strings and character names are always translated fully."
        ),
    )
    parser.add_argument(
        "--translation-batch-size",
        type=int,
        default=12,
        help="Maximum number of entries sent in a single translation request.",
    )
    parser.add_argument(
        "--translation-parallel-batches",
        type=int,
        default=None,
        help=(
            "Maximum simultaneous translation requests. Defaults to "
            "TRANSLATION_PARALLEL_BATCHES, then OLLAMA_NUM_PARALLEL, then 1."
        ),
    )
    return parser.parse_args()


def _parse_languages(value: str) -> tuple[str, ...]:
    languages = tuple(part.strip() for part in value.split(",") if part.strip())
    if not languages:
        raise ValueError("At least one translation language is required")
    return languages


def main() -> None:
    args = _parse_args()

    json_dir = Path(args.json_dir)
    characters_json = Path(args.characters_json)
    game_dir = Path(args.game_dir)
    project_dir = game_dir.parent

    if not characters_json.is_file():
        print(
            f"Error: {characters_json} not found. Run export.py first.", file=sys.stderr
        )
        sys.exit(1)

    characters = parse_characters_json(characters_json)
    print(f"Loaded {len(characters)} characters")

    if args.translation_character_id is not None:
        character_ids = {character.id for character in characters}
        if args.translation_character_id not in character_ids:
            print(
                f"Error: character id {args.translation_character_id} was not found.",
                file=sys.stderr,
            )
            sys.exit(1)

    scenario_filenames = collect_scenario_filenames(characters)
    main_filenames = collect_main_scenario_filenames(json_dir)
    event_filenames = collect_event_scenario_filenames(json_dir)
    scenario_filenames |= main_filenames
    scenario_filenames |= event_filenames
    print(f"Found {len(scenario_filenames)} scenario files to process")

    scenarios: list[Scenario] = []
    missing_files: list[str] = []
    for filename in sorted(scenario_filenames):
        json_path = json_dir / filename
        if not json_path.is_file():
            missing_files.append(filename)
            continue
        try:
            scenario = parse_scenario(json_path)
            scenarios.append(scenario)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"Error parsing {filename}: {exc}", file=sys.stderr)
            missing_files.append(filename)

    if missing_files:
        print(f"Missing or failed: {len(missing_files)} files")
        for f in missing_files[:10]:
            print(f"  - {f}")
        if len(missing_files) > 10:
            print(f"  ... and {len(missing_files) - 10} more")

    print(f"Successfully parsed {len(scenarios)} scenarios")

    speaker_names = collect_speaker_names(scenarios)
    print(f"Found {len(speaker_names)} unique speaker names")

    char_map = build_character_map(characters, speaker_names)

    if args.translation_batch_size < 1:
        print("Error: --translation-batch-size must be at least 1.", file=sys.stderr)
        sys.exit(1)
    if (
        args.translation_parallel_batches is not None
        and args.translation_parallel_batches < 1
    ):
        print(
            "Error: --translation-parallel-batches must be at least 1.",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        translation_options = options_from_env(
            languages=_parse_languages(args.translation_languages),
            provider=args.translation_provider,
            translation_model=args.translation_model,
            ollama_model=args.ollama_model,
            openrouter_model=args.openrouter_model,
            dialogue_character_id=args.translation_character_id,
            batch_size=args.translation_batch_size,
            parallel_batches=args.translation_parallel_batches,
        )
        translation_usage = generate_translations(
            project_dir=project_dir,
            game_dir=game_dir,
            char_map=char_map,
            scenarios=scenarios,
            options=translation_options,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(
            f"Error generating translations: {exc}\n{traceback.format_exc()}",
            file=sys.stderr,
        )
        sys.exit(1)

    print("Done.")
    print(
        "Total tokens used: "
        f"{translation_usage.total_tokens} "
        f"(prompt: {translation_usage.prompt_tokens}, "
        f"completion: {translation_usage.completion_tokens})"
    )


if __name__ == "__main__":
    main()
