from __future__ import annotations

import json
from pathlib import Path

from .models import CharacterInfo, Scenario, ScenarioMethod


UNUSED_TMP_SPRITE_TAG = "<sprite=0>"


def _clean_message_text(value: str) -> str:
    return value.replace(UNUSED_TMP_SPRITE_TAG, "")


def parse_scenario(json_path: Path) -> Scenario:
    with json_path.open(encoding="utf-8") as f:
        data = json.load(f)

    methods: list[ScenarioMethod] = []
    for m in data.get("Methods", []):
        method_name = m.get("Method") or m.get("method") or ""
        params = {k: str(v) for k, v in m.items() if k not in ("Method", "method")}
        if method_name == "ShowMessage" and "Message" in params:
            params["Message"] = _clean_message_text(params["Message"])
        methods.append(ScenarioMethod(method=method_name, params=params))

    return Scenario(
        filename=data.get("FileName", json_path.stem),
        event_images=data.get("EventImages", []) or [],
        stand_images=data.get("StandImages", []) or [],
        stand_full_images=data.get("StandFullImages", []) or [],
        back_images=data.get("BackImages", []) or [],
        musics=data.get("Musics", []) or [],
        sounds=data.get("Sounds", []) or [],
        voices=data.get("Voices", []) or [],
        methods=methods,
    )


def parse_characters_json(path: Path) -> list[CharacterInfo]:
    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    result: list[CharacterInfo] = []
    for c in data.get("characters", []):
        inferred = c.get("inferred_from_scenarios", {})
        texture_assets = c.get("texture_assets", {})
        result.append(
            CharacterInfo(
                id=c["id"],
                asset_id=c["asset_id"],
                scenario_files=c.get("scenario_files", []),
                character_names=inferred.get("character_names", []),
                own_stand_refs=inferred.get("own_stand_refs", []),
                profile_stand_refs=texture_assets.get("profile_stand", []),
            )
        )
    return result


def collect_scenario_filenames(characters: list[CharacterInfo]) -> set[str]:
    filenames: set[str] = set()
    for c in characters:
        for sf in c.scenario_files:
            filenames.add(sf)
    return filenames


def collect_main_scenario_filenames(json_dir: Path) -> set[str]:
    filenames: set[str] = set()
    for path in json_dir.glob("adv_main_*.json"):
        filenames.add(path.name)
    return filenames


def collect_event_scenario_filenames(json_dir: Path) -> set[str]:
    filenames: set[str] = set()
    for path in json_dir.glob("adv_event_*.json"):
        filenames.add(path.name)
    return filenames


def collect_speaker_names(scenarios: list[Scenario]) -> set[str]:
    names: set[str] = set()
    for s in scenarios:
        for m in s.methods:
            if m.method == "ShowMessageWindow":
                name = m.params.get("Name", "")
                if name:
                    names.add(name)
                name2 = m.params.get("Name2", "")
                if name2:
                    combined = f"{name}＆{name2}" if name else name2
                    names.add(combined)
    return names
