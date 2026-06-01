from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from .models import CharacterInfo, Scenario


EXPORT_IMAGES = Path("export/images")
EXPORT_AUDIO = Path("export/audio")

GAME_IMAGES = Path("Escalation/game/images")
GAME_AUDIO = Path("Escalation/game/audio")


class CopyState(Enum):
    COPIED = "copied"
    EXISTING = "existing"
    MISSING = "missing"


@dataclass
class AssetCopyResult:
    copied: int = 0
    existing: int = 0
    missing_by_category: dict[str, list[str]] = field(
        default_factory=lambda: {
            "stands": [],
            "backgrounds": [],
            "events": [],
            "fullbodies": [],
            "episode_icons": [],
            "music": [],
            "sounds": [],
            "voices": [],
        }
    )

    @property
    def missing_count(self) -> int:
        return sum(len(items) for items in self.missing_by_category.values())


def _find_image(ref: str, subdir: str) -> Path | None:
    candidate = EXPORT_IMAGES / subdir / f"{ref}.png"
    if candidate.is_file():
        return candidate
    return None


def _find_audio(ref: str, subdir: str) -> Path | None:
    for ext in (".ogg", ".wav", ".mp3"):
        candidate = EXPORT_AUDIO / subdir / f"{ref}{ext}"
        if candidate.is_file():
            return candidate
    return None


def _copy_if_exists(src: Path, dst: Path, missing: list[str]) -> CopyState:
    if not src.is_file():
        missing.append(str(src))
        return CopyState.MISSING
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file():
        return CopyState.EXISTING
    shutil.copy2(src, dst)
    return CopyState.COPIED


def _record_copy(result: AssetCopyResult, state: CopyState) -> None:
    if state == CopyState.COPIED:
        result.copied += 1
    elif state == CopyState.EXISTING:
        result.existing += 1


def collect_asset_refs(
    scenarios: list[Scenario],
    characters: list[CharacterInfo] | None = None,
    event_ids: list[int] | None = None,
) -> dict[str, set[str]]:
    refs: dict[str, set[str]] = {
        "stands": set(),
        "backgrounds": set(),
        "events": set(),
        "fullbodies": set(),
        "episode_icons": set(),
        "music": set(),
        "sounds": set(),
        "voices": set(),
    }

    for s in scenarios:
        refs["stands"].update(s.stand_images)
        refs["backgrounds"].update(s.back_images)
        refs["events"].update(s.event_images)
        refs["fullbodies"].update(s.stand_full_images)
        refs["music"].update(s.musics)
        refs["sounds"].update(s.sounds)
        refs["voices"].update(s.voices)

        for m in s.methods:
            p = m.params
            if m.method in ("ShowStand", "ShowStandAndSit") and p.get("StandImage"):
                refs["stands"].add(p["StandImage"])
            elif m.method == "ShowEventCg" and p.get("EventImage"):
                refs["events"].add(p["EventImage"])
            elif m.method in ("FastZoomInEventCG", "ZoomInEventCG") and p.get(
                "EventImage"
            ):
                refs["events"].add(p["EventImage"])
            elif m.method == "ShowBackground" and p.get("BackImage"):
                refs["backgrounds"].add(p["BackImage"])
            elif m.method in ("ShowDoubleBackground", "ShowDoubleBackgroundOffset"):
                if p.get("LBackImage"):
                    refs["backgrounds"].add(p["LBackImage"])
                if p.get("RBackImage"):
                    refs["backgrounds"].add(p["RBackImage"])
            elif m.method == "ShowStandFull" and p.get("StandFullImage"):
                refs["fullbodies"].add(p["StandFullImage"])
            elif m.method == "PlayMusic" and p.get("Music"):
                refs["music"].add(p["Music"])
            elif m.method in ("PlaySound", "PlayLoopSound") and p.get("Sound"):
                refs["sounds"].add(p["Sound"])
            elif m.method in ("VOICE", "PlayVoice") and p.get("Voice"):
                refs["voices"].add(p["Voice"])

    if characters is not None:
        for character in characters:
            refs["fullbodies"].update(character.profile_stand_refs)
            refs["episode_icons"].add(f"episode_character_{character.asset_id}")

    if event_ids is not None:
        for eid in event_ids:
            refs["episode_icons"].add(f"episode_event_{eid:03d}")

    return refs


