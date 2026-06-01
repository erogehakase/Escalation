from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import socket
import subprocess
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal

from .models import Scenario
from .renpy_writer import lazy_scene_body_rel_path


DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_OPENROUTER_URL = "https://openrouter.ai"
DEFAULT_RENPY_COMMAND = "renpy"
DEFAULT_CACHE_DIR = Path("translations/cache")
DEFAULT_OPENROUTER_API_KEY_PATH = Path("keys/openrouter_api_key")
MIN_RENPY_OPEN_FILES = 8192
SKELETON_CACHE_VERSION = "2026-05-27-v1"
SUPPORTED_LANGUAGES = {"english", "schinese"}
SUPPORTED_TRANSLATION_PROVIDERS = {"ollama", "openrouter"}

LANGUAGE_LABELS = {
    "english": "English",
    "schinese": "Simplified Chinese",
}

LANGUAGE_FONT_OVERRIDES = {
    "schinese": {
        "text_font": "NotoSansSC-Regular.ttf",
        "name_text_font": "NotoSansSC-Regular.ttf",
        "interface_text_font": "NotoSansSC-Regular.ttf",
        "button_text_font": "NotoSansSC-Regular.ttf",
        "choice_button_text_font": "NotoSansSC-Regular.ttf",
    }
}

NAME_CONNECTORS = {
    "english": " & ",
    "schinese": "＆",
}


@dataclass(frozen=True)
class TranslationOptions:
    languages: tuple[str, ...]
    provider: Literal["ollama", "openrouter"]
    model: str
    ollama_url: str = DEFAULT_OLLAMA_URL
    openrouter_url: str = DEFAULT_OPENROUTER_URL
    openrouter_api_key_path: Path = DEFAULT_OPENROUTER_API_KEY_PATH
    cache_dir: Path = DEFAULT_CACHE_DIR
    overrides_dir: Path = Path("translations/overrides")
    renpy_command: str = DEFAULT_RENPY_COMMAND
    dialogue_character_id: int | None = None
    batch_size: int = 12
    parallel_batches: int = 1


@dataclass(frozen=True)
class TranslationItem:
    key: str
    source: str
    kind: Literal["name", "dialogue", "string"]
    speaker: str | None = None


@dataclass(frozen=True)
class OllamaUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass(frozen=True)
class OllamaChatResult:
    content: str
    usage: OllamaUsage = OllamaUsage()


class OllamaUsageTracker:
    def __init__(self, client: Any) -> None:
        self.client = client
        self.usage = OllamaUsage()
        self._lock = threading.Lock()

    def chat(self, messages: list[dict[str, str]]) -> str:
        return self.chat_with_usage(messages).content

    def chat_with_usage(self, messages: list[dict[str, str]]) -> OllamaChatResult:
        result = _client_chat_with_usage(self.client, messages)
        with self._lock:
            self.usage = OllamaUsage(
                prompt_tokens=self.usage.prompt_tokens + result.usage.prompt_tokens,
                completion_tokens=self.usage.completion_tokens
                + result.usage.completion_tokens,
            )
        return result


@dataclass(frozen=True)
class LineReplacement:
    line_index: int
    source: str
    kind: Literal["dialogue", "string"]
    speaker_var: str | None = None
    comment_path: str | None = None


class OllamaTranslationError(RuntimeError):
    pass


class ContentFilteredError(OllamaTranslationError):
    pass


class OllamaClient:
    def __init__(self, *, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    def chat(self, messages: list[dict[str, str]]) -> str:
        return self.chat_with_usage(messages).content

    def chat_with_usage(self, messages: list[dict[str, str]]) -> OllamaChatResult:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {"temperature": 0},
        }
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                body = json.loads(response.read().decode("utf-8"))
        except socket.timeout as exc:
            raise OllamaTranslationError(
                f"Ollama request timed out (model={self.model}, "
                f"url={self.base_url}/api/chat): {exc}"
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, socket.timeout):
                raise OllamaTranslationError(
                    f"Ollama request timed out (model={self.model}, "
                    f"url={self.base_url}/api/chat): {exc.reason}"
                ) from exc
            raise OllamaTranslationError(f"Unable to reach Ollama: {exc}") from exc
        except http.client.RemoteDisconnected as exc:
            raise OllamaTranslationError(
                f"Ollama closed the connection without a response (model={self.model})"
            ) from exc
        except json.JSONDecodeError as exc:
            raise OllamaTranslationError("Ollama returned invalid JSON") from exc

        content = body.get("message", {}).get("content")
        if not isinstance(content, str):
            raise OllamaTranslationError("Ollama response did not contain a message")
        return OllamaChatResult(
            content=content,
            usage=OllamaUsage(
                prompt_tokens=_coerce_ollama_count(body.get("prompt_eval_count")),
                completion_tokens=_coerce_ollama_count(body.get("eval_count")),
            ),
        )


class OpenRouterClient:
    def __init__(self, *, base_url: str, api_key: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def chat(self, messages: list[dict[str, str]]) -> str:
        return self.chat_with_usage(messages).content

    def chat_with_usage(self, messages: list[dict[str, str]]) -> OllamaChatResult:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "temperature": 0,
            "reasoning": {"effort": "none"},
        }
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/v1/chat/completions",
            data=data,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                body = json.loads(response.read().decode("utf-8"))
        except socket.timeout as exc:
            raise OllamaTranslationError(
                f"OpenRouter request timed out (model={self.model}, "
                f"url={self.base_url}/api/v1/chat/completions): {exc}"
            ) from exc
        except urllib.error.HTTPError as exc:
            raise OllamaTranslationError(
                f"OpenRouter returned {_format_http_error(exc)}"
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, socket.timeout):
                raise OllamaTranslationError(
                    f"OpenRouter request timed out (model={self.model}, "
                    f"url={self.base_url}/api/v1/chat/completions): {exc.reason}"
                ) from exc
            raise OllamaTranslationError(f"Unable to reach OpenRouter: {exc}") from exc
        except http.client.RemoteDisconnected as exc:
            raise OllamaTranslationError(
                f"OpenRouter closed the connection without a response (model={self.model})"
            ) from exc
        except json.JSONDecodeError as exc:
            raise OllamaTranslationError("OpenRouter returned invalid JSON") from exc

        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise OllamaTranslationError("OpenRouter response did not contain choices")
        choice = choices[0] if isinstance(choices[0], dict) else {}
        finish_reason = choice.get("finish_reason")
        message = choice.get("message") if choice else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            if finish_reason == "content_filter":
                raise ContentFilteredError(
                    "OpenRouter content filter blocked the response"
                )
            raise OllamaTranslationError(
                "OpenRouter response did not contain a message"
            )
        usage = body.get("usage", {})
        if not isinstance(usage, dict):
            usage = {}
        return OllamaChatResult(
            content=content,
            usage=OllamaUsage(
                prompt_tokens=_coerce_token_count(usage.get("prompt_tokens")),
                completion_tokens=_coerce_token_count(usage.get("completion_tokens")),
            ),
        )


def _format_http_error(exc: urllib.error.HTTPError) -> str:
    message = f"HTTP Error {exc.code}: {exc.reason}"
    try:
        body = exc.read().decode("utf-8", errors="replace").strip()
    except OSError:
        body = ""
    if not body:
        return message
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        detail = body
    else:
        detail = _extract_error_detail(parsed) or body
    detail = " ".join(detail.split())
    if len(detail) > 500:
        detail = f"{detail[:497]}..."
    return f"{message}: {detail}"


