import json
import re

from exporter.common import JSON_OUTPUT_ROOT, sort_key


BACKGROUND_IMAGE_KEYS = {"BackImages"}
EVENT_IMAGE_KEYS = {"EventImages"}
STAND_IMAGE_KEYS = {"StandImages"}
STAND_FULL_IMAGE_KEYS = {"StandFullImages"}
MUSIC_KEYS = {"Musics"}
SOUND_KEYS = {"Sounds"}
VOICE_KEYS = {"Voices"}
STAND_ID_RE = re.compile(r"^stand_(\d+)(?:_|$)")


def get_background_refs_from_scenario(data: dict) -> set[str]:
    refs: set[str] = set()
    for key in BACKGROUND_IMAGE_KEYS:
        refs.update(image for image in data.get(key, []) if image)

    for method in data.get("Methods", []):
        if not isinstance(method, dict):
            continue
        for key, value in method.items():
            if key.endswith("BackImage") and isinstance(value, str) and value:
                refs.add(value)
    return refs


def get_background_refs_from_json() -> set[str]:
    refs: set[str] = set()
    for path in sorted(JSON_OUTPUT_ROOT.rglob("*.json"), key=sort_key):
        with path.open(encoding="utf-8") as json_file:
            refs.update(get_background_refs_from_scenario(json.load(json_file)))
    return refs


def get_event_refs_from_scenario(data: dict) -> set[str]:
    refs: set[str] = set()
    for key in EVENT_IMAGE_KEYS:
        refs.update(image for image in data.get(key, []) if image)

    for method in data.get("Methods", []):
        if not isinstance(method, dict):
            continue
        value = method.get("EventImage")
        if isinstance(value, str) and value:
            refs.add(value)
    return refs


def get_event_refs_from_json() -> set[str]:
    refs: set[str] = set()
    for path in sorted(JSON_OUTPUT_ROOT.rglob("*.json"), key=sort_key):
        with path.open(encoding="utf-8") as json_file:
            refs.update(get_event_refs_from_scenario(json.load(json_file)))
    return refs


def get_stand_refs_from_scenario(data: dict) -> set[str]:
    refs: set[str] = set()
    for key in STAND_IMAGE_KEYS:
        refs.update(image for image in data.get(key, []) if image)

    for method in data.get("Methods", []):
        if not isinstance(method, dict):
            continue
        value = method.get("StandImage")
        if isinstance(value, str) and value:
            refs.add(value)
    return refs


def get_stand_refs_from_json() -> set[str]:
    refs: set[str] = set()
    for path in sorted(JSON_OUTPUT_ROOT.rglob("*.json"), key=sort_key):
        with path.open(encoding="utf-8") as json_file:
            refs.update(get_stand_refs_from_scenario(json.load(json_file)))
    return refs


def get_fullbody_stand_ids_from_scenario(data: dict) -> set[int]:
    ids: set[int] = set()
    refs: set[str] = set()
    for key in STAND_IMAGE_KEYS | STAND_FULL_IMAGE_KEYS:
        refs.update(image for image in data.get(key, []) if image)

    for method in data.get("Methods", []):
        if not isinstance(method, dict):
            continue
        for key in ("StandImage", "StandFullImage"):
            value = method.get(key)
            if isinstance(value, str) and value:
                refs.add(value)

    for ref in refs:
        match = STAND_ID_RE.match(ref)
        if match is not None:
            ids.add(int(match.group(1)))
    return ids


def get_fullbody_stand_ids_from_json() -> set[int]:
    ids: set[int] = set()
    for path in sorted(JSON_OUTPUT_ROOT.rglob("*.json"), key=sort_key):
        with path.open(encoding="utf-8") as json_file:
            ids.update(get_fullbody_stand_ids_from_scenario(json.load(json_file)))
    return ids


def get_audio_refs_from_scenario(data: dict, list_keys: set[str], method_key: str) -> set[str]:
    refs: set[str] = set()
    for key in list_keys:
        refs.update(audio for audio in data.get(key, []) if audio)

    for method in data.get("Methods", []):
        if not isinstance(method, dict):
            continue
        value = method.get(method_key)
        if isinstance(value, str) and value:
            refs.add(value)
    return refs


def get_music_refs_from_scenario(data: dict) -> set[str]:
    return get_audio_refs_from_scenario(data, MUSIC_KEYS, "Music")


def get_sound_refs_from_scenario(data: dict) -> set[str]:
    return get_audio_refs_from_scenario(data, SOUND_KEYS, "Sound")


def get_voice_refs_from_scenario(data: dict) -> set[str]:
    return get_audio_refs_from_scenario(data, VOICE_KEYS, "Voice")


def get_audio_refs_from_json(list_keys: set[str], method_key: str) -> set[str]:
    refs: set[str] = set()
    for path in sorted(JSON_OUTPUT_ROOT.rglob("*.json"), key=sort_key):
        with path.open(encoding="utf-8") as json_file:
            refs.update(get_audio_refs_from_scenario(json.load(json_file), list_keys, method_key))
    return refs


def get_music_refs_from_json() -> set[str]:
    return get_audio_refs_from_json(MUSIC_KEYS, "Music")


def get_sound_refs_from_json() -> set[str]:
    return get_audio_refs_from_json(SOUND_KEYS, "Sound")


def get_voice_refs_from_json() -> set[str]:
    return get_audio_refs_from_json(VOICE_KEYS, "Voice")


def get_voice_refs_by_bundle_from_json() -> dict[str, set[str]]:
    refs_by_bundle: dict[str, set[str]] = {}
    for path in sorted(JSON_OUTPUT_ROOT.rglob("*.json"), key=sort_key):
        with path.open(encoding="utf-8") as json_file:
            data = json.load(json_file)

        file_name = data.get("FileName")
        if not isinstance(file_name, str) or not file_name:
            file_name = path.stem

        voice_refs = get_voice_refs_from_scenario(data)
        if voice_refs:
            refs_by_bundle[f"bundle_voice_{file_name.lower()}"] = voice_refs
    return refs_by_bundle
