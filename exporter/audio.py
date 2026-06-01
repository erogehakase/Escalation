import re
import shutil
import subprocess
import tempfile
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import UnityPy

from exporter.common import (
    ASSET_ROOT,
    MUSIC_OUTPUT_ROOT,
    SOUND_OUTPUT_ROOT,
    VOICE_OUTPUT_ROOT,
    sort_key,
)
from exporter.production_assets import (
    download_production_asset_bundles,
)


MUSIC_BUNDLE_PREFIX = "bundle_music_"
SOUND_BUNDLE_PREFIX = "bundle_sound_"
VOICE_BUNDLE_PREFIX = "bundle_voice_"
AUDIO_OUTPUT_SUFFIX = ".ogg"
OPUS_AUDIO_CODEC = "libopus"
OPUS_AUDIO_BITRATE = "96k"
FFMPEG_BINARY = "ffmpeg"
DEFAULT_AUDIO_CONVERSION_CONCURRENCY = 12


@dataclass(frozen=True)
class AudioExportConfig:
    label: str
    bundle_prefix: str
    output_root: Path
    allow_missing: bool = False


@dataclass
class AudioExportSummary:
    refs_found: int = 0
    bundles_scanned: int = 0
    bundles_downloaded: int = 0
    audio_exported: int = 0
    audio_skipped_existing: int = 0
    audio_skipped_missing: int = 0
    failures: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AudioClipSample:
    output_path: Path
    sample_bytes: bytes
    sample_suffix: str


@dataclass(frozen=True)
class AudioConversionJob:
    context: str
    future: Future[Path]


MUSIC_EXPORT = AudioExportConfig(
    label="music",
    bundle_prefix=MUSIC_BUNDLE_PREFIX,
    output_root=MUSIC_OUTPUT_ROOT,
)
SOUND_EXPORT = AudioExportConfig(
    label="sound",
    bundle_prefix=SOUND_BUNDLE_PREFIX,
    output_root=SOUND_OUTPUT_ROOT,
    allow_missing=True,
)
VOICE_EXPORT = AudioExportConfig(
    label="voice",
    bundle_prefix=VOICE_BUNDLE_PREFIX,
    output_root=VOICE_OUTPUT_ROOT,
    allow_missing=True,
)

VOICE_REF_RE = re.compile(r"^(?P<story>\d+)_(?P<line>\d+)$")


def get_audio_bundle_root(audio_ref: str, config: AudioExportConfig) -> Path:
    bundle_root = ASSET_ROOT / f"{config.bundle_prefix}{audio_ref.lower()}"
    if not bundle_root.is_dir():
        raise FileNotFoundError(f"{config.label.title()} bundle does not exist: {bundle_root}")
    return bundle_root


def get_voice_bundle_root(audio_ref: str) -> Path:
    match = VOICE_REF_RE.fullmatch(audio_ref)
    if match is None:
        raise ValueError(f"invalid voice ref: {audio_ref}")

    line_id = int(match.group("line"))
    bundle_root = ASSET_ROOT / f"bundle_systemvoice_{line_id // 100:05d}"
    if not bundle_root.is_dir():
        raise FileNotFoundError(f"Voice bundle does not exist: {bundle_root}")
    return bundle_root


def get_voice_clip_name(audio_ref: str) -> str:
    match = VOICE_REF_RE.fullmatch(audio_ref)
    if match is None:
        raise ValueError(f"invalid voice ref: {audio_ref}")

    line_id = int(match.group("line"))
    return f"80000_{line_id:05d}"


def get_audio_lookup_name(audio_ref: str, config: AudioExportConfig) -> str:
    if config is VOICE_EXPORT:
        return get_voice_clip_name(audio_ref)
    return audio_ref


def get_existing_audio_refs(output_root: Path) -> set[str]:
    if not output_root.exists():
        return set()
    return {
        path.stem
        for path in output_root.iterdir()
        if path.is_file() and path.suffix.lower() == AUDIO_OUTPUT_SUFFIX
    }