def _extract_error_detail(value: Any) -> str | None:
    if isinstance(value, dict):
        error = value.get("error")
        if isinstance(error, dict):
            for key in ("message", "metadata", "code"):
                detail = _extract_error_detail(error.get(key))
                if detail:
                    return detail
        for key in ("message", "detail", "error"):
            detail = _extract_error_detail(value.get(key))
            if detail:
                return detail
    if isinstance(value, str):
        return value
    return None


def _client_chat_with_usage(
    client: Any,
    messages: list[dict[str, str]],
) -> OllamaChatResult:
    chat_with_usage = getattr(client, "chat_with_usage", None)
    if callable(chat_with_usage):
        result = chat_with_usage(messages)
        if isinstance(result, OllamaChatResult):
            return result
        if isinstance(result, str):
            return OllamaChatResult(content=result)
    content = client.chat(messages)
    if isinstance(content, str):
        return OllamaChatResult(content=content)
    if isinstance(content, tuple) and len(content) == 2:
        text, usage = content
        if isinstance(text, str) and isinstance(usage, OllamaUsage):
            return OllamaChatResult(content=text, usage=usage)
    raise OllamaTranslationError("Ollama client did not return text content")


def _coerce_ollama_count(value: Any) -> int:
    if isinstance(value, int) and value >= 0:
        return value
    return 0


def _coerce_token_count(value: Any) -> int:
    if isinstance(value, int) and value >= 0:
        return value
    return 0


class TranslationCache:
    def __init__(self, root: Path, *, language: str) -> None:
        self.root = root / language
        self.language = language
        self._lock = threading.Lock()
        self.root.mkdir(parents=True, exist_ok=True)

    def get(self, item: TranslationItem) -> str | None:
        canonical_path = self._path(item)
        if canonical_path.is_file():
            try:
                data = json.loads(canonical_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = None
            if self._valid_data(data, item.source):
                cleaned = self._translation_from_data(data, item.source)
                if cleaned is not None:
                    translation, changed = cleaned
                    if changed:
                        self.set(item, translation)
                    return translation

        candidate = self._best_candidate(item.kind, item.source)
        if candidate is None:
            return None
        legacy_path, data = candidate
        cleaned = self._translation_from_data(data, item.source)
        if cleaned is None:
            return None
        translation, _ = cleaned
        with self._lock:
            self._write_source_entry(
                item.kind,
                item.source,
                translation,
                speaker=item.speaker,
            )
            if legacy_path != canonical_path:
                try:
                    legacy_path.unlink()
                except OSError:
                    pass
        return translation

    def _path(self, item: TranslationItem) -> Path:
        return self._path_for_root(
            self.root, item.kind, item.source, speaker=item.speaker
        )

    def _path_for_root(
        self,
        root: Path,
        kind: str,
        source: str,
        *,
        speaker: str | None = None,
    ) -> Path:
        key: dict[str, Any] = {"source": source}
        if speaker is not None:
            key["speaker"] = speaker
        digest = _hash_json(key)
        return root / kind / f"{digest}.json"

    def _best_candidate(
        self, kind: str, source: str
    ) -> tuple[Path, dict[str, Any]] | None:
        candidates: list[tuple[float, str, Path, dict[str, Any]]] = []
        kind_root = self.root / kind
        if not kind_root.is_dir():
            return None
        for path in kind_root.rglob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                stat = path.stat()
            except (OSError, json.JSONDecodeError):
                continue
            if self._valid_data(data, source):
                candidates.append((stat.st_mtime, path.as_posix(), path, data))
        if not candidates:
            return None
        _, _, path, data = max(
            candidates, key=lambda candidate: (candidate[0], candidate[1])
        )
        return path, data

    def _translation_from_data(
        self,
        data: Any,
        source: str,
    ) -> tuple[str, bool] | None:
        if not self._valid_data(data, source):
            return None
        translation = data.get("translation")
        if not isinstance(translation, str):
            return None
        cleaned = _clean_cached_translation(source, translation, self.language)
        if cleaned is None:
            return None
        return cleaned

    def _valid_data(self, data: Any, source: str) -> bool:
        return (
            isinstance(data, dict)
            and data.get("source") == source
            and isinstance(data.get("translation"), str)
        )

    def _write_source_entry(
        self,
        kind: str,
        source: str,
        translation: str,
        *,
        speaker: str | None = None,
    ) -> None:
        path = self._path_for_root(self.root, kind, source, speaker=speaker)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"source": source, "translation": translation}
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def set(self, item: TranslationItem, translation: str) -> None:
        translation = _normalize_translation_for_source(item.source, translation)
        with self._lock:
            self._write_source_entry(
                item.kind,
                item.source,
                translation,
                speaker=item.speaker,
            )


class ScenarioDialogueCache:
    def __init__(
        self,
        *,
        cache: TranslationCache,
        tl_dir: Path,
        path: Path,
    ) -> None:
        self.cache = cache
        self._lock = threading.Lock()
        self.rel_path = path.relative_to(tl_dir)
        self.cache_path = (
            self.cache.root / "dialogue" / self.rel_path.with_suffix(".json")
        )
        self.data = self._load()

    def get(self, item: TranslationItem) -> str | None:
        key = self._entry_key(item)
        entry = self.data["entries"].get(key)
        if entry is None and item.speaker:
            entry = self.data["entries"].get(item.source)
        if not isinstance(entry, dict):
            return None
        translation = entry.get("translation")
        if not isinstance(translation, str):
            return None
        cleaned = _clean_cached_translation(
            item.source, translation, self.cache.language
        )
        if cleaned is None:
            return None
        translation, changed = cleaned
        if changed or (entry is not self.data["entries"].get(key)):
            entry_update: dict[str, str] = {
                "source": item.source,
                "translation": translation,
            }
            if item.speaker:
                entry_update["speaker"] = item.speaker
            with self._lock:
                self.data["entries"][key] = entry_update
                self._write()
        return translation

    def set(self, item: TranslationItem, translation: str) -> None:
        translation = _normalize_translation_for_source(item.source, translation)
        key = self._entry_key(item)
        entry: dict[str, str] = {"source": item.source, "translation": translation}
        if item.speaker is not None:
            entry["speaker"] = item.speaker
        with self._lock:
            self.data["entries"][key] = entry
            self._write()

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict) and self._valid_data(data):
            if self._migrate_entries(data):
                self._write_data(data)
            return data
        return {"entries": {}}

    def _valid_data(self, data: Any) -> bool:
        return isinstance(data, dict) and isinstance(data.get("entries"), dict)

    def _write(self) -> None:
        self._write_data(self.data)

    def _write_data(self, data: dict[str, Any]) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def _entry_key(self, item: TranslationItem) -> str:
        return item.source

    def _migrate_entries(self, data: dict[str, Any]) -> bool:
        entries = data.get("entries")
        if not isinstance(entries, dict):
            return False

        migrated: dict[str, dict[str, str]] = {}
        changed = False
        for key, value in entries.items():
            if isinstance(value, str):
                source = key
                translation = value
                speaker = None
            elif isinstance(value, dict):
                source = value.get("source")
                translation = value.get("translation")
                speaker = value.get("speaker")
                if not isinstance(speaker, str):
                    speaker = None
            else:
                changed = True
                continue
            if not isinstance(source, str) or not isinstance(translation, str):
                changed = True
                continue
            entry: dict[str, str] = {"source": source, "translation": translation}
            if speaker is not None:
                entry["speaker"] = speaker
            new_key = source
            migrated[new_key] = entry
            if key != new_key or not (
                isinstance(value, dict)
                and set(value.keys()) <= {"source", "translation", "speaker"}
            ):
                changed = True
        if changed:
            data["entries"] = migrated
        return changed


