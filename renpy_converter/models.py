from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class ScenarioMethod:
    method: str
    params: dict[str, str]


@dataclass
class Scenario:
    filename: str
    event_images: list[str] = field(default_factory=list)
    stand_images: list[str] = field(default_factory=list)
    stand_full_images: list[str] = field(default_factory=list)
    back_images: list[str] = field(default_factory=list)
    musics: list[str] = field(default_factory=list)
    sounds: list[str] = field(default_factory=list)
    voices: list[str] = field(default_factory=list)
    methods: list[ScenarioMethod] = field(default_factory=list)


@dataclass
class CharacterInfo:
    id: int
    asset_id: str
    scenario_files: list[str] = field(default_factory=list)
    character_names: list[str] = field(default_factory=list)
    own_stand_refs: list[str] = field(default_factory=list)
    profile_stand_refs: list[str] = field(default_factory=list)


Position = Literal["stand_left", "stand_center", "stand_right"]

POSITION_MAP: dict[str, Position] = {
    "Left": "stand_left",
    "Center": "stand_center",
    "Right": "stand_right",
}

MOTION_TRANSITIONS: dict[str, str] = {
    "None": "dissolve",
    "Up": "dissolve",
    "Down": "dissolve",
    "Left": "dissolve",
    "Right": "dissolve",
    "WipeLeft": "wipeleft",
    "WipeRight": "wiperight",
    "WipeTop": "wipedown",
    "WipeBottom": "wipeup",
}

Z_ORDER: dict[str, str] = {
    "Back": "-1",
    "Middle": "0",
    "Front": "1",
}

DIALOGUE_TYPE = Literal["Talk", "Message"]
