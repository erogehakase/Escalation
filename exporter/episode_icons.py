from dataclasses import dataclass, field

import UnityPy

from exporter.common import (
    ASSET_ROOT,
    EPISODE_ICON_IMAGE_OUTPUT_ROOT,
    sort_key,
)


EPISODE_ICON_BUNDLE_PREFIX = "bundle_episodeicons_episode_character_"


@dataclass
class EpisodeIconExportSummary:
    bundles_scanned: int = 0
    images_exported: int = 0
    images_skipped_existing: int = 0
    missing_bundles: int = 0
    failures: list[str] = field(default_factory=list)


def export_episode_icons() -> EpisodeIconExportSummary:
    EPISODE_ICON_IMAGE_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = EpisodeIconExportSummary()

    bundle_dirs = sorted(
        ASSET_ROOT.glob(f"{EPISODE_ICON_BUNDLE_PREFIX}*"),
        key=sort_key,
    )

    for bundle_dir in bundle_dirs:
        id5 = bundle_dir.name.removeprefix(EPISODE_ICON_BUNDLE_PREFIX)
        output_path = EPISODE_ICON_IMAGE_OUTPUT_ROOT / f"episode_character_{id5}.png"

        if output_path.exists():
            summary.images_skipped_existing += 1
            continue

        texture_name = f"episode_character_{id5}"
        exported = False

        for path in sorted(bundle_dir.rglob("__data"), key=sort_key):
            summary.bundles_scanned += 1
            try:
                env = UnityPy.load(str(path))
            except Exception as exc:
                summary.failures.append(
                    f"{path}: failed to load episode icon bundle: {exc}"
                )
                continue

            for obj in env.objects:
                if obj.type.name != "Texture2D":
                    continue
                if obj.peek_name() != texture_name:
                    continue
                try:
                    obj.read().image.save(output_path)
                except Exception as exc:
                    summary.failures.append(
                        f"{path}: failed to export episode icon {texture_name}: {exc}"
                    )
                    continue
                summary.images_exported += 1
                exported = True
                break

            if exported:
                break

        if not exported and not output_path.exists():
            summary.failures.append(
                f"{bundle_dir.name}: no Texture2D named {texture_name} found"
            )

    return summary