_RPY_STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"')
_JAPANESE_KANA_RE = re.compile(r"[\u3040-\u30ff]")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_DIALOGUE_LINE_RE = re.compile(
    r"^(?P<indent>\s*)(?:(?P<speaker>[A-Za-z_]\w*)\s+)?"
    r'(?P<literal>"(?:\\.|[^"\\])*")(?P<tail>\s*)$'
)
_OLD_LINE_RE = re.compile(r'^(?P<indent>\s*)old\s+(?P<literal>"(?:\\.|[^"\\])*")\s*$')
_NEW_LINE_RE = re.compile(r'^(?P<indent>\s*)new\s+(?P<literal>"(?:\\.|[^"\\])*")\s*$')


def generate_translations(
    *,
    project_dir: Path,
    game_dir: Path,
    char_map: dict[str, str],
    scenarios: list[Scenario] | None = None,
    options: TranslationOptions,
) -> OllamaUsage:
    invalid = sorted(set(options.languages) - SUPPORTED_LANGUAGES)
    if invalid:
        raise ValueError(f"Unsupported translation language(s): {', '.join(invalid)}")

    client = OllamaUsageTracker(_build_translation_client(options))

    for language in options.languages:
        _prepare_renpy_translation_skeleton(
            project_dir=project_dir,
            game_dir=game_dir,
            language=language,
            renpy_command=options.renpy_command,
            cache_dir=options.cache_dir,
        )
        _clean_generated_translation_scene_dir(game_dir / "tl" / language)
        _write_language_font_overrides(game_dir, language)

        print(f"Translating names for {language}...")
        cache = TranslationCache(options.cache_dir, language=language)
        overrides = _load_overrides(options.overrides_dir, language)
        glossary = _build_name_glossary(
            names=char_map.keys(),
            language=language,
            client=client,
            cache=cache,
            overrides=overrides,
            batch_size=options.batch_size,
            parallel_batches=options.parallel_batches,
        )

        reverse_char_map = {var: name for name, var in char_map.items()}
        print(f"Filling Ren'Py translation files for {language}...")
        _fill_translation_files(
            tl_dir=game_dir / "tl" / language,
            language=language,
            client=client,
            cache=cache,
            overrides=overrides,
            glossary=glossary,
            reverse_char_map=reverse_char_map,
            dialogue_character_id=options.dialogue_character_id,
            batch_size=options.batch_size,
            parallel_batches=options.parallel_batches,
        )
        if scenarios is not None:
            print(f"Writing lazy scenario translations for {language}...")
            _write_lazy_scene_translations(
                game_dir=game_dir,
                scenarios=scenarios,
                language=language,
                client=client,
                cache=cache,
                overrides=overrides,
                glossary=glossary,
                reverse_char_map=reverse_char_map,
                dialogue_character_id=options.dialogue_character_id,
                batch_size=options.batch_size,
                parallel_batches=options.parallel_batches,
            )
    return client.usage


def _write_language_font_overrides(game_dir: Path, language: str) -> None:
    font_overrides = LANGUAGE_FONT_OVERRIDES.get(language)
    if not font_overrides:
        return

    lines = [f"translate {language} python:"]
    for name, font in font_overrides.items():
        lines.append(f'    gui.{name} = "{font}"')
    text = "\n".join(lines) + "\n"

    path = game_dir / "tl" / language / "fonts.rpy"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    path.write_text(text, encoding="utf-8")


def _prepare_renpy_translation_skeleton(
    *,
    project_dir: Path,
    game_dir: Path,
    language: str,
    renpy_command: str,
    cache_dir: Path,
) -> None:
    source_hash = _renpy_source_hash(game_dir)
    tl_dir = game_dir / "tl" / language
    manifest_path = _renpy_skeleton_manifest_path(cache_dir, language)
    if _renpy_skeleton_cache_current(
        manifest_path=manifest_path,
        language=language,
        source_hash=source_hash,
        tl_dir=tl_dir,
    ):
        print(
            f"Ren'Py translation skeleton for {language} is current; skipping generation."
        )
        return

    print(f"Generating Ren'Py translation skeleton for {language}...")
    _run_renpy_translate(project_dir, language, renpy_command)
    _clean_generated_translation_scene_dir(tl_dir)
    _write_renpy_skeleton_manifest(
        manifest_path=manifest_path,
        language=language,
        source_hash=source_hash,
        skeleton_files=_renpy_tl_files(tl_dir),
    )


def _run_renpy_translate(project_dir: Path, language: str, renpy_command: str) -> None:
    try:
        subprocess.run(
            [renpy_command, str(project_dir), "translate", language, "--no-todo"],
            check=True,
            preexec_fn=_raise_open_file_limit if os.name == "posix" else None,
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"Ren'Py failed to generate translation files for {language}"
        ) from exc


def _clean_generated_translation_scene_dir(tl_dir: Path) -> None:
    scenes_dir = tl_dir / "scenes"
    if not scenes_dir.exists():
        return
    for path in scenes_dir.rglob("*"):
        if path.is_file() and path.suffix in {".rpy", ".rpyc"}:
            path.unlink()
    for path in sorted(scenes_dir.rglob("*"), reverse=True):
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass
    try:
        scenes_dir.rmdir()
    except OSError:
        pass


def _renpy_skeleton_manifest_path(cache_dir: Path, language: str) -> Path:
    return cache_dir / language / "renpy_skeleton.json"


def _renpy_skeleton_cache_current(
    *,
    manifest_path: Path,
    language: str,
    source_hash: str,
    tl_dir: Path,
) -> bool:
    if not tl_dir.is_dir():
        return False
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not (
        data.get("version") == SKELETON_CACHE_VERSION
        and data.get("language") == language
        and data.get("source_hash") == source_hash
    ):
        return False
    skeleton_files = data.get("skeleton_files")
    if not isinstance(skeleton_files, list) or not skeleton_files:
        return False
    return all(
        isinstance(rel_path, str) and (tl_dir / rel_path).is_file()
        for rel_path in skeleton_files
    )


def _write_renpy_skeleton_manifest(
    *,
    manifest_path: Path,
    language: str,
    source_hash: str,
    skeleton_files: list[str],
) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "version": SKELETON_CACHE_VERSION,
        "language": language,
        "source_hash": source_hash,
        "skeleton_files": skeleton_files,
    }
    manifest_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _renpy_source_hash(game_dir: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(game_dir.rglob("*.rpy")):
        rel_path = path.relative_to(game_dir)
        if "tl" in rel_path.parts:
            continue
        rel_string = rel_path.as_posix()
        digest.update(rel_string.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
        digest.update(b"\0")
    return digest.hexdigest()


def _renpy_tl_files(tl_dir: Path) -> list[str]:
    return sorted(path.relative_to(tl_dir).as_posix() for path in tl_dir.rglob("*.rpy"))


def _raise_open_file_limit() -> None:
    try:
        import resource
    except ImportError:
        return

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if hard == resource.RLIM_INFINITY:
        target = max(soft, MIN_RENPY_OPEN_FILES)
    else:
        target = min(max(soft, MIN_RENPY_OPEN_FILES), hard)
    if target > soft:
        resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))


