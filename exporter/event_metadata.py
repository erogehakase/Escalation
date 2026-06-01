from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from exporter.common import (
    EPISODE_ICON_IMAGE_OUTPUT_ROOT,
    JSON_OUTPUT_ROOT,
    METADATA_OUTPUT_ROOT,
)


@dataclass
class EventMetadataSummary:
    events_found: int = 0
    events_with_title: int = 0
    events_with_icon: int = 0
    metadata_files_written: int = 0
    failures: list[str] = field(default_factory=list)


def _extract_title(data: dict) -> str:
    for method in data.get("Methods", []):
        if method.get("Method") == "ShowMessage":
            msg = method.get("Message", "")
            return msg
    return ""


def export_event_metadata() -> EventMetadataSummary:
    summary = EventMetadataSummary()
    json_dir = JSON_OUTPUT_ROOT

    event_ids: set[int] = set()
    for path in json_dir.glob("adv_event_*.json"):
        parts = path.stem.split("_")
        if len(parts) == 4 and parts[0] == "adv" and parts[1] == "event":
            try:
                event_ids.add(int(parts[2]))
            except ValueError:
                continue

    events: list[dict] = []
    for eid in sorted(event_ids):
        title = ""
        title_episode = None
        for ep in [0, 1]:
            json_path = json_dir / f"adv_event_{eid}_{ep}.json"
            if json_path.is_file():
                try:
                    with json_path.open(encoding="utf-8") as f:
                        data = json.load(f)
                    title = _extract_title(data)
                    title_episode = ep
                    break
                except (OSError, ValueError) as exc:
                    summary.failures.append(f"adv_event_{eid}_{ep}: {exc}")

        icon_id = f"{eid:03d}"
        icon_file = EPISODE_ICON_IMAGE_OUTPUT_ROOT / f"episode_event_{icon_id}.png"
        has_icon = icon_file.is_file()

        if title:
            summary.events_with_title += 1
        if has_icon:
            summary.events_with_icon += 1

        events.append(
            {
                "id": eid,
                "title": title,
                "title_episode": title_episode,
                "has_icon": has_icon,
                "icon_id": icon_id,
            }
        )

    summary.events_found = len(events)

    METADATA_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    output_path = METADATA_OUTPUT_ROOT / "events.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump({"events": events}, f, ensure_ascii=False, indent=2)
    summary.metadata_files_written = 1

    return summary