def get_sample(audio_ref: str, samples: dict[str, bytes], preferred_sample_name: str | None = None) -> tuple[str, bytes]:
    if preferred_sample_name is not None:
        matching_names = [
            sample_name
            for sample_name in samples
            if Path(sample_name).stem == preferred_sample_name
        ]
        if matching_names:
            sample_name = matching_names[0]
            return sample_name, samples[sample_name]

    matching_names = [
        sample_name
        for sample_name in samples
        if Path(sample_name).stem == audio_ref
    ]
    if matching_names:
        sample_name = matching_names[0]
    elif len(samples) == 1:
        sample_name = next(iter(samples))
    else:
        raise ValueError(f"no unambiguous sample found for {audio_ref}: {sorted(samples)}")

    return sample_name, samples[sample_name]


def get_ffmpeg_binary() -> str:
    ffmpeg_path = shutil.which(FFMPEG_BINARY)
    if ffmpeg_path is None:
        raise RuntimeError("ffmpeg is required to export Ogg Opus audio")
    return ffmpeg_path


def get_ffmpeg_error(exc: subprocess.CalledProcessError) -> str:
    stderr = exc.stderr.decode("utf-8", errors="replace").strip()
    if not stderr:
        return str(exc)
    return stderr[-1000:]


def run_ffmpeg_opus_transcode(
    ffmpeg_path: str,
    input_source: str,
    output_path: Path,
    input_bytes: bytes | None = None,
) -> None:
    subprocess.run(
        [
            ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            input_source,
            "-vn",
            "-map_metadata",
            "-1",
            "-c:a",
            OPUS_AUDIO_CODEC,
            "-b:a",
            OPUS_AUDIO_BITRATE,
            "-vbr",
            "on",
            "-compression_level",
            "10",
            "-f",
            "ogg",
            str(output_path),
        ],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )


def convert_sample_to_ogg_opus(sample_bytes: bytes, sample_suffix: str, output_path: Path) -> None:
    ffmpeg_path = get_ffmpeg_binary()
    input_suffix = sample_suffix or ".wav"
    if not input_suffix.startswith("."):
        input_suffix = f".{input_suffix}"

    with tempfile.TemporaryDirectory(prefix="renpy-audio-", dir="/tmp") as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        temp_output_path = temp_dir / f"{output_path.stem}{AUDIO_OUTPUT_SUFFIX}"

        try:
            run_ffmpeg_opus_transcode(
                ffmpeg_path,
                "pipe:0",
                temp_output_path,
                input_bytes=sample_bytes,
            )
        except subprocess.CalledProcessError as pipe_exc:
            temp_output_path.unlink(missing_ok=True)
            temp_input_path = temp_dir / f"source{input_suffix}"
            temp_input_path.write_bytes(sample_bytes)
            try:
                run_ffmpeg_opus_transcode(
                    ffmpeg_path,
                    str(temp_input_path),
                    temp_output_path,
                )
            except subprocess.CalledProcessError as file_exc:
                raise RuntimeError(get_ffmpeg_error(file_exc)) from file_exc
            if temp_input_path.suffix.lower() == ".wav":
                temp_input_path.unlink(missing_ok=True)
            if not temp_output_path.exists():
                raise RuntimeError(get_ffmpeg_error(pipe_exc))

        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(temp_output_path), output_path)


def save_audio_sample(sample: AudioClipSample) -> Path:
    convert_sample_to_ogg_opus(sample.sample_bytes, sample.sample_suffix, sample.output_path)
    return sample.output_path


def read_audio_clip_sample(
    audio_ref: str,
    obj: object,
    output_root: Path,
    sample_name_hint: str | None = None,
) -> AudioClipSample:
    data = obj.read()
    sample_name, sample_bytes = get_sample(audio_ref, data.samples, sample_name_hint)
    output_path = output_root / f"{audio_ref}{AUDIO_OUTPUT_SUFFIX}"
    return AudioClipSample(output_path, sample_bytes, Path(sample_name).suffix)