def _build_name_glossary(
    *,
    names: Any,
    language: str,
    client: OllamaClient,
    cache: TranslationCache,
    overrides: dict[str, dict[str, str]],
    batch_size: int,
    parallel_batches: int = 1,
) -> dict[str, str]:
    atomic_names: set[str] = set()
    all_names = sorted({name for name in names if name})
    for name in all_names:
        for part in _split_compound_name(name):
            atomic_names.add(part)

    glossary: dict[str, str] = dict(overrides.get("terms", {}))
    pending: list[TranslationItem] = []
    for source in sorted(atomic_names):
        override = overrides["names"].get(source)
        if override is not None:
            glossary[source] = override
            continue
        cached = cache.get(TranslationItem(source, source, "name"))
        if cached is not None:
            glossary[source] = cached
            continue
        if source in {"？？？", "？？？？？"}:
            glossary[source] = "???"
            continue
        pending.append(TranslationItem(source, source, "name"))

    def cache_name(item: TranslationItem, translation: str) -> None:
        cache.set(item, translation)

    _translate_pending(
        pending,
        language=language,
        client=client,
        glossary={},
        batch_size=batch_size,
        parallel_batches=parallel_batches,
        on_translation=cache_name,
    )
    for item in pending:
        cached = cache.get(item)
        if cached is not None:
            glossary[item.source] = cached

    connector = NAME_CONNECTORS[language]
    for name in all_names:
        parts = _split_compound_name(name)
        if len(parts) > 1:
            glossary[name] = connector.join(glossary.get(part, part) for part in parts)
        else:
            glossary[name] = glossary.get(name, name)
    return glossary


def _fill_translation_files(
    *,
    tl_dir: Path,
    language: str,
    client: OllamaClient,
    cache: TranslationCache,
    overrides: dict[str, dict[str, str]],
    glossary: dict[str, str],
    reverse_char_map: dict[str, str],
    dialogue_character_id: int | None,
    batch_size: int,
    parallel_batches: int = 1,
) -> None:
    for path in sorted(tl_dir.rglob("*.rpy")):
        raw_text = path.read_text(encoding="utf-8-sig")
        repaired_text = _repair_physical_newlines_in_rpy_strings(raw_text)
        lines = repaired_text.splitlines()
        replacements = _collect_replacements(lines, language=language)
        if not replacements:
            if repaired_text != raw_text:
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            continue

        line_updates: dict[int, str] = {}
        pending: list[TranslationItem] = []
        pending_by_key: dict[str, list[LineReplacement]] = {}
        pending_by_source: dict[str, TranslationItem] = {}
        scenario_dialogue_cache = ScenarioDialogueCache(
            cache=cache,
            tl_dir=tl_dir,
            path=path,
        )

        for replacement in replacements:
            if (
                replacement.kind == "dialogue"
                and dialogue_character_id is not None
                and not _is_character_dialogue_file(path, dialogue_character_id)
            ):
                continue
            if replacement.kind == "string" and not _is_game_string(replacement):
                continue
            source = replacement.source
            line_updates[replacement.line_index] = source
            translated = _override_for(overrides, replacement.kind, source)
            if translated is None and source in glossary:
                translated = glossary[source]
            if translated is None:
                speaker = (
                    reverse_char_map.get(replacement.speaker_var or "")
                    if replacement.speaker_var
                    else None
                )
                item = TranslationItem(
                    _hash_json(
                        {
                            "path": str(path),
                            "line": replacement.line_index,
                            "source": source,
                            "kind": replacement.kind,
                        }
                    ),
                    source,
                    replacement.kind,
                    speaker=speaker,
                )
                cached = _get_cached_file_translation(
                    item=item,
                    cache=cache,
                    scenario_dialogue_cache=scenario_dialogue_cache,
                )
                if cached is not None:
                    translated = cached
                else:
                    existing_item = pending_by_source.get(item.source)
                    if existing_item is None:
                        pending.append(item)
                        pending_by_source[item.source] = item
                        pending_by_key[item.key] = [replacement]
                    else:
                        pending_by_key[existing_item.key].append(replacement)

            if translated is not None:
                line_updates[replacement.line_index] = (
                    _normalize_translation_for_source(source, translated)
                )

        def cache_file_translation(item: TranslationItem, translation: str) -> None:
            if item.kind == "dialogue":
                scenario_dialogue_cache.set(item, translation)
            else:
                cache.set(item, translation)

        _translate_pending(
            pending,
            language=language,
            client=client,
            glossary=glossary,
            batch_size=batch_size,
            parallel_batches=parallel_batches,
            on_translation=cache_file_translation,
        )
        for item in pending:
            translated = _get_cached_file_translation(
                item=item,
                cache=cache,
                scenario_dialogue_cache=scenario_dialogue_cache,
            )
            if translated is None:
                continue
            for replacement in pending_by_key[item.key]:
                line_updates[replacement.line_index] = (
                    _normalize_translation_for_source(replacement.source, translated)
                )

        if not line_updates and repaired_text == raw_text:
            continue

        for line_index, translated in line_updates.items():
            lines[line_index] = _replace_first_rpy_string(lines[line_index], translated)
        updated_text = "\n".join(lines) + "\n"
        if updated_text != raw_text:
            path.write_text(updated_text, encoding="utf-8")


def _write_lazy_scene_translations(
    *,
    game_dir: Path,
    scenarios: list[Scenario],
    language: str,
    client: OllamaClient,
    cache: TranslationCache,
    overrides: dict[str, dict[str, str]],
    glossary: dict[str, str],
    reverse_char_map: dict[str, str],
    dialogue_character_id: int | None,
    batch_size: int,
    parallel_batches: int = 1,
) -> None:
    base_dir = game_dir / "metadata" / "lazy_scenes" / "base"
    output_dir = game_dir / "metadata" / "lazy_scenes" / language
    if not base_dir.is_dir():
        raise RuntimeError(
            f"Lazy scene bodies were not found at {base_dir}. Run main.py first."
        )

    if dialogue_character_id is None:
        _clean_lazy_translation_dir(output_dir)

    written = 0
    missing: list[str] = []
    for scenario in sorted(scenarios, key=lambda item: item.filename):
        if dialogue_character_id is not None and not _is_character_dialogue_label(
            scenario.filename, dialogue_character_id
        ):
            continue

        rel_path = lazy_scene_body_rel_path(scenario.filename)
        base_path = base_dir / rel_path
        if not base_path.is_file():
            missing.append(base_path.as_posix())
            continue

        raw_text = base_path.read_text(encoding="utf-8-sig")
        translated_text = _translate_lazy_scene_body(
            raw_text=raw_text,
            base_dir=base_dir,
            base_path=base_path,
            language=language,
            client=client,
            cache=cache,
            overrides=overrides,
            glossary=glossary,
            reverse_char_map=reverse_char_map,
            batch_size=batch_size,
            parallel_batches=parallel_batches,
        )
        if translated_text == raw_text:
            continue

        output_path = output_dir / rel_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(translated_text, encoding="utf-8")
        written += 1

    if missing:
        preview = "\n".join(f"  - {path}" for path in missing[:10])
        extra = ""
        if len(missing) > 10:
            extra = f"\n  ... and {len(missing) - 10} more"
        raise RuntimeError(f"Missing lazy scene body files:\n{preview}{extra}")

    print(f"Wrote {written} lazy scenario translation files for {language}.")


