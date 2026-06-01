import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import UnityPy

from exporter.common import JSON_OUTPUT_ROOT, get_all_files, sort_key


SCENARIO_SCRIPT_RE = re.compile(r"^adv_[a-z]+_\d+_\d+$")


@dataclass
class ExportSummary:
    bundles_scanned: int = 0
    scripts_exported: int = 0
    non_script_objects: int = 0
    failures: list[str] = field(default_factory=list)


def get_scenario_files() -> list[Path]:
    return [
        f
        for f in get_all_files()
        if f.name == "__data"
        and any(part.startswith("bundle_scenarioscript") for part in f.parts)
    ]


def export_scenario_scripts() -> ExportSummary:
    JSON_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = ExportSummary()

    for path in get_scenario_files():
        summary.bundles_scanned += 1
        try:
            env = UnityPy.load(str(path))
        except Exception as exc:
            summary.failures.append(f"{path}: failed to load asset bundle: {exc}")
            continue

        scenario_objects = []
        for obj in env.objects:
            name = obj.peek_name()
            if name is not None and SCENARIO_SCRIPT_RE.fullmatch(name):
                scenario_objects.append((name, obj))
            else:
                summary.non_script_objects += 1

        for name, obj in sorted(scenario_objects, key=lambda item: sort_key(Path(item[0]))):
            try:
                data = json.loads(obj.read().m_Script)
            except Exception as exc:
                summary.failures.append(f"{path}:{name}: failed to read JSON: {exc}")
                continue

            output_path = JSON_OUTPUT_ROOT / f"{name}.json"
            with output_path.open("w", encoding="utf-8") as output_file:
                json.dump(data, output_file, indent=4, ensure_ascii=False)
                output_file.write("\n")
            summary.scripts_exported += 1

    return summary
