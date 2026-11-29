"""Failipõhised Lab 4 käsud. Väljund läheb standardväljundisse."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from notebooks import analysis

from .experiment_plan import generate
from .model import fit_models, prior_fill
from .records import SmartContract, csv_export, csv_read
from .vision import Vision


def read_json(path):
    def reject(value):
        raise ValueError(f"JSON sisaldab mittelõplikku arvu {value}")

    return json.loads(path.read_text(), parse_constant=reject)


def relative(spec, value):
    return spec.parent / value


def run(command, spec, data):
    if command in {"vision", "reference"}:
        vision = Vision(data["config"], relative(spec, data["scale_image"]))
        if command == "reference":
            return analysis.reference_comparison(vision, data["references"], spec.parent)
        result = vision.measure(relative(spec, data["image"]).read_bytes(), absence_ref=data.get("absence_ref"))
        if result.contour is not None and data.get("contour"):
            with relative(spec, data["contour"]).open("xb") as stream:
                result.contour.save(stream, format="PNG")
        return dict(status=result.status, reason=result.reason, values=result.values, provenance=result.provenance)
    if command == "weighing":
        return analysis.gravimetric(**data)
    if command == "fit":
        rows = prior_fill(data["rows"], data["weighings"], data["syringe_masses"])
        name, variants, provenance = fit_models(rows, data["control_groups"],
                                                group_field=data.get("group_field", "syringe_id"))
        for entry in variants.values():
            entry["model"] = asdict(entry["model"])
        return dict(selected=name, variants=variants, provenance=provenance)
    if command == "compare":
        report = analysis.compare(data["rows"], data["tolerance_pct"], *data["pulse_bounds_ms"])
        report["recovery"] = [
            analysis.recovery(rows, data["tolerance_pct"], data["consecutive_success"])
            for rows in data.get("recovery_runs", [])
        ]
        if data.get("plot"):
            analysis.plot_comparison(report, relative(spec, data["plot"]))
        return report
    if command == "plan":
        return generate(data)
    if command == "export":
        contract = SmartContract(relative(spec, data["smart_checkout"]))
        return csv_export(data["rows"], contract)
    with relative(spec, data["csv"]).open(newline="") as stream:
        rows = csv_read(stream)
    db = relative(spec, data["database_csv"]).read_text() if data.get("database_csv") else None
    return analysis.dataset(rows, relative(spec, data["data_root"]), database_export=db,
                            weighing_events=data.get("weighings", ()),
                            included_comparison_keys=data.get("included_comparison_keys", ()),
                            physical_evidence=data.get("physical_evidence", ()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("vision", "reference", "weighing", "fit",
                                            "compare", "plan", "dataset", "export"))
    parser.add_argument("spec", type=Path, help="JSON sisend. Suhtelised teed lähtuvad sisendfailist.")
    args = parser.parse_args()
    try:
        result = run(args.command, args.spec, read_json(args.spec))
        print(result if args.command == "export" else json.dumps(result, ensure_ascii=False,
                                                                   indent=2, allow_nan=False),
              end="" if args.command == "export" else "\n")
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as error:
        parser.exit(2, f"Lab 4: {error}\n")


if __name__ == "__main__":
    main()