def _translate_lazy_scene_body(
    *,
    raw_text: str,
    base_dir: Path,
    base_path: Path,
    language: str,
    client: OllamaClient,
    cache: TranslationCache,
    overrides: dict[str, dict[str, str]],
    glossary: dict[str, str],
    reverse_char_map: dict[str, str],
    batch_size: int,
    parallel_batches: int,
) -> str:
    repaired_text = _repair_physical_newlines_in_rpy_strings(raw_text)
    lines = repaired_text.splitlines()
    replacements = _collect_lazy_scene_replacements(lines)
    if not replacements:
        return "\n".join(lines) + "\n" if repaired_text != raw_text else raw_text

    line_updates: dict[int, str] = {}
    pending: list[TranslationItem] = []
    pending_by_key: dict[str, list[LineReplacement]] = {}
    pending_by_source: dict[str, TranslationItem] = {}
    scenario_dialogue_cache = ScenarioDialogueCache(
        cache=cache,
        tl_dir=base_dir,
        path=base_path,
    )

    for replacement in replacements:
        source = replacement.source
        translated = _override_for(overrides, replacement.kind, source)
        if translated is None and source in glossary:
            translated = glossary[source]
        if translated is None:
            speaker = (
                reverse_char_map.get(replacement.speaker_var or "")
                if replacement.speaker_var
                else None
            )
            item = TranslationItem(
                _hash_json(
                    {
                        "path": str(base_path),
                        "line": replacement.line_index,
                        "source": source,
                        "kind": replacement.kind,
                    }
                ),
                source,
                replacement.kind,
                speaker=speaker,
            )
            cached = scenario_dialogue_cache.get(item)
            if cached is not None:
                translated = cached
            else:
                existing_item = pending_by_source.get(item.source)
                if existing_item is None:
                    pending.append(item)
                    pending_by_source[item.source] = item
                    pending_by_key[item.key] = [replacement]
                else:
                    pending_by_key[existing_item.key].append(replacement)

        if translated is not None:
            line_updates[replacement.line_index] = (
                _normalize_translation_for_source(source, translated)
            )

    def cache_file_translation(item: TranslationItem, translation: str) -> None:
        scenario_dialogue_cache.set(item, translation)

    _translate_pending(
        pending,
        language=language,
        client=client,
        glossary=glossary,
        batch_size=batch_size,
        parallel_batches=parallel_batches,
        on_translation=cache_file_translation,
    )
    for item in pending:
        translated = scenario_dialogue_cache.get(item)
        if translated is None:
            continue
        for replacement in pending_by_key[item.key]:
            line_updates[replacement.line_index] = (
                _normalize_translation_for_source(replacement.source, translated)
            )

    if not line_updates and repaired_text == raw_text:
        return raw_text

    for line_index, translated in line_updates.items():
        lines[line_index] = _replace_first_rpy_string(lines[line_index], translated)
    return "\n".join(lines) + "\n"


def _collect_lazy_scene_replacements(lines: list[str]) -> list[LineReplacement]:
    replacements: list[LineReplacement] = []
    for idx, line in enumerate(lines):
        line_match = _DIALOGUE_LINE_RE.match(line)
        if not line_match:
            continue
        speaker = line_match.group("speaker")
        if speaker == "voice":
            continue
        replacements.append(
            LineReplacement(
                line_index=idx,
                source=_load_rpy_string(line_match.group("literal")),
                kind="dialogue",
                speaker_var=speaker,
            )
        )
    return replacements


def _clean_lazy_translation_dir(output_dir: Path) -> None:
    if not output_dir.exists():
        return
    for path in output_dir.rglob("*.txt"):
        if path.is_file():
            path.unlink()
    for path in sorted(output_dir.rglob("*"), reverse=True):
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass


def _get_cached_file_translation(
    *,
    item: TranslationItem,
    cache: TranslationCache,
    scenario_dialogue_cache: ScenarioDialogueCache,
) -> str | None:
    if item.kind == "dialogue":
        return scenario_dialogue_cache.get(item)
    return cache.get(item)


def _collect_replacements(lines: list[str], *, language: str) -> list[LineReplacement]:
    replacements: list[LineReplacement] = []
    in_strings = False
    last_comment_path: str | None = None
    last_comment_source: str | None = None
    last_comment_speaker: str | None = None
    pending_old: tuple[str, str | None] | None = None

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("translate ") and stripped.endswith(" strings:"):
            in_strings = True
            pending_old = None
            continue
        if stripped.startswith("translate ") and not stripped.endswith(" strings:"):
            in_strings = False
            pending_old = None
            last_comment_source = None
            last_comment_speaker = None
            continue

        if stripped.startswith("#"):
            comment = stripped[1:].strip()
            if comment.startswith("game/") or comment.startswith("renpy/"):
                last_comment_path = comment.split(":", 1)[0]
            else:
                parsed = _parse_dialogue_text(comment)
                if parsed and parsed[0] != "voice":
                    last_comment_speaker, last_comment_source = parsed
            continue

        if in_strings:
            old_match = _OLD_LINE_RE.match(line)
            if old_match:
                pending_old = (
                    _load_rpy_string(old_match.group("literal")),
                    last_comment_path,
                )
                continue
            new_match = _NEW_LINE_RE.match(line)
            if new_match and pending_old:
                source, comment_path = pending_old
                replacements.append(
                    LineReplacement(
                        line_index=idx,
                        source=source,
                        kind="string",
                        comment_path=comment_path,
                    )
                )
                pending_old = None
            continue

        line_match = _DIALOGUE_LINE_RE.match(line)
        if line_match and last_comment_source is not None:
            if line_match.group("speaker") != last_comment_speaker:
                continue
            replacements.append(
                LineReplacement(
                    line_index=idx,
                    source=last_comment_source,
                    kind="dialogue",
                    speaker_var=line_match.group("speaker") or last_comment_speaker,
                    comment_path=last_comment_path,
                )
            )
            last_comment_source = None
            last_comment_speaker = None

    return replacements


def _translate_pending(
    items: list[TranslationItem],
    *,
    language: str,
    client: OllamaClient,
    glossary: dict[str, str],
    batch_size: int,
    parallel_batches: int = 1,
    on_translation: Callable[[TranslationItem, str], None] | None = None,
) -> dict[TranslationItem, str]:
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    if parallel_batches < 1:
        raise ValueError("parallel_batches must be at least 1")

    batches = [
        items[start : start + batch_size] for start in range(0, len(items), batch_size)
    ]
    results: dict[TranslationItem, str] = {}
    if parallel_batches == 1 or len(batches) <= 1:
        for batch in batches:
            translated = _translate_batch_with_fallback(
                batch,
                language=language,
                client=client,
                glossary=_relevant_glossary(batch, glossary),
            )
            _record_translations(
                results,
                translated,
                on_translation=on_translation,
            )
        return results

    max_workers = min(parallel_batches, len(batches))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(
                _translate_batch_with_fallback,
                batch,
                language=language,
                client=client,
                glossary=_relevant_glossary(batch, glossary),
            )
            for batch in batches
        ]
        for future in as_completed(futures):
            _record_translations(
                results,
                future.result(),
                on_translation=on_translation,
            )
    return results


def _record_translations(
    results: dict[TranslationItem, str],
    translated: dict[TranslationItem, str],
    *,
    on_translation: Callable[[TranslationItem, str], None] | None,
) -> None:
    results.update(translated)
    if on_translation is not None:
        for item, translation in translated.items():
            on_translation(item, translation)


