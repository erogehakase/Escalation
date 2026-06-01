from __future__ import annotations

import sys
from pathlib import Path

import re

from renpy_converter.asset_copier import collect_and_copy_assets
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
    clean_generated_scene_dir,
    write_all_lazy_scenes,
    write_characters_rpy_from_map,
)
from renpy_converter.menu_manifest import write_menu_manifest, write_menu_manifest_rpy
from renpy_converter.models import Scenario

JSON_DIR = Path("export/json")
CHARACTERS_JSON = Path("export/metadata/characters.json")
GAME_DIR = Path("Escalation/game")


def main() -> None:
    if not CHARACTERS_JSON.is_file():
        print(
            f"Error: {CHARACTERS_JSON} not found. Run export.py first.", file=sys.stderr
        )
        sys.exit(1)

    characters = parse_characters_json(CHARACTERS_JSON)
    print(f"Loaded {len(characters)} characters")

    scenario_filenames = collect_scenario_filenames(characters)
    print(f"Found {len(scenario_filenames)} character scenario files")

    main_filenames = collect_main_scenario_filenames(JSON_DIR)
    scenario_filenames |= main_filenames
    print(
        f"Found {len(main_filenames)} main story files ({len(scenario_filenames)} total)"
    )

    event_filenames = collect_event_scenario_filenames(JSON_DIR)
    scenario_filenames |= event_filenames
    print(
        f"Found {len(event_filenames)} event story files ({len(scenario_filenames)} total)"
    )

    event_ids = sorted(
        int(m.group(1))
        for fn in event_filenames
        if (m := re.match(r"adv_event_(\d+)_\d+\.json", fn))
    )

    scenarios: list[Scenario] = []
    missing_files: list[str] = []
    for filename in sorted(scenario_filenames):
        json_path = JSON_DIR / filename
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

    GAME_DIR.mkdir(parents=True, exist_ok=True)
    characters_rpy = GAME_DIR / "characters.rpy"
    write_characters_rpy_from_map(char_map, characters_rpy)
    print(f"Wrote {characters_rpy}")

    print("Copying assets...")
    asset_result = collect_and_copy_assets(scenarios, characters, event_ids)

    menu_manifest_path = GAME_DIR / "metadata" / "menu_manifest.json"
    write_menu_manifest(scenarios, characters, event_ids, menu_manifest_path)
    print(f"Wrote {menu_manifest_path}")

    menu_manifest_rpy_path = GAME_DIR / "menu_manifest_data.rpy"
    write_menu_manifest_rpy(scenarios, characters, event_ids, menu_manifest_rpy_path)
    print(f"Wrote {menu_manifest_rpy_path}")

    scenes_dir = GAME_DIR / "scenes"
    clean_generated_scene_dir(scenes_dir)
    print(f"Cleaned generated scene scripts from {scenes_dir}")

    lazy_scenes_dir = GAME_DIR / "metadata" / "lazy_scenes" / "base"
    scene_paths = write_all_lazy_scenes(
        scenarios,
        char_map,
        lazy_scenes_dir,
        missing_assets=asset_result.missing_by_category,
    )
    print(f"Wrote {len(scene_paths)} lazy scene bodies to {lazy_scenes_dir}")

    print("Done.")


if __name__ == "__main__":
    main()
