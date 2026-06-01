from dataclasses import dataclass, field
from pathlib import Path

import UnityPy

from exporter.common import (
    ASSET_ROOT,
    BACKGROUND_IMAGE_OUTPUT_ROOT,
    EVENT_IMAGE_OUTPUT_ROOT,
    sort_key,
)


BACKGROUND_BUNDLE_PREFIX = "bundle_bgimage_"
EVENT_BUNDLE_PREFIX = "bundle_eventimage_"


@dataclass(frozen=True)
class ImageExportConfig:
    label: str
    bundle_prefix: str
    output_root: Path
    allow_bundle_suffix_match: bool = False
    allow_texture_suffix_match: bool = False


@dataclass
class ImageExportSummary:
    refs_found: int = 0
    bundles_scanned: int = 0
    images_exported: int = 0
    images_skipped_existing: int = 0
    failures: list[str] = field(default_factory=list)


BACKGROUND_IMAGE_EXPORT = ImageExportConfig(
    label="background",
    bundle_prefix=BACKGROUND_BUNDLE_PREFIX,
    output_root=BACKGROUND_IMAGE_OUTPUT_ROOT,
)
EVENT_IMAGE_EXPORT = ImageExportConfig(
    label="event image",
    bundle_prefix=EVENT_BUNDLE_PREFIX,
    output_root=EVENT_IMAGE_OUTPUT_ROOT,
    allow_bundle_suffix_match=True,
    allow_texture_suffix_match=True,
)


def get_image_bundle_roots(config: ImageExportConfig) -> list[Path]:
    return sorted(ASSET_ROOT.glob(f"{config.bundle_prefix}*"), key=sort_key)


def get_image_bundle_root(
    image_ref: str,
    bundle_roots: list[Path],
    config: ImageExportConfig,
) -> Path:
    exact_match = ASSET_ROOT / f"{config.bundle_prefix}{image_ref.lower()}"
    if exact_match.is_dir():
        return exact_match

    if not config.allow_bundle_suffix_match:
        raise FileNotFoundError(f"{config.label.title()} bundle does not exist: {exact_match}")

    parts = image_ref.lower().split("_")
    for i in range(len(parts), 0, -1):
        bundle_stem = "_".join(parts[:i])
        exact_match = ASSET_ROOT / f"{config.bundle_prefix}{bundle_stem}"
        if exact_match.is_dir():
            return exact_match

        suffix_matches = [
            root
            for root in bundle_roots
            if root.name.removeprefix(config.bundle_prefix).endswith(bundle_stem)
        ]
        if len(suffix_matches) == 1:
            return suffix_matches[0]
        if len(suffix_matches) > 1:
            raise ValueError(f"Ambiguous {config.label} bundle for {image_ref}: {suffix_matches}")

    raise FileNotFoundError(f"{config.label.title()} bundle does not exist for {image_ref}")


def get_matching_image_ref(
    name: str | None,
    remaining: set[str],
    suffix_candidates: list[str],
    config: ImageExportConfig,
) -> str | None:
    if name is None:
        return None
    if name in remaining:
        return name
    if not config.allow_texture_suffix_match:
        return None

    return next(
        (
            image_ref
            for image_ref in suffix_candidates
            if image_ref in remaining and name.endswith(image_ref)
        ),
        None,
    )


def export_images(image_refs: set[str], config: ImageExportConfig) -> ImageExportSummary:
    config.output_root.mkdir(parents=True, exist_ok=True)
    summary = ImageExportSummary(refs_found=len(image_refs))
    bundle_roots = get_image_bundle_roots(config)
    refs_by_root: dict[Path, set[str]] = {}

    for image_ref in sorted(image_refs, key=sort_key):
        output_path = config.output_root / f"{image_ref}.png"
        if output_path.exists():
            summary.images_skipped_existing += 1
            continue

        try:
            root = get_image_bundle_root(image_ref, bundle_roots, config)
        except Exception as exc:
            summary.failures.append(f"{image_ref}: failed to find {config.label} bundle: {exc}")
            continue
        refs_by_root.setdefault(root, set()).add(image_ref)

    for root in sorted(refs_by_root, key=sort_key):
        remaining = set(refs_by_root[root])
        suffix_candidates = sorted(remaining, key=len, reverse=True)
        for path in sorted(root.rglob("__data"), key=sort_key):
            summary.bundles_scanned += 1
            try:
                env = UnityPy.load(str(path))
            except Exception as exc:
                summary.failures.append(f"{path}: failed to load {config.label} bundle: {exc}")
                continue

            for obj in env.objects:
                name = obj.peek_name()
                if obj.type.name != "Texture2D":
                    continue
                matched_ref = get_matching_image_ref(
                    name,
                    remaining,
                    suffix_candidates,
                    config,
                )
                if matched_ref is None:
                    continue

                try:
                    data = obj.read()
                    output_path = config.output_root / f"{matched_ref}.png"
                    data.image.save(output_path)
                except Exception as exc:
                    summary.failures.append(f"{path}:{matched_ref}: failed to export image: {exc}")
                    continue

                summary.images_exported += 1
                remaining.remove(matched_ref)

            if not remaining:
                break

        for image_ref in sorted(remaining, key=sort_key):
            summary.failures.append(f"{image_ref}: no matching Texture2D found")

    return summary


def export_background_images(background_refs: set[str]) -> ImageExportSummary:
    return export_images(background_refs, BACKGROUND_IMAGE_EXPORT)


def export_event_images(event_refs: set[str]) -> ImageExportSummary:
    return export_images(event_refs, EVENT_IMAGE_EXPORT)
