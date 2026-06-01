from __future__ import annotations

import json
import re
from collections.abc import Collection, Mapping
from pathlib import Path

from .models import (
    MOTION_TRANSITIONS,
    POSITION_MAP,
    CharacterInfo,
    Scenario,
)


def _name_to_var(
    name: str,
    used_vars: set[str],
    fallback_index: int,
) -> tuple[str, int]:
    ascii_part = re.sub(r"[^A-Za-z0-9]", "", name)
    if ascii_part and not ascii_part[0].isdigit():
        base = ascii_part
    else:
        base = f"speaker_{fallback_index:04d}"
        fallback_index += 1
    if base in used_vars:
        suffix = 2
        candidate = f"{base}_{suffix}"
        while candidate in used_vars:
            suffix += 1
            candidate = f"{base}_{suffix}"
        return candidate, fallback_index
    return base, fallback_index


def build_character_map(
    characters: list[CharacterInfo],
    speaker_names: set[str] | None = None,
) -> dict[str, str]:
    char_map: dict[str, str] = {}
    used_vars: set[str] = set()
    fallback_index = 1

    for c in characters:
        for name in c.character_names:
            if name in char_map:
                continue
            var = f"char_{c.id}"
            suffix = 2
            while var in used_vars:
                var = f"char_{c.id}_{suffix}"
                suffix += 1
            char_map[name] = var
            used_vars.add(var)

    if speaker_names:
        for name in sorted(speaker_names):
            if name in char_map:
                continue
            var, fallback_index = _name_to_var(name, used_vars, fallback_index)
            char_map[name] = var
            used_vars.add(var)

    return char_map


def _rpy_string(value: str, *, escape_text_tags: bool = False) -> str:
    if escape_text_tags:
        value = value.replace("[", "[[").replace("{", "{{")
    return json.dumps(value, ensure_ascii=False)


def _comment_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _is_missing(
    missing_assets: Mapping[str, Collection[str]] | None,
    category: str,
    ref: str,
) -> bool:
    if not ref or not missing_assets:
        return False
    return ref in missing_assets.get(category, ())


def _transition_for_motion(motion: str | None) -> str:
    if motion is None:
        return "dissolve"
    return MOTION_TRANSITIONS.get(motion, "dissolve")


def _stand_fn(ref: str) -> str:
    return f"sprites/{ref}.png"


def _bg_fn(ref: str) -> str:
    return f"background/{ref}.png"


def _event_fn(ref: str) -> str:
    return f"event/{ref}.png"


def _fullbody_fn(ref: str) -> str:
    return f"fullbody/{ref}.png"


def _music_fn(ref: str) -> str:
    return f'"music/{ref}.ogg"'


def _sound_fn(ref: str) -> str:
    return f'"sound/{ref}.ogg"'


def _voice_fn(ref: str) -> str:
    return f'"voice/{ref}.ogg"'


def write_characters_rpy(characters: list[CharacterInfo], output_path: Path) -> None:
    char_map = build_character_map(characters)
    write_characters_rpy_from_map(char_map, output_path)


