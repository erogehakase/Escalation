import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import UnityPy

from exporter.common import (
    ASSET_ROOT,
    JSON_OUTPUT_ROOT,
    METADATA_OUTPUT_ROOT,
    NAME_IMAGE_OUTPUT_ROOT,
    sort_key,
)


CHARACTER_SCENARIO_RE = re.compile(r"^adv_char_(\d+)_(\d+)\.json$")
STAND_ID_RE = re.compile(r"^stand_(\d+)_")
CHARACTER_ID_BUNDLE_RE = re.compile(r"_(\d{5})(?:_|$)")

CHARACTER_ASSET_BUNDLES = {
    "audio_clip": "bundle_audioclipsprefab_unit_{id5}",
    "battle_icon": "bundle_battle_character_icon_character_{id5}",
    "episode_icon": "bundle_episodeicons_episode_character_{id5}",
    "equip_icon": "bundle_equipcharactericon_charactericon_{id5}",
    "home_thumbnail": "bundle_home2charathumbnails_{id5}",
    "mini_icon": "bundle_miniicons_character_mini_{id5}",
    "nameplate": "bundle_names_name_{id5}",
    "profile_stand": "bundle_profileimages_stand_{id5}",
    "scenario": "bundle_scenarioscript_char_{id}",
    "status_base": "bundle_statusbase_status_character_{id5}",
    "unit": "bundle_unit_{id5}_bc",
}


@dataclass
class CharacterMetadataExportSummary:
    characters_found: int = 0
    name_images_exported: int = 0
    name_images_skipped_existing: int = 0
    missing_name_bundles: int = 0
    metadata_files_written: int = 0
    failures: list[str] = field(default_factory=list)


def get_character_ids_from_assets() -> set[int]:
    ids: set[int] = set()
    for root in ASSET_ROOT.glob("bundle_names_name_*"):
        match = CHARACTER_ID_BUNDLE_RE.search(root.name)
        if match:
            ids.add(int(match.group(1)))

    for root in ASSET_ROOT.glob("bundle_scenarioscript_char_*"):
        suffix = root.name.removeprefix("bundle_scenarioscript_char_")
        if suffix.isdigit():
            ids.add(int(suffix))

    return ids


def get_character_scenario_files() -> dict[int, list[Path]]:
    scenario_files: dict[int, list[Path]] = {}
    if not JSON_OUTPUT_ROOT.exists():
        return scenario_files

    for path in JSON_OUTPUT_ROOT.glob("adv_char_*.json"):
        match = CHARACTER_SCENARIO_RE.fullmatch(path.name)
        if not match:
            continue
        scenario_files.setdefault(int(match.group(1)), []).append(path)

    for paths in scenario_files.values():
        paths.sort(key=sort_key)
    return scenario_files


def get_method_name(method: dict[str, Any]) -> str | None:
    return method.get("Method") or method.get("method") or method.get("Name")


def get_stand_owner_id(stand_ref: str) -> int | None:
    match = STAND_ID_RE.match(stand_ref)
    if not match:
        return None
    return int(match.group(1))


def infer_names_and_sprites_from_scenarios(
    character_id: int,
    scenario_files: list[Path],
) -> dict[str, Any]:
    character_names: Counter[str] = Counter()
    stand_refs: set[str] = set()
    own_stand_refs: set[str] = set()

    for path in scenario_files:
        try:
            with path.open(encoding="utf-8") as input_file:
                data = json.load(input_file)
        except Exception:
            continue

        for stand_ref in data.get("StandImages", []):
            if isinstance(stand_ref, str):
                stand_refs.add(stand_ref)
                if get_stand_owner_id(stand_ref) == character_id:
                    own_stand_refs.add(stand_ref)

        for method in data.get("Methods", []):
            if not isinstance(method, dict):
                continue

            method_name = get_method_name(method)
            if method_name == "ShowStand":
                stand_ref = method.get("StandImage")
                group_id = method.get("GroupId")
                if isinstance(stand_ref, str):
                    stand_refs.add(stand_ref)
                if (
                    isinstance(group_id, str)
                    and group_id
                    and isinstance(stand_ref, str)
                    and get_stand_owner_id(stand_ref) == character_id
                ):
                    character_names[group_id] += 1
                    own_stand_refs.add(stand_ref)

    return {
        "character_names": [name for name, _ in character_names.most_common()],
        "stand_refs": sorted(stand_refs, key=sort_key),
        "own_stand_refs": sorted(own_stand_refs, key=sort_key),
    }


