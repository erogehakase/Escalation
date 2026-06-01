import json
from dataclasses import dataclass, field
from pathlib import Path

import UnityPy
from PIL import Image

from exporter.common import (
    ASSET_ROOT,
    FULLBODY_IMAGE_OUTPUT_ROOT,
    STAND_IMAGE_OUTPUT_ROOT,
    sort_key,
)


STAND_BUNDLE_PREFIX = "bundle_standimage_"
PROFILE_STAND_BUNDLE_PREFIX = "bundle_profileimages_stand_"
FULLBODY_STAND_BUNDLE_PREFIX = "bundle_standimages_stand_"
STAND_CANVAS_SIZE = (1280, 720)


@dataclass
class StandImageBundle:
    base_info: dict
    textures: dict[str, Image.Image]


@dataclass
class StandImageExportSummary:
    refs_found: int = 0
    bundles_scanned: int = 0
    images_exported: int = 0
    images_skipped_existing: int = 0
    base_only_images_exported: int = 0
    failures: list[str] = field(default_factory=list)


@dataclass
class FullbodyStandImageExportSummary:
    ids_found: int = 0
    bundles_scanned: int = 0
    images_exported: int = 0
    images_skipped_existing: int = 0
    bundles_skipped_missing: int = 0
    failures: list[str] = field(default_factory=list)


def get_stand_bundle_stem(stand_ref: str) -> str:
    parts = stand_ref.split("_")
    if len(parts) < 4 or parts[0] != "stand":
        raise ValueError(f"Invalid stand image ref: {stand_ref}")
    return "_".join(parts[:-1])


def get_stand_bundle_root(stand_ref: str) -> Path:
    bundle_stem = get_stand_bundle_stem(stand_ref)
    bundle_root = ASSET_ROOT / f"{STAND_BUNDLE_PREFIX}{bundle_stem.lower()}"
    if not bundle_root.is_dir():
        raise FileNotFoundError(f"Stand image bundle does not exist: {bundle_root}")
    return bundle_root


def get_fullbody_stand_bundle_root(stand_id: int) -> Path | None:
    bundle_stem = f"{stand_id:05d}"
    for prefix in (PROFILE_STAND_BUNDLE_PREFIX, FULLBODY_STAND_BUNDLE_PREFIX):
        bundle_root = ASSET_ROOT / f"{prefix}{bundle_stem}"
        if bundle_root.is_dir():
            return bundle_root
    return None


def load_stand_bundle(root: Path) -> StandImageBundle:
    textures: dict[str, Image.Image] = {}
    base_info: dict | None = None

    data_paths = sorted(root.rglob("__data"), key=sort_key)
    if not data_paths:
        raise FileNotFoundError(f"No __data files found in {root}")

    for path in data_paths:
        env = UnityPy.load(str(path))
        for obj in env.objects:
            name = obj.peek_name()
            if name is None:
                continue

            if obj.type.name == "Texture2D":
                textures[name] = obj.read().image.convert("RGBA")
            elif obj.type.name == "TextAsset" and name.endswith("_base_info"):
                base_info = json.loads(obj.read().m_Script)

    if base_info is None:
        raise ValueError(f"No *_base_info TextAsset found in {root}")
    return StandImageBundle(base_info=base_info, textures=textures)


def compose_stand_image(stand_ref: str, bundle: StandImageBundle) -> tuple[Image.Image, bool]:
    image_group = bundle.base_info.get("ImageGroup", {})
    base_name = image_group.get("BaseImage")
    if not isinstance(base_name, str) or not base_name:
        raise ValueError("base_info is missing ImageGroup.BaseImage")
    if base_name not in bundle.textures:
        raise ValueError(f"base texture does not exist: {base_name}")

    composed = bundle.textures[base_name].copy()
    base_only = False
    expression_name = stand_ref
    if expression_name in bundle.textures:
        expression = bundle.textures[expression_name]
        composed.alpha_composite(
            expression,
            (
                int(bundle.base_info["ExpressionCutRectLeft"]),
                int(bundle.base_info["ExpressionCutRectTop"]),
            ),
        )
    else:
        base_only = True

    canvas = Image.new("RGBA", STAND_CANVAS_SIZE, (0, 0, 0, 0))
    canvas.alpha_composite(
        composed,
        (
            int(bundle.base_info["AlphaCutRectLeft"]),
            int(bundle.base_info["AlphaCutRectTop"]),
        ),
    )
    return canvas, base_only


def export_stand_images(stand_refs: set[str]) -> StandImageExportSummary:
    STAND_IMAGE_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = StandImageExportSummary(refs_found=len(stand_refs))
    refs_by_root: dict[Path, set[str]] = {}

    for stand_ref in sorted(stand_refs, key=sort_key):
        output_path = STAND_IMAGE_OUTPUT_ROOT / f"{stand_ref}.png"
        if output_path.exists():
            summary.images_skipped_existing += 1
            continue

        try:
            root = get_stand_bundle_root(stand_ref)
        except Exception as exc:
            summary.failures.append(f"{stand_ref}: failed to find stand image bundle: {exc}")
            continue
        refs_by_root.setdefault(root, set()).add(stand_ref)

    for root in sorted(refs_by_root, key=sort_key):
        try:
            bundle = load_stand_bundle(root)
        except Exception as exc:
            summary.failures.append(f"{root}: failed to load stand image bundle: {exc}")
            continue
        summary.bundles_scanned += 1

        for stand_ref in sorted(refs_by_root[root], key=sort_key):
            try:
                image, base_only = compose_stand_image(stand_ref, bundle)
                image.save(STAND_IMAGE_OUTPUT_ROOT / f"{stand_ref}.png")
            except Exception as exc:
                summary.failures.append(f"{stand_ref}: failed to export stand image: {exc}")
                continue

            summary.images_exported += 1
            if base_only:
                summary.base_only_images_exported += 1

    return summary


def export_fullbody_stand_images(stand_ids: set[int]) -> FullbodyStandImageExportSummary:
    FULLBODY_IMAGE_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = FullbodyStandImageExportSummary(ids_found=len(stand_ids))

    for stand_id in sorted(stand_ids):
        root = get_fullbody_stand_bundle_root(stand_id)
        if root is None:
            summary.bundles_skipped_missing += 1
            continue

        exported_from_bundle = False
        for path in sorted(root.rglob("__data"), key=sort_key):
            try:
                env = UnityPy.load(str(path))
            except Exception as exc:
                summary.failures.append(f"{path}: failed to load full-body stand bundle: {exc}")
                continue

            summary.bundles_scanned += 1
            for obj in env.objects:
                if obj.type.name != "Texture2D":
                    continue

                name = obj.peek_name()
                if name is None:
                    continue

                output_path = FULLBODY_IMAGE_OUTPUT_ROOT / f"{name}.png"
                if output_path.exists():
                    summary.images_skipped_existing += 1
                    exported_from_bundle = True
                    continue

                try:
                    data = obj.read()
                    data.image.save(output_path)
                except Exception as exc:
                    summary.failures.append(
                        f"{path}:{name}: failed to export full-body stand image: {exc}"
                    )
                    continue

                summary.images_exported += 1
                exported_from_bundle = True

            if exported_from_bundle:
                break

    return summary