def write_characters_rpy_from_map(char_map: dict[str, str], output_path: Path) -> None:
    lines: list[str] = []
    for name, var in sorted(char_map.items(), key=lambda item: item[1]):
        lines.append(
            f"define {var} = Character(_({_rpy_string(name, escape_text_tags=True)}))"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


_OFFSET_MAP: dict[str, str] = {
    "左": "0",
    "右": "1920",
}

_WIPE_DIRECTION_MAP: dict[str, str] = {
    "左": "wipeleft",
    "右": "wiperight",
}


def _resolve_offset(raw: str) -> str:
    raw_stripped = raw.strip()
    mapped = _OFFSET_MAP.get(raw_stripped)
    if mapped is not None:
        return mapped
    return raw


def _check_wipe_offset(raw: str) -> tuple[str, str] | None:
    if raw.endswith("ワイプ"):
        direction = raw.removesuffix("ワイプ").strip()
        trans = _WIPE_DIRECTION_MAP.get(direction)
        if trans is not None:
            return ("0", trans)
    return None


def _generate_scene(
    scenario: Scenario,
    char_map: dict[str, str],
    missing_assets: Mapping[str, Collection[str]] | None = None,
) -> list[str]:
    lines: list[str] = []
    lines.append(f"label {scenario.filename}:")
    lines.append("")
    lines.extend(_generate_scene_body(scenario, char_map, missing_assets))
    return lines


def _generate_scene_body(
    scenario: Scenario,
    char_map: dict[str, str],
    missing_assets: Mapping[str, Collection[str]] | None = None,
) -> list[str]:
    lines: list[str] = []

    current_speaker: str | None = None
    dialogue_type: str = "Talk"
    active_positions: dict[str, tuple[str, str]] = {}
    active_event_cg: bool = False
    active_doublescreen: bool = False
    for m in scenario.methods:
        method = m.method
        p = m.params

        if method == "WaitMotion":
            continue

        if method == "Wait":
            t = p.get("Time", "0")
            try:
                val = float(t)
            except ValueError:
                val = 0
            if val > 0:
                lines.append(f"    $ esc_pause({val:g})")
            continue

        if method == "PlayMusic":
            ref = p.get("Music", "")
            if _is_missing(missing_assets, "music", ref):
                lines.append(f"    # Missing music skipped: {_comment_text(ref)}")
            elif ref:
                fade = p.get("FadeTime", "0")
                try:
                    fade_s = float(fade)
                except ValueError:
                    fade_s = 0
                if fade_s > 0:
                    lines.append(f"    play music {_music_fn(ref)} fadein {fade_s}")
                else:
                    lines.append(f"    play music {_music_fn(ref)}")
            continue

        if method == "StopMusic":
            fade = p.get("FadeTime", "0")
            try:
                fade_s = float(fade)
            except ValueError:
                fade_s = 0
            if fade_s > 0:
                lines.append(f"    stop music fadeout {fade_s}")
            else:
                lines.append("    stop music")
            continue

        if method == "PlaySound":
            ref = p.get("Sound", "")
            if _is_missing(missing_assets, "sounds", ref):
                lines.append(f"    # Missing sound skipped: {_comment_text(ref)}")
            elif ref:
                lines.append(f"    play sound {_sound_fn(ref)}")
            continue

        if method == "PlayLoopSound":
            ref = p.get("Sound", "")
            if _is_missing(missing_assets, "sounds", ref):
                lines.append(f"    # Missing loop sound skipped: {_comment_text(ref)}")
            elif ref:
                lines.append("    if not renpy.is_skipping():")
                lines.append(f"        play loop_sound {_sound_fn(ref)} loop")
            continue

        if method == "StopLoopSound":
            lines.append("    stop loop_sound")
            continue

        if method == "ShowBackground":
            ref = p.get("BackImage", "")
            motion = p.get("Motion", "None")
            trans = _transition_for_motion(motion)
            if active_event_cg or active_doublescreen:
                lines.append("    scene black at fill_screen with dissolve")
                active_event_cg = False
                active_doublescreen = False
                active_positions.clear()
            if _is_missing(missing_assets, "backgrounds", ref):
                lines.append(f"    # Missing background skipped: {_comment_text(ref)}")
            elif ref:
                lines.append(
                    f'    scene expression "{_bg_fn(ref)}" at fill_screen with {trans}'
                )
                active_positions.clear()
            continue

        if method == "ShowDoubleBackground":
            active_doublescreen = True
            l_ref = p.get("LBackImage", "")
            r_ref = p.get("RBackImage", "")
            motion = p.get("Motion", "None")
            trans = _transition_for_motion(motion)
            if _is_missing(missing_assets, "backgrounds", l_ref) or _is_missing(
                missing_assets, "backgrounds", r_ref
            ):
                lines.append(
                    "    # Missing double background skipped: "
                    f"{_comment_text([l_ref, r_ref])}"
                )
            else:
                lines.append(f'    show expression "{_bg_fn(l_ref)}" as bg_left')
                lines.append(f'    show expression "{_bg_fn(r_ref)}" as bg_right')
                lines.append(f"    with {trans}")
            continue

        if method == "ShowDoubleBackgroundOffset":
            active_doublescreen = True
            l_ref = p.get("LBackImage", "")
            r_ref = p.get("RBackImage", "")
            motion = p.get("Motion", "None")
            trans = _transition_for_motion(motion)
            l_off = p.get("LOffset", "0")
            r_off = p.get("ROffset", "0")
            if _is_missing(missing_assets, "backgrounds", l_ref) or _is_missing(
                missing_assets, "backgrounds", r_ref
            ):
                lines.append(
                    "    # Missing double background skipped: "
                    f"{_comment_text([l_ref, r_ref])}"
                )
            else:
                wipe_result = _check_wipe_offset(l_off)
                if wipe_result is not None:
                    l_off, wipe_trans = wipe_result
                    trans = wipe_trans
                l_off = _resolve_offset(l_off)
                r_off = _resolve_offset(r_off)
                lines.append(
                    f'    show expression "{_bg_fn(l_ref)}" as bg_left at Position(xpos={l_off})'
                )
                lines.append(
                    f'    show expression "{_bg_fn(r_ref)}" as bg_right at Position(xpos={r_off})'
                )
                lines.append(f"    with {trans}")
            continue

        if method == "HideBackground":
            motion = p.get("Motion", "None")
            trans = _transition_for_motion(motion)
            lines.append(f"    scene black at fill_screen with {trans}")
            active_doublescreen = False
            active_positions.clear()
            continue

        if method == "MulColorBackground":
            r_val = int(p.get("r", "255"))
            g_val = int(p.get("g", "255"))
            b_val = int(p.get("b", "255"))
            lines.append(f"    # MulColorBackground r={r_val} g={g_val} b={b_val}")
            continue

        if method == "ShowPlace":
            place = p.get("PlaceName", "")
            lines.append(f"    # Place: {_comment_text(place)}")
            continue

        if method == "ShowEventCg":
            ref = p.get("EventImage", "")
            motion = p.get("Motion", "None")
            trans = _transition_for_motion(motion)
            active_event_cg = True
            active_positions.clear()
            if _is_missing(missing_assets, "events", ref):
                lines.append(f"    # Missing event CG skipped: {_comment_text(ref)}")
            elif ref:
                lines.append(
                    f'    scene expression "{_event_fn(ref)}" at fill_screen with {trans}'
                )
            continue

        if method == "HideEventCg":
            motion = p.get("Motion", "None")
            trans = _transition_for_motion(motion)
            lines.append(f"    scene black at fill_screen with {trans}")
            active_event_cg = False
            active_positions.clear()
            continue

        if method in ("FastZoomInEventCG", "ZoomInEventCG"):
            ref = p.get("EventImage", "")
            active_event_cg = True
            active_positions.clear()
            pos_x = p.get("PosX", "640")
            pos_y = p.get("PosY", "360")
            rate = p.get("Rate", "1")
            lines.append(f"    # {method}: {ref} at ({pos_x},{pos_y}) rate={rate}")
            if _is_missing(missing_assets, "events", ref):
                lines.append(f"    # Missing event CG skipped: {_comment_text(ref)}")
            elif ref:
                lines.append(
                    f'    scene expression "{_event_fn(ref)}" at fill_screen with dissolve'
                )
            continue

        if method == "ZoomOutEventCG":
            lines.append("    # ZoomOutEventCG")
            continue

        if method == "StareEventCG":
            lines.append("    # StareEventCG (focus zoom)")
            continue

        if method == "EndStareEventCG":
            lines.append("    # EndStareEventCG")
            continue

        if method in ("ShowStand", "ShowStandAndSit"):
            ref = p.get("StandImage", "")
            pos_raw = p.get("Position", "Center")
            pos = POSITION_MAP.get(pos_raw, "stand_center")
            motion = p.get("Motion", "None")
            trans = _transition_for_motion(motion)
            group_id = p.get("GroupId", "")
            if _is_missing(missing_assets, "stands", ref):
                lines.append(f"    # Missing stand skipped: {_comment_text(ref)}")
            elif ref:
                if pos in active_positions and active_positions[pos][0] != ref:
                    lines.append(f"    hide stand_{pos}")
                if group_id:
                    for pos2, (_, active_group) in list(active_positions.items()):
                        if pos2 != pos and active_group == group_id:
                            lines.append(f"    hide stand_{pos2}")
                            del active_positions[pos2]
                active_positions[pos] = (ref, group_id)
                lines.append(
                    f'    show expression "{_stand_fn(ref)}" as stand_{pos} at {pos} with {trans}'
                )
            continue

        if method == "ShowStandFull":
            ref = p.get("StandFullImage", "")
            pos = "stand_center"
            lines.append(f"    # ShowStandFull: {ref}")
            if _is_missing(missing_assets, "fullbodies", ref):
                lines.append(f"    # Missing fullbody skipped: {_comment_text(ref)}")
            elif ref:
                if pos in active_positions and active_positions[pos][0] != ref:
                    lines.append(f"    hide stand_{pos}")
                active_positions[pos] = (ref, "")
                lines.append(
                    f'    show expression "{_fullbody_fn(ref)}" as stand_{pos} at {pos} with dissolve'
                )
            continue

        if method == "HideStand":
            pos_raw = p.get("Position", "Center")
            if pos_raw == "All":
                for pos2 in list(active_positions.keys()):
                    lines.append(f"    hide stand_{pos2} with dissolve")
                    del active_positions[pos2]
            else:
                pos = POSITION_MAP.get(pos_raw, "stand_center")
                if pos in active_positions:
                    lines.append(f"    hide stand_{pos} with dissolve")
                    del active_positions[pos]
            continue

        if method == "MoveStand":
            from_raw = p.get("PositionFrom", "Center")
            to_raw = p.get("PositionTo", "Left")
            from_pos = POSITION_MAP.get(from_raw, "stand_center")
            to_pos = POSITION_MAP.get(to_raw, "stand_left")
            if from_pos in active_positions:
                ref, group_id = active_positions.pop(from_pos)
                lines.append(f"    hide stand_{from_pos}")
                if group_id:
                    for pos2, (_, active_group) in list(active_positions.items()):
                        if pos2 != to_pos and active_group == group_id:
                            lines.append(f"    hide stand_{pos2}")
                            del active_positions[pos2]
                active_positions[to_pos] = (ref, group_id)
                if _is_missing(missing_assets, "stands", ref):
                    lines.append(
                        f"    # Missing moved stand skipped: {_comment_text(ref)}"
                    )
                else:
                    lines.append(
                        f'    show expression "{_stand_fn(ref)}" as stand_{to_pos} at {to_pos} with dissolve'
                    )
            continue

        if method == "SwapStand":
            pos0 = POSITION_MAP.get(p.get("Position0", "Left"), "stand_left")
            pos1 = POSITION_MAP.get(p.get("Position1", "Center"), "stand_center")
            ref0 = active_positions.pop(pos0, None)
            ref1 = active_positions.pop(pos1, None)
            if ref0:
                ref, group_id = ref0
                if not ref1:
                    lines.append(f"    hide stand_{pos0}")
                active_positions[pos1] = (ref, group_id)
                if _is_missing(missing_assets, "stands", ref):
                    lines.append(
                        f"    # Missing swapped stand skipped: {_comment_text(ref)}"
                    )
                else:
                    lines.append(
                        f'    show expression "{_stand_fn(ref)}" as stand_{pos1} at {pos1} with dissolve'
                    )
            if ref1:
                ref, group_id = ref1
                if not ref0:
                    lines.append(f"    hide stand_{pos1}")
                active_positions[pos0] = (ref, group_id)
                if _is_missing(missing_assets, "stands", ref):
                    lines.append(
                        f"    # Missing swapped stand skipped: {_comment_text(ref)}"
                    )
                else:
                    lines.append(
                        f'    show expression "{_stand_fn(ref)}" as stand_{pos0} at {pos0} with dissolve'
                    )
            continue

        if method == "MotionStand":
            pos_raw = p.get("Position", "Center")
            motion_name = p.get("Motion", "")
            lines.append(f"    # MotionStand: {pos_raw} {motion_name}")
            continue

        if method == "MulStand":
            pos_raw = p.get("Position", "Center")
            r_val = p.get("r", "255")
            g_val = p.get("g", "255")
            b_val = p.get("b", "255")
            lines.append(f"    # MulStand: {pos_raw} r={r_val} g={g_val} b={b_val}")
            continue

        if method == "ShowStandEffect":
            pos_raw = p.get("Position", "Center")
            name = p.get("Name", "")
            lines.append(f"    # ShowStandEffect: {pos_raw} {name}")
            continue

        if method == "ShowMessageWindow":
            speaker = p.get("Name", "")
            name2 = p.get("Name2", "")
            dtype = p.get("Type", "Talk")
            if name2:
                speaker = f"{speaker}＆{name2}"
            current_speaker = speaker if speaker else None
            dialogue_type = dtype if dtype else "Talk"
            continue

        if method == "HideMessageWindow":
            lines.append("    window hide")
            lines.append("    $ esc_pause(0.1)")
            continue

        if method == "ShowMessage":
            msg = p.get("Message", "")
            escaped_msg = _rpy_string(msg, escape_text_tags=True)
            if dialogue_type == "Message" or not current_speaker:
                lines.append(f"    {escaped_msg}")
            else:
                var = char_map.get(current_speaker)
                if var:
                    lines.append(f"    {var} {escaped_msg}")
                else:
                    lines.append(
                        f"    # Missing speaker definition: {_comment_text(current_speaker)}"
                    )
                    lines.append(f"    {escaped_msg}")
            continue

        if method in ("VOICE", "PlayVoice"):
            voice_ref = p.get("Voice", "")
            if _is_missing(missing_assets, "voices", voice_ref):
                lines.append(f"    # Missing voice skipped: {_comment_text(voice_ref)}")
            elif voice_ref:
                lines.append(f"    voice {_voice_fn(voice_ref)}")
            continue

        if method == "TalkCharacter":
            continue

        if method == "ClearTalkCharacter":
            continue

        if method == "ShowScreenEffect":
            name = p.get("Name", "")
            lines.append(f"    # ShowScreenEffect: {name}")
            continue

        if method == "ShowScreenEffectBack":
            name = p.get("Name", "")
            lines.append(f"    # ShowScreenEffectBack: {name}")
            continue

        if method in ("ScreenFlash", "ScreenFlashIn"):
            r_val = p.get("ColorR", "255")
            g_val = p.get("ColorG", "255")
            b_val = p.get("ColorB", "255")
            lines.append(f"    # {method}: r={r_val} g={g_val} b={b_val}")
            continue

        if method == "ScreenFlashOut":
            lines.append("    # ScreenFlashOut")
            continue

        if method == "Shake":
            pixel = p.get("ShakePixel", "20")
            time_str = p.get("Time", "1")
            lines.append(f"    # Shake: pixel={pixel} time={time_str}")
            continue

        if method == "ShakeStand":
            pos_raw = p.get("Position", "Center")
            pixel = p.get("ShakePixel", "20")
            time_str = p.get("Time", "0.4")
            lines.append(f"    # ShakeStand: {pos_raw} pixel={pixel} time={time_str}")
            continue

        if method == "SetDrawModeDefault":
            lines.append("    # SetDrawModeDefault")
            continue

        if method == "SetDrawModeSepia":
            lines.append("    # SetDrawModeSepia")
            continue

        if method == "SetDrawModeGrayscale":
            lines.append("    # SetDrawModeGrayscale")
            continue

        if method == "ToUpper":
            lines.append("    # ToUpper")
            continue

        if method == "ToLower":
            lines.append("    # ToLower")
            continue

        lines.append(f"    # Unknown method: {method} {_comment_text(p)}")

    lines.append("    return")
    lines.append("")
    return lines


def write_scene_rpy(
    scenario: Scenario,
    char_map: dict[str, str],
    output_dir: Path,
    missing_assets: Mapping[str, Collection[str]] | None = None,
) -> Path:
    label = scenario.filename
    label_path = label.replace("_", "/", 2)
    rel_path = f"{label_path}.rpy"
    output_path = output_dir / rel_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = _generate_scene(scenario, char_map, missing_assets)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def lazy_scene_body_rel_path(label: str) -> Path:
    label_path = label.replace("_", "/", 2)
    return Path(f"{label_path}.txt")


def write_lazy_scene_body(
    scenario: Scenario,
    char_map: dict[str, str],
    output_dir: Path,
    missing_assets: Mapping[str, Collection[str]] | None = None,
) -> Path:
    output_path = output_dir / lazy_scene_body_rel_path(scenario.filename)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = _generate_scene_body(scenario, char_map, missing_assets)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def clean_generated_scene_dir(output_dir: Path) -> None:
    if not output_dir.exists():
        return
    for path in output_dir.rglob("*"):
        if path.is_file() and path.suffix in {".rpy", ".rpyc"}:
            path.unlink()
    for path in sorted(output_dir.rglob("*"), reverse=True):
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass


def clean_lazy_scene_body_dir(output_dir: Path) -> None:
    if not output_dir.exists():
        return
    for path in output_dir.rglob("*.txt"):
        if path.is_file():
            path.unlink()
    for path in sorted(output_dir.rglob("*"), reverse=True):
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass


def write_all_scenes(
    scenarios: list[Scenario],
    char_map: dict[str, str],
    output_dir: Path,
    missing_assets: Mapping[str, Collection[str]] | None = None,
    *,
    clean: bool = True,
) -> list[Path]:
    if clean:
        clean_generated_scene_dir(output_dir)

    paths: list[Path] = []
    for s in scenarios:
        p = write_scene_rpy(s, char_map, output_dir, missing_assets)
        paths.append(p)
    return paths


def write_all_lazy_scenes(
    scenarios: list[Scenario],
    char_map: dict[str, str],
    output_dir: Path,
    missing_assets: Mapping[str, Collection[str]] | None = None,
    *,
    clean: bool = True,
) -> list[Path]:
    if clean:
        clean_lazy_scene_body_dir(output_dir)

    paths: list[Path] = []
    for s in scenarios:
        p = write_lazy_scene_body(s, char_map, output_dir, missing_assets)
        paths.append(p)
    return paths