class AudioConversionPool:
    def __init__(self, max_workers: int = DEFAULT_AUDIO_CONVERSION_CONCURRENCY) -> None:
        self.max_workers = max(1, max_workers)
        self.executor: ThreadPoolExecutor | None = None
        self.jobs: list[AudioConversionJob] = []

    def __enter__(self) -> "AudioConversionPool":
        self.executor = ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix="audio-convert",
        )
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if self.executor is not None:
            self.executor.shutdown(wait=True)

    def submit(self, context: str, sample: AudioClipSample) -> None:
        if self.executor is None:
            raise RuntimeError("audio conversion pool has not been started")
        if len(self.jobs) >= self.max_workers:
            raise RuntimeError("audio conversion pool is full")
        self.jobs.append(
            AudioConversionJob(
                context=context,
                future=self.executor.submit(save_audio_sample, sample),
            )
        )

    def submit_with_backpressure(
        self,
        context: str,
        sample: AudioClipSample,
        summary: AudioExportSummary,
    ) -> None:
        if len(self.jobs) >= self.max_workers:
            self.finish_next(summary)
        self.submit(context, sample)

    def finish_next(self, summary: AudioExportSummary) -> None:
        jobs_by_future = {job.future: job for job in self.jobs}
        future = next(as_completed(jobs_by_future))
        job = jobs_by_future[future]
        self.jobs.remove(job)
        self.record_result(job, summary)

    def record_result(self, job: AudioConversionJob, summary: AudioExportSummary) -> None:
        try:
            job.future.result()
        except Exception as exc:
            summary.failures.append(f"{job.context}: failed to export audio: {exc}")
        else:
            summary.audio_exported += 1

    def finish(self, summary: AudioExportSummary) -> None:
        while self.jobs:
            self.finish_next(summary)


def export_audio(
    audio_refs: set[str],
    config: AudioExportConfig,
    audio_conversion_concurrency: int = DEFAULT_AUDIO_CONVERSION_CONCURRENCY,
) -> AudioExportSummary:
    config.output_root.mkdir(parents=True, exist_ok=True)
    summary = AudioExportSummary(refs_found=len(audio_refs))
    existing_refs = get_existing_audio_refs(config.output_root)
    refs_by_root: dict[Path, dict[str, str]] = {}

    for audio_ref in sorted(audio_refs, key=sort_key):
        if audio_ref in existing_refs:
            summary.audio_skipped_existing += 1
            continue

        try:
            if config is VOICE_EXPORT:
                root = get_voice_bundle_root(audio_ref)
            else:
                root = get_audio_bundle_root(audio_ref, config)
        except Exception as exc:
            if config.allow_missing:
                summary.audio_skipped_missing += 1
            else:
                summary.failures.append(f"{audio_ref}: failed to find {config.label} bundle: {exc}")
            continue
        refs_by_root.setdefault(root, {})[get_audio_lookup_name(audio_ref, config)] = audio_ref

    with AudioConversionPool(audio_conversion_concurrency) as conversions:
        for root in sorted(refs_by_root, key=sort_key):
            remaining = dict(refs_by_root[root])
            for path in sorted(root.rglob("__data"), key=sort_key):
                summary.bundles_scanned += 1
                try:
                    env = UnityPy.load(str(path))
                except Exception as exc:
                    summary.failures.append(f"{path}: failed to load {config.label} bundle: {exc}")
                    continue

                for obj in env.objects:
                    if obj.type.name != "AudioClip":
                        continue
                    name = obj.peek_name()
                    if name not in remaining:
                        continue

                    audio_ref = remaining[name]
                    try:
                        sample = read_audio_clip_sample(
                            audio_ref,
                            obj,
                            config.output_root,
                            sample_name_hint=name,
                        )
                    except Exception as exc:
                        summary.failures.append(f"{path}:{name}: failed to read audio: {exc}")
                        continue

                    conversions.submit_with_backpressure(f"{path}:{name}", sample, summary)
                    remaining.pop(name, None)

                if not remaining:
                    break

            for audio_ref in sorted(remaining, key=sort_key):
                if config.allow_missing:
                    summary.audio_skipped_missing += 1
                else:
                    summary.failures.append(f"{audio_ref}: no matching AudioClip found")

        conversions.finish(summary)

    return summary


