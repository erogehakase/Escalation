import json
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import UnityPy
from PIL.Image import Image


@dataclass
class Event:
    id: int
    images: list[list[str]] = field(default_factory=list)

    def get_image_name(self, original: str) -> str | None:
        event_id = str(self.id)
        event_id = "0" * (4 - len(event_id)) + event_id
        for image_set_id, images in enumerate(self.images, 1):
            for image_sequence, image in enumerate(images, 1):
                if image in original:
                    new_name = f"{event_id}_{image_set_id}_{image_sequence}"
                    return new_name
        print(f"No image name found for {original}")
        return None

@cache
def get_all_files() -> list[Path]:
    root = Path("Shared")
    assert root.exists() and root.is_dir()
    return [f for f in root.rglob("**/*") if f.is_file()]


@cache
def get_scenario_scripts() -> dict[str, list[str]]:
    json_out_path = Path("export/json")
    json_out_path.mkdir(parents=True, exist_ok=True)
    files = [f for f in get_all_files() if "scenarioscript" in str(f)]
    result: dict[str, list[str]] = {}
    for f in files:
        env = UnityPy.load(str(f))
        for obj in env.objects:
            obj_name = obj.peek_name()
            if obj_name is None or "adv_char" not in obj_name:
                continue
            if "scenarioscript" not in str(f):
                print(f)
            d = json.loads(obj.read().m_Script)
            images = d['EventImages']
            if len(images) == 0:
                continue
            images.sort()
            event_id = re.search(r"_(\d+_\d)", obj_name).group(1)
            result[event_id] = images
            of = json_out_path / f"adv_char_{event_id}.json"
            if not of.exists():
                json.dump(d, open(of, "w"), indent=4)
    return result


def get_events() -> dict[int, Event]:
    result: dict[int, Event] = {}
    scenario_scripts = get_scenario_scripts()
    for k in sorted(scenario_scripts):
        images = scenario_scripts[k]
        event_id: int = int(re.search(r"^(\d+)_", k).group(1))
        if event_id not in result:
            result[event_id] = Event(id=event_id)
        result[event_id].images.append(images)
    return result


def export_event_images():
    old_output_root = Path("export/images")
    assert old_output_root.exists() and old_output_root.is_dir()
    new_output_root = Path("export/new")
    new_output_root.mkdir(parents=True, exist_ok=True)
    events = get_events()
    files = [f for f in get_all_files() if "eventimage" in str(f)]
    image_types = {"Sprite", "Texture2D"}
    exported: set[str] = set()
    skipped_old: set[str] = set()
    skipped_new: set[str] = set()
    unmatched = 0
    for f in files:
        env = UnityPy.load(str(f))
        for obj in env.objects:
            obj.read()
        for obj in env.objects:
            container = env.container.container
            if isinstance(container, list):
                container = container[0]
            if isinstance(container, tuple):
                container = container[0]
            search_result = re.search(r"event_(\d+)", container)
            if search_result is None:
                continue
            event_id = int(search_result.group(1))
            if event_id not in events:
                continue
            event = events[event_id]
            if obj.type.name not in image_types:
                continue
            name = obj.peek_name()
            if name is None:
                continue
            new_name = event.get_image_name(original=name)
            if new_name is None:
                unmatched += 1
                continue
            file_name = f"event_{new_name}.png"
            old_path = old_output_root / file_name
            if old_path.exists():
                skipped_old.add(file_name)
                continue
            new_path = new_output_root / file_name
            if new_path.exists():
                skipped_new.add(file_name)
                continue
            data = obj.read()
            image: Image = data.image
            image.save(open(new_path, "wb"))
            exported.add(file_name)
    print(
        "Export summary: "
        f"{len(exported)} exported, "
        f"{len(skipped_old)} already in export/images, "
        f"{len(skipped_new)} already in export/new, "
        f"{unmatched} unmatched image objects"
    )


def main():
    export_event_images()


if __name__ == "__main__":
    main()
