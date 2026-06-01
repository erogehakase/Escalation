import re
from pathlib import Path


ASSET_ROOT = Path("assets")
JSON_OUTPUT_ROOT = Path("export/json")
IMAGE_OUTPUT_ROOT = Path("export/images")
AUDIO_OUTPUT_ROOT = Path("export/audio")
METADATA_OUTPUT_ROOT = Path("export/metadata")
BACKGROUND_IMAGE_OUTPUT_ROOT = IMAGE_OUTPUT_ROOT / "background"
EVENT_IMAGE_OUTPUT_ROOT = IMAGE_OUTPUT_ROOT / "event"
STAND_IMAGE_OUTPUT_ROOT = IMAGE_OUTPUT_ROOT / "sprites"
FULLBODY_IMAGE_OUTPUT_ROOT = IMAGE_OUTPUT_ROOT / "fullbody"
EPISODE_ICON_IMAGE_OUTPUT_ROOT = IMAGE_OUTPUT_ROOT / "episode_icons"
NAME_IMAGE_OUTPUT_ROOT = IMAGE_OUTPUT_ROOT / "names"
MUSIC_OUTPUT_ROOT = AUDIO_OUTPUT_ROOT / "music"
SOUND_OUTPUT_ROOT = AUDIO_OUTPUT_ROOT / "sound"
VOICE_OUTPUT_ROOT = AUDIO_OUTPUT_ROOT / "voice"


def sort_key(path: str | Path) -> list[int | str]:
    return [
        int(part) if part.isdigit() else part for part in re.split(r"(\d+)", str(path))
    ]


def get_all_files(root: Path = ASSET_ROOT) -> list[Path]:
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Asset root does not exist: {root}")
    return sorted((f for f in root.rglob("*") if f.is_file()), key=sort_key)


def prepare_image_output_dirs() -> None:
    for output_root in (
        IMAGE_OUTPUT_ROOT,
        BACKGROUND_IMAGE_OUTPUT_ROOT,
        EVENT_IMAGE_OUTPUT_ROOT,
        STAND_IMAGE_OUTPUT_ROOT,
        FULLBODY_IMAGE_OUTPUT_ROOT,
        EPISODE_ICON_IMAGE_OUTPUT_ROOT,
        NAME_IMAGE_OUTPUT_ROOT,
    ):
        output_root.mkdir(parents=True, exist_ok=True)


def prepare_audio_output_dirs() -> None:
    for output_root in (
        AUDIO_OUTPUT_ROOT,
        MUSIC_OUTPUT_ROOT,
        SOUND_OUTPUT_ROOT,
        VOICE_OUTPUT_ROOT,
    ):
        output_root.mkdir(parents=True, exist_ok=True)