def _parse_positive_int(value: str, *, name: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if parsed < 1:
        raise ValueError(f"{name} must be at least 1")
    return parsed


def _resolve_parallel_batches(value: int | None) -> int:
    if value is not None:
        if value < 1:
            raise ValueError("--translation-parallel-batches must be at least 1")
        return value

    env_value = os.environ.get("TRANSLATION_PARALLEL_BATCHES")
    env_name = "TRANSLATION_PARALLEL_BATCHES"
    if env_value is None:
        env_value = os.environ.get("OLLAMA_NUM_PARALLEL")
        env_name = "OLLAMA_NUM_PARALLEL"
    if env_value is None:
        return 1
    return _parse_positive_int(env_value, name=env_name)


def _build_translation_client(options: TranslationOptions) -> Any:
    if options.provider == "ollama":
        return OllamaClient(base_url=options.ollama_url, model=options.model)
    if options.provider == "openrouter":
        api_key = _resolve_openrouter_api_key(options.openrouter_api_key_path)
        return OpenRouterClient(
            base_url=options.openrouter_url,
            api_key=api_key,
            model=options.model,
        )
    raise ValueError(f"Unsupported translation provider: {options.provider}")


def _translate_batch_with_fallback(
    items: list[TranslationItem],
    *,
    language: str,
    client: OllamaClient,
    glossary: dict[str, str],
    on_translation: Callable[[TranslationItem, str], None] | None = None,
) -> dict[TranslationItem, str]:
    if not items:
        return {}
    try:
        rejected: dict[TranslationItem, str] = {}
        translated = _translate_batch(
            items,
            language=language,
            client=client,
            glossary=glossary,
            rejected=rejected,
        )
    except OllamaTranslationError as exc:
        if len(items) == 1:
            item = items[0]
            print(
                f"Warning: failed to translate {item.kind} {item.source!r}, "
                f"skipping ({exc})"
            )
            return {}
        midpoint = len(items) // 2
        left = _translate_batch_with_fallback(
            items[:midpoint],
            language=language,
            client=client,
            glossary=glossary,
            on_translation=on_translation,
        )
        right = _translate_batch_with_fallback(
            items[midpoint:],
            language=language,
            client=client,
            glossary=glossary,
            on_translation=on_translation,
        )
        return {**left, **right}

    if on_translation is not None:
        for item, translation in translated.items():
            on_translation(item, translation)

    missing = [item for item in items if item not in translated]
    if not missing:
        return translated

    if len(items) == 1:
        item = items[0]
        if item in rejected:
            rescued = _translate_rejected_item(
                item,
                previous_translation=rejected[item],
                language=language,
                client=client,
                glossary=glossary,
            )
            if rescued is not None:
                if on_translation is not None:
                    on_translation(item, rescued)
                translated[item] = rescued
                return translated
            print(
                "Warning: translation backend returned untranslated or invalid "
                f"{item.kind} {item.source!r}; leaving it unchanged for now."
            )
        else:
            print(
                "Warning: translation backend omitted "
                f"{item.kind} {item.source!r}; leaving it unchanged for now."
            )
        return translated

    if len(missing) == len(items):
        midpoint = len(items) // 2
        left = _translate_batch_with_fallback(
            items[:midpoint],
            language=language,
            client=client,
            glossary=glossary,
            on_translation=on_translation,
        )
        right = _translate_batch_with_fallback(
            items[midpoint:],
            language=language,
            client=client,
            glossary=glossary,
            on_translation=on_translation,
        )
        retried = {**left, **right}
    else:
        retried = _translate_batch_with_fallback(
            missing,
            language=language,
            client=client,
            glossary=glossary,
            on_translation=on_translation,
        )
    return {**translated, **retried}


def _translate_rejected_item(
    item: TranslationItem,
    *,
    previous_translation: str,
    language: str,
    client: OllamaClient,
    glossary: dict[str, str],
) -> str | None:
    attempts = [_translate_single_strict]
    if item.kind == "dialogue" and "\n" in item.source:
        attempts.append(_translate_dialogue_lines_with_context)
    attempts.append(_translate_single_plain_text)

    for attempt in attempts:
        try:
            translation = attempt(
                item,
                previous_translation=previous_translation,
                language=language,
                client=client,
                glossary=glossary,
            )
        except OllamaTranslationError:
            continue
        if translation is None:
            continue
        translation = _normalize_translation_for_source(item.source, translation)
        if not _translation_needs_retry(item.source, translation, language):
            return translation
    return None


def _translate_single_plain_text(
    item: TranslationItem,
    *,
    previous_translation: str,
    language: str,
    client: OllamaClient,
    glossary: dict[str, str],
) -> str | None:
    target = LANGUAGE_LABELS[language]
    messages = [
        {
            "role": "system",
            "content": (
                "You translate Japanese visual novel text. "
                f"Translate into {target}. Return only the translated text, "
                "with no JSON, labels, notes, or source text."
            ),
        },
        {
            "role": "user",
            "content": (
                "Translate this single item. Do not copy any Japanese kana. "
                "Keep Ren'Py markup unchanged. "
                "If the text is dialogue, translate it as fictional character dialogue. "
                f"Glossary: {json.dumps(glossary, ensure_ascii=False)}\n"
                f"Kind: {item.kind}\n"
                f"Speaker: {item.speaker or ''}\n"
                f"Rejected previous answer: {previous_translation}\n"
                "Source:\n"
                f"{item.source}"
            ),
        },
    ]
    return _normalize_plain_text_response(
        _client_chat_with_usage(client, messages).content
    )


def _normalize_plain_text_response(value: str) -> str | None:
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:text|json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    text = re.sub(
        r"^(?:translation|translated text|answer|訳|翻訳|译文|翻译)\s*[:：]\s*",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    if not text:
        return None
    return text


def _translate_single_strict(
    item: TranslationItem,
    *,
    previous_translation: str,
    language: str,
    client: OllamaClient,
    glossary: dict[str, str],
) -> str | None:
    target = LANGUAGE_LABELS[language]
    messages = [
        {
            "role": "system",
            "content": (
                "You are translating Japanese visual novel text. "
                f"Translate into {target}. Do not refuse, explain, summarize, "
                "or copy the Japanese source."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "target_language": target,
                    "problem": (
                        "The previous answer was rejected because it still looked "
                        "untranslated or invalid."
                    ),
                    "rules": _strict_translation_rules(item),
                    "glossary": glossary,
                    "item": {
                        "id": item.key,
                        "kind": item.kind,
                        "speaker": item.speaker,
                        "source": item.source,
                        "previous_translation": previous_translation,
                    },
                    "response_schema": {"id": item.key, "text": "translated text"},
                },
                ensure_ascii=False,
            ),
        },
    ]
    data = _parse_json_object(_client_chat_with_usage(client, messages).content)
    if data.get("id") not in {None, item.key}:
        return None
    text = data.get("text")
    return text if isinstance(text, str) else None


def _translate_dialogue_lines_with_context(
    item: TranslationItem,
    *,
    previous_translation: str,
    language: str,
    client: OllamaClient,
    glossary: dict[str, str],
) -> str | None:
    target = LANGUAGE_LABELS[language]
    source_lines = item.source.split("\n")
    messages = [
        {
            "role": "system",
            "content": (
                "You are translating Japanese visual novel dialogue. "
                f"Translate into {target}. Use the full dialogue as context, "
                "but return one translated text entry for each source line."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "target_language": target,
                    "problem": (
                        "The whole dialogue was rejected because the answer still "
                        "looked untranslated or invalid. Translate every line."
                    ),
                    "rules": [
                        "Return only valid JSON.",
                        "Use the supplied glossary exactly for names.",
                        "Do not copy Japanese kana into the translation.",
                        "Do not omit any source line.",
                        "For blank source lines, return an empty string.",
                    ],
                    "glossary": glossary,
                    "dialogue": {
                        "id": item.key,
                        "speaker": item.speaker,
                        "source": item.source,
                        "previous_translation": previous_translation,
                        "lines": [
                            {"index": index, "source": source}
                            for index, source in enumerate(source_lines)
                        ],
                    },
                    "response_schema": {
                        "lines": [
                            {
                                "index": "same numeric index as input",
                                "text": "translated line",
                            }
                        ]
                    },
                },
                ensure_ascii=False,
            ),
        },
    ]
    data = _parse_json_object(_client_chat_with_usage(client, messages).content)
    raw_lines = data.get("lines")
    if not isinstance(raw_lines, list):
        return None

    translated_by_index: dict[int, str] = {}
    for entry in raw_lines:
        if not isinstance(entry, dict):
            continue
        index = _coerce_line_index(entry.get("index"))
        text = entry.get("text")
        if isinstance(index, int) and isinstance(text, str):
            translated_by_index[index] = _normalize_translation_text(text)

    if set(translated_by_index) != set(range(len(source_lines))):
        return None
    return "\n".join(translated_by_index[index] for index in range(len(source_lines)))


