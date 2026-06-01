from __future__ import annotations

import json
import pprint
import re
from pathlib import Path
from typing import Any

from .models import CharacterInfo, Scenario


EVENTS_JSON = Path("export/metadata/events.json")
GAME_IMAGES = Path("Escalation/game/images")
SCENARIO_EVENT_PREVIEW_INDICES = {4, 5}
SKIPPED_EVENT_IMAGE_REFS = {"83438378_8D9589E696CA"}
ADV_CHAR_RE = re.compile(r"^adv_char_(\d+)_(\d+)$")
ADV_MAIN_RE = re.compile(r"^adv_main_(\d+)_(\d+)$")
ADV_EVENT_RE = re.compile(r"^adv_event_(\d+)_(\d+)$")


def _image_exists(image_path: str) -> bool:
    return (GAME_IMAGES / image_path).is_file()


def _fullbody_image_path(ref: str) -> str:
    return f"fullbody/{ref}.png"


def _event_image_path(ref: str) -> str:
    return f"event/{ref}.png"


def _sprite_image_path(ref: str) -> str:
    return f"sprites/{ref}.png"


def _episode_character_icon_path(asset_id: str) -> str:
    return f"episode_icons/episode_character_{asset_id}.png"


def _episode_event_icon_path(icon_id: str) -> str:
    return f"episode_icons/episode_event_{icon_id}.png"


def _character_entry(character: CharacterInfo) -> dict[str, Any]:
    name = (
        " / ".join(character.character_names)
        if character.character_names
        else f"Character {character.id}"
    )
    fullbody_images = [
        path
        for ref in character.profile_stand_refs
        if _image_exists(path := _fullbody_image_path(ref))
    ]

    costume_groups: dict[str, list[str]] = {}
    for ref in character.own_stand_refs:
        parts = ref.split("_")
        if len(parts) != 4:
            continue
        image_path = _sprite_image_path(ref)
        if _image_exists(image_path):
            costume_groups.setdefault(parts[2], []).append(image_path)

    halfbody_groups = []
    for costume_id in sorted(costume_groups):
        variants = costume_groups[costume_id]
        halfbody_groups.append([variants[0], variants])

    icon = _episode_character_icon_path(character.asset_id)
    image = icon if _image_exists(icon) else None
    if image is None and fullbody_images:
        image = fullbody_images[0]

    return {
        "id": character.id,
        "name": name,
        "image": image,
        "fullbody_images": fullbody_images,
        "halfbody_groups": halfbody_groups,
    }


def _load_events_metadata(path: Path = EVENTS_JSON) -> dict[int, dict[str, Any]]:
    if not path.is_file():
        return {}

    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    events = {}
    for event in data.get("events", []):
        try:
            event_id = int(event["id"])
        except (KeyError, TypeError, ValueError):
            continue
        events[event_id] = event
    return events


def _event_entry(event_id: int, event_metadata: dict[int, dict[str, Any]]) -> dict[str, Any]:
    metadata = event_metadata.get(event_id, {})
    title = ""
    if metadata.get("title") and metadata.get("title_episode") == 0:
        title = str(metadata["title"])

    icon = None
    if metadata.get("has_icon", False):
        icon_id = str(metadata.get("icon_id") or f"{event_id:03d}")
        icon_path = _episode_event_icon_path(icon_id)
        if _image_exists(icon_path):
            icon = icon_path

    return {
        "id": event_id,
        "title": title,
        "icon": icon,
    }


def _scenario_event_images(scenarios: list[Scenario]) -> dict[str, dict[str, list[str]]]:
    result: dict[str, dict[str, list[str]]] = {}
    for scenario in scenarios:
        match = ADV_CHAR_RE.match(scenario.filename)
        if not match:
            continue

        character_id = match.group(1)
        scenario_index = int(match.group(2))
        if scenario_index not in SCENARIO_EVENT_PREVIEW_INDICES:
            continue

        images = []
        for ref in scenario.event_images:
            if ref in SKIPPED_EVENT_IMAGE_REFS:
                continue
            image_path = _event_image_path(ref)
            if _image_exists(image_path):
                images.append(image_path)

        if images:
            result.setdefault(character_id, {})[str(scenario_index)] = images
    return result


def _scenario_lists(
    scenarios: list[Scenario],
) -> tuple[dict[str, list[int]], dict[str, list[int]], dict[str, list[int]]]:
    character_scenarios: dict[str, list[int]] = {}
    main_story: dict[str, list[int]] = {}
    event_story: dict[str, list[int]] = {}

    for scenario in scenarios:
        if match := ADV_CHAR_RE.match(scenario.filename):
            character_scenarios.setdefault(match.group(1), []).append(
                int(match.group(2))
            )
            continue
        if match := ADV_MAIN_RE.match(scenario.filename):
            main_story.setdefault(match.group(1), []).append(int(match.group(2)))
            continue
        if match := ADV_EVENT_RE.match(scenario.filename):
            event_story.setdefault(match.group(1), []).append(int(match.group(2)))

    for values in character_scenarios.values():
        values.sort()
    for values in main_story.values():
        values.sort()
    for values in event_story.values():
        values.sort()

    return character_scenarios, main_story, event_story


def build_menu_manifest(
    scenarios: list[Scenario],
    characters: list[CharacterInfo],
    event_ids: list[int],
) -> dict[str, Any]:
    event_metadata = _load_events_metadata()
    character_scenarios, main_story, event_story = _scenario_lists(scenarios)
    return {
        "characters": [_character_entry(character) for character in characters],
        "events": [
            _event_entry(event_id, event_metadata)
            for event_id in sorted(set(event_ids))
        ],
        "character_scenarios": character_scenarios,
        "main_story": main_story,
        "event_story": event_story,
        "scenario_event_images": _scenario_event_images(scenarios),
    }


def write_menu_manifest(
    scenarios: list[Scenario],
    characters: list[CharacterInfo],
    event_ids: list[int],
    output_path: Path,
) -> Path:
    manifest = build_menu_manifest(scenarios, characters, event_ids)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    return output_path


def write_menu_manifest_rpy(
    scenarios: list[Scenario],
    characters: list[CharacterInfo],
    event_ids: list[int],
    output_path: Path,
) -> Path:
    manifest = build_menu_manifest(scenarios, characters, event_ids)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_literal = pprint.pformat(manifest, sort_dicts=True, width=120)
    indented_manifest = manifest_literal.replace("\n", "\n    ")
    with output_path.open("w", encoding="utf-8") as f:
        f.write("# Generated by main.py. Do not edit manually.\n")
        f.write("init -20 python:\n")
        f.write("    generated_menu_manifest = ")
        f.write(indented_manifest)
        f.write("\n")
    return output_path