def collect_and_copy_assets(
    scenarios: list[Scenario],
    characters: list[CharacterInfo] | None = None,
    event_ids: list[int] | None = None,
) -> AssetCopyResult:
    result = AssetCopyResult()
    all_refs = collect_asset_refs(scenarios, characters, event_ids)

    for ref in sorted(all_refs["stands"]):
        src = _find_image(ref, "sprites")
        if src:
            dst = GAME_IMAGES / "sprites" / f"{ref}.png"
            state = _copy_if_exists(src, dst, result.missing_by_category["stands"])
            _record_copy(result, state)
        else:
            result.missing_by_category["stands"].append(ref)

    for ref in sorted(all_refs["backgrounds"]):
        src = _find_image(ref, "background")
        if src:
            dst = GAME_IMAGES / "background" / f"{ref}.png"
            state = _copy_if_exists(src, dst, result.missing_by_category["backgrounds"])
            _record_copy(result, state)
        else:
            result.missing_by_category["backgrounds"].append(ref)

    for ref in sorted(all_refs["events"]):
        src = _find_image(ref, "event")
        if src:
            dst = GAME_IMAGES / "event" / f"{ref}.png"
            state = _copy_if_exists(src, dst, result.missing_by_category["events"])
            _record_copy(result, state)
        else:
            result.missing_by_category["events"].append(ref)

    for ref in sorted(all_refs["fullbodies"]):
        src = _find_image(ref, "fullbody")
        if src:
            dst = GAME_IMAGES / "fullbody" / f"{ref}.png"
            state = _copy_if_exists(src, dst, result.missing_by_category["fullbodies"])
            _record_copy(result, state)
        else:
            result.missing_by_category["fullbodies"].append(ref)

    for ref in sorted(all_refs["episode_icons"]):
        src = _find_image(ref, "episode_icons")
        if src:
            dst = GAME_IMAGES / "episode_icons" / f"{ref}.png"
            state = _copy_if_exists(
                src, dst, result.missing_by_category["episode_icons"]
            )
            _record_copy(result, state)
        else:
            result.missing_by_category["episode_icons"].append(ref)

    for ref in sorted(all_refs["music"]):
        src = _find_audio(ref, "music")
        if src:
            dst = GAME_AUDIO / "music" / src.name
            state = _copy_if_exists(src, dst, result.missing_by_category["music"])
            _record_copy(result, state)
        else:
            result.missing_by_category["music"].append(ref)

    for ref in sorted(all_refs["sounds"]):
        src = _find_audio(ref, "sound")
        if src:
            dst = GAME_AUDIO / "sound" / src.name
            state = _copy_if_exists(src, dst, result.missing_by_category["sounds"])
            _record_copy(result, state)
        else:
            result.missing_by_category["sounds"].append(ref)

    for ref in sorted(all_refs["voices"]):
        src = _find_audio(ref, "voice")
        if src:
            dst = GAME_AUDIO / "voice" / src.name
            state = _copy_if_exists(src, dst, result.missing_by_category["voices"])
            _record_copy(result, state)
        else:
            result.missing_by_category["voices"].append(ref)

    print(
        f"Assets: copied {result.copied}, already present {result.existing}, "
        f"missing {result.missing_count}"
    )
    for category, items in result.missing_by_category.items():
        if items:
            print(f"  Missing {category}: {len(items)} items")
            for item in items[:5]:
                print(f"    - {item}")
            if len(items) > 5:
                print(f"    ... and {len(items) - 5} more")

    return result