def _coerce_line_index(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdecimal():
        return int(value)
    return None


def _strict_translation_rules(item: TranslationItem) -> list[str]:
    rules = [
        "Return only valid JSON.",
        "Use the supplied glossary exactly for names.",
        "Do not copy Japanese kana into the translation.",
        "Keep Ren'Py text markup unchanged.",
        "For character names, return only the display name.",
    ]
    if item.kind == "dialogue":
        rules.append(
            "For dialogue, line breaks may be changed or removed if that helps produce a complete natural translation."
        )
    else:
        rules.append("Do not add or remove line breaks.")
    if "\n" not in item.source:
        rules.append("The translation must not contain a newline.")
    return rules


def _translate_batch(
    items: list[TranslationItem],
    *,
    language: str,
    client: OllamaClient,
    glossary: dict[str, str],
    rejected: dict[TranslationItem, str] | None = None,
) -> dict[TranslationItem, str]:
    target = LANGUAGE_LABELS[language]
    item_payload = [
        {
            "id": item.key,
            "kind": item.kind,
            "speaker": item.speaker,
            "source": item.source,
        }
        for item in items
    ]
    messages = [
        {
            "role": "system",
            "content": (
                "You are translating Japanese visual novel text. "
                f"Translate into {target}. Preserve meaning, tone, and Ren'Py "
                "text markup. Preserve line breaks exactly for interface "
                "strings; dialogue line breaks may change if natural. Do not "
                "add explanations."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "target_language": target,
                    "rules": [
                        "Return only valid JSON.",
                        "Use the supplied glossary exactly for names.",
                        "For string items, do not add or remove line breaks.",
                        "For dialogue items, line breaks may be changed or removed if that helps produce a complete natural translation.",
                        "If an item source has no newline, its translation must not contain a newline.",
                        "For character names, return only the display name.",
                    ],
                    "glossary": glossary,
                    "items": item_payload,
                    "response_schema": {
                        "translations": [
                            {"id": "same id as input", "text": "translated text"}
                        ]
                    },
                },
                ensure_ascii=False,
            ),
        },
    ]
    content = _client_chat_with_usage(client, messages).content
    try:
        data = _parse_json_object(content)
    except OllamaTranslationError:
        if len(items) == 1:
            item = items[0]
            text = _normalize_plain_text_response(content)
            if text is None:
                raise
            text = _normalize_translation_for_source(item.source, text)
            if _translation_needs_retry(item.source, text, language):
                if rejected is not None:
                    rejected[item] = text
                return {}
            return {item: text}
        raise
    raw_translations = data.get("translations")
    if not isinstance(raw_translations, list):
        raise OllamaTranslationError("Translation response missing translations list")

    by_id: dict[str, str] = {}
    for entry in raw_translations:
        if not isinstance(entry, dict):
            continue
        entry_id = entry.get("id")
        text = entry.get("text")
        if isinstance(entry_id, str) and isinstance(text, str):
            by_id[entry_id] = _normalize_translation_text(text)

    translated: dict[TranslationItem, str] = {}
    for item in items:
        if item.key not in by_id:
            continue
        text = _normalize_translation_for_source(item.source, by_id[item.key])
        if _translation_needs_retry(item.source, text, language):
            if rejected is not None:
                rejected[item] = text
            continue
        translated[item] = text
    return translated


def _parse_json_object(value: str) -> dict[str, Any]:
    stripped = value.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    data = _load_json_response(stripped)
    if not isinstance(data, dict):
        raise OllamaTranslationError("Translation response root was not an object")
    return data


def _load_json_response(value: str) -> Any:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        try:
            return json.loads(value, strict=False)
        except json.JSONDecodeError:
            pass
    repaired = _repair_json_typographic_quotes(value)
    if repaired != value:
        try:
            return json.loads(repaired)
        except json.JSONDecodeError:
            try:
                return json.loads(repaired, strict=False)
            except json.JSONDecodeError:
                pass

    start = value.find("{")
    end = value.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise OllamaTranslationError("Translation response was not JSON")

    candidate = value[start : end + 1]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        try:
            return json.loads(candidate, strict=False)
        except json.JSONDecodeError:
            repaired_candidate = _repair_json_typographic_quotes(candidate)
            if repaired_candidate != candidate:
                try:
                    return json.loads(repaired_candidate)
                except json.JSONDecodeError:
                    try:
                        return json.loads(repaired_candidate, strict=False)
                    except json.JSONDecodeError:
                        pass
            raise OllamaTranslationError("Translation response was not JSON")


def _repair_json_typographic_quotes(value: str) -> str:
    return value.replace("\u201c", '"').replace("\u201d", '"')


def _clean_cached_translation(
    source: str,
    translation: str,
    language: str,
) -> tuple[str, bool] | None:
    original = translation
    extracted = _extract_structured_translation_text(translation)
    if extracted is not None:
        translation = extracted
    translation = _normalize_translation_for_source(source, translation)
    if _translation_needs_retry(source, translation, language):
        return None
    return translation, translation != original


def _extract_structured_translation_text(value: str) -> str | None:
    if not _looks_like_structured_translation_response(value):
        return None
    try:
        data = _parse_json_object(value)
    except OllamaTranslationError:
        return None

    text = data.get("text")
    if isinstance(text, str):
        return text

    translations = data.get("translations")
    if isinstance(translations, list) and len(translations) == 1:
        entry = translations[0]
        if isinstance(entry, dict) and isinstance(entry.get("text"), str):
            return entry["text"]

    lines = data.get("lines")
    if isinstance(lines, list):
        translated_by_index: dict[int, str] = {}
        for entry in lines:
            if not isinstance(entry, dict):
                continue
            index = _coerce_line_index(entry.get("index"))
            text = entry.get("text")
            if isinstance(index, int) and isinstance(text, str):
                translated_by_index[index] = text
        if set(translated_by_index) == set(range(len(translated_by_index))):
            return "\n".join(
                translated_by_index[index] for index in range(len(translated_by_index))
            )
    return None


def _looks_like_structured_translation_response(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped).strip()
    if not stripped.startswith("{"):
        return False
    return any(
        marker in stripped
        for marker in (
            '"translations"',
            '"response_schema"',
            '"target_language"',
            '"item"',
            '"lines"',
        )
    )


def _relevant_glossary(
    items: list[TranslationItem],
    glossary: dict[str, str],
    *,
    max_entries: int = 80,
) -> dict[str, str]:
    if not glossary:
        return {}
    sources = "\n".join(item.source for item in items)
    speaker_names = {item.speaker for item in items if item.speaker}
    selected: dict[str, str] = {}
    for source in sorted(glossary, key=len, reverse=True):
        if source in speaker_names or source in sources:
            selected[source] = glossary[source]
            if len(selected) >= max_entries:
                break
    return selected