def export_voice_bundles(
    voice_refs_by_bundle: Mapping[str, set[str]],
    audio_conversion_concurrency: int = DEFAULT_AUDIO_CONVERSION_CONCURRENCY,
) -> AudioExportSummary:
    VOICE_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = AudioExportSummary(
        refs_found=sum(len(voice_refs) for voice_refs in voice_refs_by_bundle.values())
    )
    existing_refs = get_existing_audio_refs(VOICE_OUTPUT_ROOT)
    pending_refs_by_bundle: dict[str, list[str]] = {}
    refs_by_root: dict[Path, dict[str, str]] = {}

    for bundle_name in sorted(voice_refs_by_bundle, key=sort_key):
        voice_refs = voice_refs_by_bundle[bundle_name]
        pending_refs = [
            voice_ref
            for voice_ref in sorted(voice_refs, key=sort_key)
            if voice_ref not in existing_refs
        ]
        summary.audio_skipped_existing += len(voice_refs) - len(pending_refs)
        if not pending_refs:
            continue

        pending_refs_by_bundle[bundle_name] = pending_refs

    bundle_results = download_production_asset_bundles(pending_refs_by_bundle)
    summary.bundles_downloaded += sum(
        1 for result in bundle_results.values() if result.downloaded
    )

    for bundle_name in sorted(pending_refs_by_bundle, key=sort_key):
        pending_refs = pending_refs_by_bundle[bundle_name]
        result = bundle_results[bundle_name]
        if result.root is None:
            summary.audio_skipped_missing += len(pending_refs)
            if result.error is not None:
                summary.failures.append(
                    f"{bundle_name}: failed to find voice bundle: {result.error}"
                )
            continue

        for voice_ref in pending_refs:
            refs_by_root.setdefault(result.root, {})[voice_ref] = voice_ref

    with AudioConversionPool(audio_conversion_concurrency) as conversions:
        for root in sorted(refs_by_root, key=sort_key):
            remaining = dict(refs_by_root[root])
            for path in sorted(root.rglob("__data"), key=sort_key):
                summary.bundles_scanned += 1
                try:
                    env = UnityPy.load(str(path))
                except Exception as exc:
                    summary.failures.append(f"{path}: failed to load voice bundle: {exc}")
                    continue

                for obj in env.objects:
                    if obj.type.name != "AudioClip":
                        continue

                    name = obj.peek_name()
                    if name not in remaining:
                        continue

                    audio_ref = remaining[name]
                    try:
                        sample = read_audio_clip_sample(
                            audio_ref,
                            obj,
                            VOICE_OUTPUT_ROOT,
                            sample_name_hint=name,
                        )
                    except Exception as exc:
                        summary.failures.append(f"{path}:{name}: failed to read audio: {exc}")
                        continue

                    conversions.submit_with_backpressure(f"{path}:{name}", sample, summary)
                    remaining.pop(name, None)

                if not remaining:
                    break

            for audio_ref in sorted(remaining, key=sort_key):
                summary.audio_skipped_missing += 1

        conversions.finish(summary)

    return summary


def export_music(
    music_refs: set[str],
    audio_conversion_concurrency: int = DEFAULT_AUDIO_CONVERSION_CONCURRENCY,
) -> AudioExportSummary:
    return export_audio(music_refs, MUSIC_EXPORT, audio_conversion_concurrency)


def export_sounds(
    sound_refs: set[str],
    audio_conversion_concurrency: int = DEFAULT_AUDIO_CONVERSION_CONCURRENCY,
) -> AudioExportSummary:
    return export_audio(sound_refs, SOUND_EXPORT, audio_conversion_concurrency)


def export_voices(
    voice_refs_by_bundle: Mapping[str, set[str]],
    audio_conversion_concurrency: int = DEFAULT_AUDIO_CONVERSION_CONCURRENCY,
) -> AudioExportSummary:
    return export_voice_bundles(voice_refs_by_bundle, audio_conversion_concurrency)
