from dataclasses import dataclass, field

import UnityPy

from exporter.common import (
    ASSET_ROOT,
    EPISODE_ICON_IMAGE_OUTPUT_ROOT,
    sort_key,
)


STORY_EVENT_BUNDLE = "bundle_image_story_event"


@dataclass
class EventEpisodeIconExportSummary:
    bundles_scanned: int = 0
    images_exported: int = 0
    images_skipped_existing: int = 0
    failures: list[str] = field(default_factory=list)


def export_event_episode_icons() -> EventEpisodeIconExportSummary:
    EPISODE_ICON_IMAGE_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = EventEpisodeIconExportSummary()

    bundle_path = ASSET_ROOT / STORY_EVENT_BUNDLE
    if not bundle_path.is_dir():
        summary.failures.append(f"{STORY_EVENT_BUNDLE}: bundle directory not found")
        return summary

    wanted_names: set[str] = set()

    for path in sorted(bundle_path.rglob("__data"), key=sort_key):
        summary.bundles_scanned += 1
        try:
            env = UnityPy.load(str(path))
        except Exception as exc:
            summary.failures.append(f"{path}: failed to load story event bundle: {exc}")
            continue

        for obj in env.objects:
            if obj.type.name != "Texture2D":
                continue
            name = obj.peek_name()
            if not name or not name.startswith("episode_event_"):
                continue
            wanted_names.add(name)

    for name in sorted(wanted_names, key=sort_key):
        id_str = name.removeprefix("episode_event_")
        output_path = EPISODE_ICON_IMAGE_OUTPUT_ROOT / f"episode_event_{id_str}.png"

        if output_path.exists():
            summary.images_skipped_existing += 1
            continue

        exported = False
        for path in sorted(bundle_path.rglob("__data"), key=sort_key):
            try:
                env = UnityPy.load(str(path))
            except Exception:
                continue

            for obj in env.objects:
                if obj.type.name != "Texture2D":
                    continue
                if obj.peek_name() != name:
                    continue
                try:
                    obj.read().image.save(output_path)
                except Exception as exc:
                    summary.failures.append(
                        f"{path}: failed to export event episode icon {name}: {exc}"
                    )
                    continue
                summary.images_exported += 1
                exported = True
                break

            if exported:
                break

        if not exported and not output_path.exists():
            summary.failures.append(
                f"episode_event_{id_str}: no Texture2D named {name} found"
            )

    return summary