def get_existing_bundle_name(pattern: str, character_id: int) -> str | None:
    bundle_name = pattern.format(id=character_id, id5=f"{character_id:05d}")
    if (ASSET_ROOT / bundle_name).is_dir():
        return bundle_name
    return None


def get_character_asset_bundles(character_id: int) -> dict[str, str]:
    bundles: dict[str, str] = {}
    for key, pattern in CHARACTER_ASSET_BUNDLES.items():
        bundle_name = get_existing_bundle_name(pattern, character_id)
        if bundle_name is not None:
            bundles[key] = bundle_name
    return bundles


def get_texture_names(bundle_name: str) -> list[str]:
    root = ASSET_ROOT / bundle_name
    names: set[str] = set()
    for path in sorted(root.rglob("__data"), key=sort_key):
        env = UnityPy.load(str(path))
        for obj in env.objects:
            if obj.type.name != "Texture2D":
                continue
            name = obj.peek_name()
            if name is not None:
                names.add(name)
    return sorted(names, key=sort_key)


def export_nameplate_image(character_id: int, summary: CharacterMetadataExportSummary) -> str | None:
    id5 = f"{character_id:05d}"
    bundle_name = f"bundle_names_name_{id5}"
    root = ASSET_ROOT / bundle_name
    if not root.is_dir():
        summary.missing_name_bundles += 1
        return None

    output_path = NAME_IMAGE_OUTPUT_ROOT / f"name_{id5}.png"
    if output_path.exists():
        summary.name_images_skipped_existing += 1
        return str(output_path)

    for path in sorted(root.rglob("__data"), key=sort_key):
        try:
            env = UnityPy.load(str(path))
        except Exception as exc:
            summary.failures.append(f"{path}: failed to load nameplate bundle: {exc}")
            continue

        for obj in env.objects:
            if obj.type.name != "Texture2D" or obj.peek_name() != f"name_{id5}":
                continue
            try:
                obj.read().image.save(output_path)
            except Exception as exc:
                summary.failures.append(f"{path}: failed to export nameplate {id5}: {exc}")
                return None
            summary.name_images_exported += 1
            return str(output_path)

    summary.failures.append(f"{bundle_name}: no Texture2D named name_{id5} found")
    return None


def build_character_metadata(character_id: int, scenario_files: list[Path]) -> dict[str, Any]:
    asset_bundles = get_character_asset_bundles(character_id)
    texture_assets: dict[str, list[str]] = {}
    for key in ("profile_stand", "nameplate"):
        bundle_name = asset_bundles.get(key)
        if bundle_name is None:
            continue
        texture_assets[key] = get_texture_names(bundle_name)

    return {
        "id": character_id,
        "asset_id": f"{character_id:05d}",
        "asset_bundles": asset_bundles,
        "texture_assets": texture_assets,
        "scenario_files": [path.name for path in scenario_files],
        "inferred_from_scenarios": infer_names_and_sprites_from_scenarios(
            character_id,
            scenario_files,
        ),
    }


def export_character_metadata() -> CharacterMetadataExportSummary:
    METADATA_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    NAME_IMAGE_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = CharacterMetadataExportSummary()

    scenario_files = get_character_scenario_files()
    character_ids = get_character_ids_from_assets() | set(scenario_files)
    summary.characters_found = len(character_ids)

    characters: list[dict[str, Any]] = []
    for character_id in sorted(character_ids):
        metadata = build_character_metadata(character_id, scenario_files.get(character_id, []))
        metadata["nameplate_image"] = export_nameplate_image(character_id, summary)
        characters.append(metadata)

    output = {
        "notes": [
            "No textual character master table was found in the local raw Unity assets.",
            "Nameplate images are exported from bundle_names_name_<id>.",
            "Text names are inferred only from ShowStand GroupId values attached to that character's own stand images.",
        ],
        "characters": characters,
    }
    output_path = METADATA_OUTPUT_ROOT / "characters.json"
    with output_path.open("w", encoding="utf-8") as output_file:
        json.dump(output, output_file, indent=4, ensure_ascii=False)
        output_file.write("\n")
    summary.metadata_files_written += 1
    return summary
