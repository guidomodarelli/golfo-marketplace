"""Run one Maestro process per independently observable Android scenario."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from flow_output import Progress
from maestro_runtime import resolve_maestro

DEFAULT_TIMEOUT = 180


def label(value):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f"nombre o valor de plan inválido: {value!r}")
    return value


def unique_fields(pairs):
    """Do not silently drop a group when JSON keys collide."""
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"clave duplicada en el plan: {key!r}")
        fields[key] = value
    return fields


def load_plan(path):
    """Validate every dependency before the first device interaction."""
    groups = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(groups, dict) or not groups:
        raise ValueError("el plan requiere al menos un flujo")
    cases = []
    seen = set()
    for group, entries in groups.items():
        label(group)
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"{group}: faltan escenarios")
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) - {"id", "name", "file", "pending", "needs"}:
                raise ValueError(f"{group}: escenario o campos inválidos")
            identifier = label(entry.get("id"))
            needs = entry.get("needs", [])
            # Older plans used an array. Keep their blocking behavior during migration.
            if not isinstance(needs, (list, dict)):
                raise ValueError(f"{identifier}: needs requiere IDs anteriores y sus motivos")
            if identifier in seen or any(label(key) not in seen for key in needs):
                raise ValueError(f"{identifier}: id repetido o dependencia no declarada antes")
            if isinstance(needs, dict):
                for reason in needs.values():
                    label(reason)
            if ("file" in entry) == ("pending" in entry):
                raise ValueError(f"{identifier}: indicá file o pending con el motivo")
            if "file" in entry:
                path_value = Path(label(entry["file"]))
                if path_value.is_absolute() or path_value.suffix not in (".yaml", ".yml"):
                    raise ValueError(f"{identifier}: usá una ruta YAML relativa al plan")
            else:
                label(entry["pending"])
            seen.add(identifier)
            cases.append({**entry, "group": group, "name": f"{group} › {label(entry.get('name'))}"})
    return cases


def summarize(name, cases):
    passed = sum(case["state"] == "passed" for case in cases)
    states = {case["state"] for case in cases}
    if len(states) == 1:
        state = next(iter(states))
    elif passed:
        state = "partial"
    else:
        state = "failed" if "failed" in states else "blocked"
    return {"name": name, "state": state, "score": f"{passed}/{len(cases)} aprobados"}


def run_case(case, options, progress, step):
    """Keep Maestro diagnostics private and out of the terminal and JSON."""
    if "pending" in case:
        return "pending", case["pending"]
    flow = options.plan.parent / case["file"]
    if not flow.is_file():
        return "pending", f"falta {flow}"
    command = [resolve_maestro(), "--device", options.device, "test", str(flow)]
    with progress.running(step, case["name"]), tempfile.NamedTemporaryFile(
            prefix="maestro-", suffix=".log", delete=False) as log:
        try:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, timeout=options.timeout)
        except subprocess.TimeoutExpired:
            return "failed", f"Maestro superó {options.timeout} s · {log.name}"
        except OSError as error:
            return "failed", f"no se pudo ejecutar Maestro: {error}"
        if result.returncode:
            return "failed", f"Maestro salió con código {result.returncode} · {log.name}"
    Path(log.name).unlink()
    return "passed", ""


def execute(options, progress):
    cases = load_plan(options.plan)
    if options.case is not None:
        selected = set(options.case)
        unknown = selected.difference(case["id"] for case in cases)
        if unknown:
            raise ValueError(f"casos desconocidos: {sorted(unknown)!r}. Consultá --list")
        cases = [case for case in cases if case["id"] in selected]
    progress.plan(cases)
    if options.list:
        return {"cases": cases}
    outcomes = {}
    groups = {}
    for index, case in enumerate(cases, 1):
        needs = case.get("needs", {})
        unmet = [key for key in needs if key in outcomes and outcomes[key] != "passed"]
        step = f"[{index}/{len(cases)}]"
        if unmet:
            reasons = [f"{key} ({needs[key]})" if isinstance(needs, dict) else key for key in unmet]
            state, detail = "blocked", "requiere " + ", ".join(reasons)
        else:
            state, detail = run_case(case, options, progress, step)
        outcomes[case["id"]] = state
        case.update(state=state, detail=detail)
        groups.setdefault(case["group"], []).append(case)
        progress.status(state, f"{step} {case['name']}", detail)
    report = {**summarize("Android", cases), "cases": cases,
              "groups": [summarize(name, entries) for name, entries in groups.items()]}
    progress.summary(report)
    return report


def main():
    if sys.platform == "win32":
        sys.stderr.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--device", help="serial de ADB")
    parser.add_argument("--case", action="append", help="ID a ejecutar, repetible en orden del plan")
    parser.add_argument("--list", action="store_true", help="mostrar el plan sin ejecutar Maestro")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="segundos por caso")
    parser.add_argument("--json", action="store_true", help="informe por stdout")
    options = parser.parse_args()
    if not options.list and not options.device:
        parser.error("indicá --device para ejecutar Maestro")
    if options.timeout <= 0:
        parser.error("--timeout debe ser positivo")
    progress = Progress()
    try:
        report = execute(options, progress)
    except (OSError, ValueError) as error:
        progress.status("failed", f"Plan {options.plan}", str(error))
        return 2
    except KeyboardInterrupt:
        progress.status("blocked", "Ejecución interrumpida")
        return 130
    if options.json:
        print(json.dumps(report, ensure_ascii=False))
    return 0 if options.list or report["state"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
