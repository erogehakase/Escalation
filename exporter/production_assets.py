import os
import uuid
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from exporter.common import ASSET_ROOT


PRODUCTION_ASSET_BUNDLE_BASE_URL = "https://cdn.e-heroines.net/EthuA9vrzw/"
PRODUCTION_ASSET_PROXY_URL = "http://127.0.0.1:8118"
DOWNLOAD_TIMEOUT_SECONDS = 60
DEFAULT_DOWNLOAD_WORKERS = 6
MAX_DOWNLOAD_WORKERS = 16
DOWNLOAD_WORKERS_ENV = "RENPY_EXPORT_DOWNLOAD_WORKERS"
LOCAL_BUNDLE_DATA_NAME = "__data"


def build_production_asset_opener():
    return build_opener(
        ProxyHandler(
            {
                "http": PRODUCTION_ASSET_PROXY_URL,
                "https": PRODUCTION_ASSET_PROXY_URL,
            }
        )
    )


@dataclass(frozen=True)
class ProductionAssetDownloadResult:
    bundle_name: str
    root: Path | None
    downloaded: bool = False
    error: Exception | None = None


def get_asset_bundle_root(bundle_name: str) -> Path:
    return ASSET_ROOT / bundle_name


def get_asset_bundle_data_path(bundle_name: str) -> Path:
    return get_asset_bundle_root(bundle_name) / LOCAL_BUNDLE_DATA_NAME


def get_existing_asset_bundle_root(bundle_name: str) -> Path | None:
    root = get_asset_bundle_root(bundle_name)
    if root.is_dir() and any(root.rglob(LOCAL_BUNDLE_DATA_NAME)):
        return root
    return None


def get_production_asset_bundle_url(bundle_name: str) -> str:
    return f"{PRODUCTION_ASSET_BUNDLE_BASE_URL}{bundle_name}"


def get_download_worker_count() -> int:
    raw_value = os.environ.get(DOWNLOAD_WORKERS_ENV)
    if raw_value is None:
        return DEFAULT_DOWNLOAD_WORKERS

    try:
        worker_count = int(raw_value)
    except ValueError:
        return DEFAULT_DOWNLOAD_WORKERS

    return max(1, min(worker_count, MAX_DOWNLOAD_WORKERS))


def download_production_asset_bundle_with_result(bundle_name: str) -> ProductionAssetDownloadResult:
    existing_root = get_existing_asset_bundle_root(bundle_name)
    if existing_root is not None:
        return ProductionAssetDownloadResult(bundle_name=bundle_name, root=existing_root)

    try:
        root = download_production_asset_bundle(bundle_name)
    except Exception as exc:
        return ProductionAssetDownloadResult(bundle_name=bundle_name, root=None, error=exc)

    return ProductionAssetDownloadResult(
        bundle_name=bundle_name,
        root=root,
        downloaded=root is not None,
    )


def download_production_asset_bundles(
    bundle_names: Iterable[str],
    max_workers: int | None = None,
) -> dict[str, ProductionAssetDownloadResult]:
    unique_bundle_names = sorted(set(bundle_names))
    if not unique_bundle_names:
        return {}

    worker_count = max_workers if max_workers is not None else get_download_worker_count()
    worker_count = max(1, min(worker_count, MAX_DOWNLOAD_WORKERS, len(unique_bundle_names)))

    if worker_count == 1:
        return {
            bundle_name: download_production_asset_bundle_with_result(bundle_name)
            for bundle_name in unique_bundle_names
        }

    results: dict[str, ProductionAssetDownloadResult] = {}
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = {
            executor.submit(download_production_asset_bundle_with_result, bundle_name): bundle_name
            for bundle_name in unique_bundle_names
        }
        for future in as_completed(futures):
            bundle_name = futures[future]
            try:
                results[bundle_name] = future.result()
            except Exception as exc:
                results[bundle_name] = ProductionAssetDownloadResult(
                    bundle_name=bundle_name,
                    root=None,
                    error=exc,
                )

    return results


def download_production_asset_bundle(bundle_name: str) -> Path | None:
    """Download a production AssetBundle into the local extracted-bundle shape.

    The rest of the exporter already expects bundles under assets/<bundle>/__data.
    Production serves the same Unity bundle bytes directly at the bundle name.
    """

    existing_root = get_existing_asset_bundle_root(bundle_name)
    if existing_root is not None:
        return existing_root

    root = get_asset_bundle_root(bundle_name)
    data_path = get_asset_bundle_data_path(bundle_name)
    temp_path = data_path.with_name(f"{LOCAL_BUNDLE_DATA_NAME}.{uuid.uuid4().hex}.download")
    root.mkdir(parents=True, exist_ok=True)

    request = Request(
        get_production_asset_bundle_url(bundle_name),
        headers={"User-Agent": "RenpyExporter/1.0"},
    )

    try:
        with build_production_asset_opener().open(
            request,
            timeout=DOWNLOAD_TIMEOUT_SECONDS,
        ) as response:
            with temp_path.open("wb") as output_file:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    output_file.write(chunk)
    except HTTPError as exc:
        temp_path.unlink(missing_ok=True)
        if exc.code == 404:
            return None
        raise
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise

    temp_path.replace(data_path)
    return root