def _load_overrides(root: Path, language: str) -> dict[str, dict[str, str]]:
    path = root / f"{language}.json"
    defaults: dict[str, dict[str, str]] = {
        "names": {},
        "terms": {},
        "dialogue": {},
        "strings": {},
    }
    if not path.is_file():
        return defaults
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return defaults
    for key in defaults:
        value = data.get(key, {})
        if isinstance(value, dict):
            defaults[key] = {
                str(source): _normalize_translation_for_source(str(source), str(target))
                for source, target in value.items()
            }
    return defaults


def _override_for(
    overrides: dict[str, dict[str, str]],
    kind: Literal["dialogue", "string"],
    source: str,
) -> str | None:
    if kind == "dialogue":
        return overrides["dialogue"].get(source)
    return overrides["strings"].get(source) or overrides["names"].get(source)


def _parse_dialogue_text(value: str) -> tuple[str | None, str] | None:
    match = _DIALOGUE_LINE_RE.match(value)
    if not match:
        return None
    return match.group("speaker"), _load_rpy_string(match.group("literal"))


def _replace_first_rpy_string(line: str, value: str) -> str:
    literal = _dump_rpy_string(value, escape_text_tags=True)
    return _RPY_STRING_RE.sub(lambda _match: literal, line, count=1)


def _load_rpy_string(literal: str) -> str:
    return json.loads(literal)


def _dump_rpy_string(value: str, *, escape_text_tags: bool) -> str:
    value = _normalize_translation_text(value)
    if escape_text_tags:
        value = value.replace("[", "[[").replace("{", "{{")
    return json.dumps(value, ensure_ascii=False)


def _normalize_translation_for_source(source: str, translation: str) -> str:
    translation = _normalize_translation_text(translation)
    if "\n" not in source:
        return _normalize_single_line_translation(translation)
    return translation


def _normalize_single_line_translation(translation: str) -> str:
    return " ".join(
        part.strip() for part in _normalize_translation_text(translation).split("\n")
    ).strip()


def _normalize_translation_text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(char for char in value if char in {"\n", "\t"} or ord(char) >= 32)


def _translation_needs_retry(source: str, translation: str, language: str) -> bool:
    source = _normalize_translation_text(source).strip()
    translation = _normalize_translation_text(translation).strip()
    if source and not translation:
        return True
    if _looks_like_structured_translation_response(translation):
        return True
    if language == "english":
        return _contains_japanese_kana(translation) or (
            source == translation and _contains_cjk(source)
        )
    if language == "schinese":
        return _contains_japanese_kana(translation) or (
            source == translation and _contains_japanese_kana(source)
        )
    return False


def _contains_japanese_kana(value: str) -> bool:
    return bool(_JAPANESE_KANA_RE.search(value))


def _contains_cjk(value: str) -> bool:
    return bool(_CJK_RE.search(value))


def _repair_physical_newlines_in_rpy_strings(text: str) -> str:
    out: list[str] = []
    in_string = False
    escaped = False
    index = 0
    while index < len(text):
        char = text[index]
        if not in_string:
            out.append(char)
            if char == '"':
                in_string = True
                escaped = False
            index += 1
            continue

        if escaped:
            out.append(char)
            escaped = False
        elif char == "\\":
            out.append(char)
            escaped = True
        elif char == '"':
            out.append(char)
            in_string = False
        elif char == "\r":
            if index + 1 < len(text) and text[index + 1] == "\n":
                index += 1
            out.append("\\n")
        elif char == "\n":
            out.append("\\n")
        else:
            out.append(char)
        index += 1
    return "".join(out)


def _split_compound_name(name: str) -> list[str]:
    return [part for part in name.split("＆") if part]


def _is_game_string(replacement: LineReplacement) -> bool:
    return bool(
        replacement.comment_path and replacement.comment_path.startswith("game/")
    )


def _is_character_dialogue_file(path: Path, character_id: int) -> bool:
    return bool(
        re.search(rf"(^|/)scenes/adv/char/{character_id}_\d+\.rpy$", path.as_posix())
    )


def _is_character_dialogue_label(label: str, character_id: int) -> bool:
    return bool(re.fullmatch(rf"adv_char_{character_id}_\d+", label))


def _hash_json(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:24]


def options_from_env(
    *,
    languages: tuple[str, ...],
    provider: str | None,
    translation_model: str | None,
    ollama_model: str | None,
    openrouter_model: str | None,
    dialogue_character_id: int | None,
    batch_size: int,
    parallel_batches: int | None = None,
) -> TranslationOptions:
    resolved_provider_raw = (
        provider or os.environ.get("TRANSLATION_PROVIDER") or "ollama"
    )
    if resolved_provider_raw not in SUPPORTED_TRANSLATION_PROVIDERS:
        raise ValueError(
            "Set --translation-provider or TRANSLATION_PROVIDER to ollama or openrouter"
        )
    resolved_provider: Literal["ollama", "openrouter"] = (
        "openrouter" if resolved_provider_raw == "openrouter" else "ollama"
    )
    resolved_model = _resolve_translation_model(
        provider=resolved_provider,
        translation_model=translation_model,
        ollama_model=ollama_model,
        openrouter_model=openrouter_model,
    )
    if not resolved_model:
        if resolved_provider == "openrouter":
            raise ValueError(
                "Set --translation-model/--openrouter-model or "
                "TRANSLATION_MODEL/OPENROUTER_MODEL when using --translate"
            )
        raise ValueError(
            "Set --translation-model/--ollama-model or "
            "TRANSLATION_MODEL/OLLAMA_MODEL when using --translate"
        )
    if resolved_provider == "openrouter" and _looks_like_ollama_model_name(
        resolved_model
    ):
        raise ValueError(
            f"{resolved_model!r} looks like an Ollama model name. "
            "OpenRouter model names use provider/model ids; set "
            "--openrouter-model or OPENROUTER_MODEL to an OpenRouter model id."
        )
    return TranslationOptions(
        languages=languages,
        provider=resolved_provider,
        model=resolved_model,
        ollama_url=os.environ.get("OLLAMA_URL", DEFAULT_OLLAMA_URL),
        openrouter_url=os.environ.get("OPENROUTER_URL", DEFAULT_OPENROUTER_URL),
        openrouter_api_key_path=Path(
            os.environ.get(
                "OPENROUTER_API_KEY_PATH",
                str(DEFAULT_OPENROUTER_API_KEY_PATH),
            )
        ),
        renpy_command=os.environ.get("RENPY_COMMAND", DEFAULT_RENPY_COMMAND),
        dialogue_character_id=dialogue_character_id,
        batch_size=batch_size,
        parallel_batches=_resolve_parallel_batches(parallel_batches),
    )


def _resolve_translation_model(
    *,
    provider: str,
    translation_model: str | None,
    ollama_model: str | None,
    openrouter_model: str | None,
) -> str | None:
    if translation_model:
        return translation_model
    if provider == "openrouter":
        return openrouter_model or os.environ.get("OPENROUTER_MODEL")
    return ollama_model or os.environ.get("OLLAMA_MODEL")


def _looks_like_ollama_model_name(model: str) -> bool:
    return "/" not in model and ":" in model


def _resolve_openrouter_api_key(path: Path) -> str:
    env_key = os.environ.get("OPENROUTER_API_KEY")
    if env_key is not None:
        stripped = env_key.strip()
        if stripped:
            return stripped
    try:
        key = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ValueError(
            f"OpenRouter API key not found at {path}. Set OPENROUTER_API_KEY or create the file."
        ) from exc
    if not key:
        raise ValueError(
            f"OpenRouter API key file {path} is empty. Set OPENROUTER_API_KEY or add the key."
        )
    return key
