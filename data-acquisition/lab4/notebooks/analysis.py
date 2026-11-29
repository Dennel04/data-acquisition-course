"""Lab 4 mõõtmiste ja andmestiku failipõhine analüüs."""

from collections import Counter
from decimal import Decimal
from io import StringIO
from math import floor
from pathlib import Path
from statistics import mean, stdev

from src.experiment_plan import LABELS
from src.model import numeric
from src.records import csv_read, key


def reference_comparison(vision, references, root):
    results = []
    for reference in references:
        old = reference["area_mm2"]
        if not numeric(old) or old < 0 or not reference["review_ref"]:
            raise ValueError("Võrdlus vajab varasemat pindala ja ülevaatuse tõendit")
        image = Path(root) / reference["image"]
        result = vision.measure(image.read_bytes() if image.is_file() else None,
                                absence_ref=reference.get("absence_ref"))
        new = result.area
        difference = None if new is None else new - old
        percent = None if difference is None or old == 0 else difference / old * 100
        results.append(dict(image=reference["image"], review_ref=reference["review_ref"],
                            old_mm2=old, new_mm2=new, delta_mm2=difference,
                            absolute_delta_mm2=None if difference is None else abs(difference),
                            delta_pct=percent, absolute_delta_pct=None if percent is None else abs(percent),
                            status=result.status, reason=result.reason))
    evaluated = sum(row["new_mm2"] is not None for row in results)
    return dict(rows=results, evaluated=evaluated, invalid=len(results)-evaluated,
                percent_denominator="old_mm2; undefined at zero")


def gravimetric(before_g, after_g, n, density_g_ml, scale_resolution_g, *,
                areas_mm2=None, layer_height_mm=None, geometry_ref=None, pilot_mass_g=None):
    if (not all(numeric(value) for value in (before_g, after_g, density_g_ml, scale_resolution_g))
            or not 0 <= before_g < after_g or min(density_g_ml, scale_resolution_g) <= 0
            or type(n) is not int or n <= 0):
        raise ValueError("Vigane kaal, tihedus või tilkade arv")
    delta = Decimal(str(after_g)) - Decimal(str(before_g))
    ratio = Decimal(str(scale_resolution_g)) / delta
    if pilot_mass_g is not None and (not numeric(pilot_mass_g) or pilot_mass_g <= 0):
        raise ValueError("Vigane piloodis mõõdetud keskmine tilgamass")
    minimum = None if pilot_mass_g is None else floor(
        Decimal(str(scale_resolution_g)) / (Decimal("0.02") * Decimal(str(pilot_mass_g)))) + 1
    volume = 1000 * float(delta) / (n * density_g_ml)
    camera = None
    if areas_mm2 is not None:
        if (not isinstance(geometry_ref, str) or not geometry_ref.strip()
                or not numeric(layer_height_mm) or layer_height_mm <= 0 or len(areas_mm2) != n
                or not all(numeric(area) and area >= 0 for area in areas_mm2)):
            raise ValueError("Kaameramaht vajab samu tilku ja mõõdetud ühtlase kihi tõendit")
        camera = mean(areas_mm2) * layer_height_mm
    return dict(delta_mass_g=float(delta), mean_mass_g=float(delta)/n, scale_fraction=float(ratio),
                resolution_pass=ratio < Decimal("0.02"), minimum_drops_at_pilot_mass=minimum,
                mean_scale_volume_ul=volume, mean_camera_volume_ul=camera,
                signed_difference_pct=None if camera is None else 100 * (camera-volume)/volume,
                absolute_difference_pct=None if camera is None else 100 * abs(camera-volume)/volume,
                percent_denominator="mean_scale_volume_ul")


MODES = ("recipe", "feedback", "model_feedback")


def ordered(rows):
    if not rows:
        raise ValueError("Tsüklid puuduvad")
    fields = ("team", "station_id", "run_id")
    if len({tuple(row.get(field) for field in fields) for row in rows}) != 1:
        raise ValueError("Võrdlus peab pärinema ühest jooksust")
    if any(type(row.get("run_cycle")) is not int or row["run_cycle"] <= 0 for row in rows):
        raise ValueError("Puuduv või vigane tsükli järjekord")
    result = sorted(rows, key=lambda row: row["run_cycle"])
    first = result[0]["run_cycle"]
    if [row["run_cycle"] for row in result] != list(range(first, first+len(result))):
        raise ValueError("Tsüklijärjestus peab olema katkematu ja kordusteta")
    return result


def signed_error(row):
    area, target = row.get("drop_area_mm2"), row.get("drop_target_mm2")
    if ((row.get("cycle_status"), row.get("measurement_status"), row.get("label"))
            != ("completed", "measured", "normal") or not numeric(area) or area <= 0
            or not numeric(target) or target <= 0):
        return None
    return (area - target) / target * 100


def compare(rows, tolerance_pct, lower, upper):
    if (not numeric(tolerance_pct) or tolerance_pct < 0 or type(lower) is not int
            or type(upper) is not int or not 0 < lower <= upper):
        raise ValueError("Vigane tolerants või impulsi piir")
    rows = ordered(rows)
    fixed = ("syringe_id", "cad_config_id", "workflow_version", "drop_target_mm2")
    if any(len({row.get(field) for row in rows}) != 1 or not rows[0].get(field) for field in fixed):
        raise ValueError("Tuvasta sama süstal, CAD, töövoog ja siht kogu võrdluseks")
    if len(rows) != 300:
        raise ValueError("Võrdlus vajab 3 × 100 järjestikust tsüklikohta")
    modes = [rows[i]["mode"] for i in (0, 100, 200)]
    if set(modes) != set(MODES):
        raise ValueError("Võrdlus vajab iga juhtimisviisi jaoks oma plokki")
    blocks = []
    for i, mode in enumerate(modes):
        block = rows[i*100:(i+1)*100]
        if {row.get("mode") for row in block} != {mode}:
            raise ValueError("Juhtimisviisid ei moodusta kolme järjestikust plokki")
        valid = [(row["drop_area_mm2"], error) for row in block if (error := signed_error(row)) is not None]
        areas, errors = (list(values) for values in zip(*valid)) if valid else ([], [])
        average = mean(areas) if areas else None
        std = stdev(areas) if len(areas) > 1 else None
        pulses = [row.get("pulse_ms") for row in block]
        if any(p is not None and (type(p) is not int or not lower <= p <= upper) for p in pulses):
            raise ValueError("Võrdlus sisaldab piiridest väljas impulssi")
        blocks.append(dict(
            mode=mode, start_run_cycle=block[0]["run_cycle"],
            n=100, valid=len(valid), missing_area=sum(row.get("drop_area_mm2") is None for row in block),
            failures=100-len(valid), qualifies_100_drops=len(valid) == 100, mean_mm2=average,
            sample_std_mm2=std, cv_pct=None if std is None else 100*std/average,
            mean_signed_error_pct=mean(errors) if errors else None,
            mean_absolute_error_pct=mean(map(abs, errors)) if errors else None,
            within_tolerance_pct=100 * sum(abs(e) <= tolerance_pct for e in errors) / len(block),
            pulse_at_lower=pulses.count(lower), pulse_at_upper=pulses.count(upper),
            clipped_next_pulses=sum(row.get("pulse_saturated") is True for row in block),
            saturation_evidence_n=sum(type(row.get("pulse_saturated")) is bool for row in block),
            pulse_ms=pulses, area_mm2=[row["drop_area_mm2"] if signed_error(row) is not None else None for row in block],
            first_weighing_g=next((row["syringe_g"] for row in block if row.get("syringe_g") is not None), None),
            last_weighing_g=next((row["syringe_g"] for row in reversed(block) if row.get("syringe_g") is not None), None),
        ))
    return dict(blocks=blocks, tolerance_pct=tolerance_pct, target_mm2=rows[0]["drop_target_mm2"],
                syringe_id=rows[0]["syringe_id"], cad_config_id=rows[0]["cad_config_id"],
                workflow_version=rows[0]["workflow_version"], within_tolerance_denominator="all attempted slots")


def plot_comparison(report, path):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(11, 5), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots(2, 3, sharex=True, sharey="row")
    target = report["target_mm2"]
    margin = target * report["tolerance_pct"] / 100
    for i, block in enumerate(report["blocks"]):
        axes[0, i].set_title(block["mode"])
        axes[0, i].axhspan(target-margin, target+margin, color="tab:green", alpha=.15)
        axes[0, i].axhline(target, color="tab:green", linewidth=.8)
        axes[0, i].plot(range(1, 101), block["area_mm2"])
        axes[1, i].plot(range(1, 101), block["pulse_ms"])
        axes[1, i].set_xlabel("Tsükkel plokis")
    axes[0, 0].set_ylabel("Pindala (mm²)")
    axes[1, 0].set_ylabel("Impulss (ms)")
    with Path(path).open("xb") as stream:
        figure.savefig(stream, format="png", dpi=130)


def recovery(rows, tolerance_pct, consecutive):
    rows = ordered(rows)
    if type(consecutive) is not int or consecutive <= 0 or not numeric(tolerance_pct) or tolerance_pct < 0:
        raise ValueError("Vigane taastumise kriteerium")
    if (rows[0].get("after_syringe_replacement") is not True
            or any(row.get("after_syringe_replacement") is True for row in rows[1:])):
        raise ValueError("Taastumisseeria peab algama dokumenteeritud süstlavahetuse järel")
    for field in ("mode", "syringe_id", "cad_config_id", "workflow_version", "drop_target_mm2"):
        if not rows[0].get(field) or any(row.get(field) != rows[0][field] for row in rows):
            raise ValueError(f"Taastumisseerias muutub {field}")
    streak, drops, valid_drops = 0, 0, 0
    for i, row in enumerate(rows, 1):
        error = signed_error(row)
        if row["cycle_status"] == "completed" and row["label"] == "normal":
            drops += 1
        if error is not None:
            valid_drops += 1
        streak = streak + 1 if error is not None and abs(error) <= tolerance_pct else 0
        if streak == consecutive:
            return dict(recovered=True, drops_to_first_in_streak=drops-consecutive+1,
                        drops_to_confirm=drops, attempts_to_confirm=i, evaluated_length=len(rows),
                        measured_drops_to_confirm=valid_drops)
    return dict(recovered=False, drops_to_first_in_streak=None, drops_to_confirm=None,
                attempts_to_confirm=None, evaluated_length=len(rows), confirmed_drops=drops, valid_drops=valid_drops)


def dataset(rows, data_root, *, database_export=None, weighing_events=(),
            included_comparison_keys=(), physical_evidence=()):
    """Võrdle tegelikke kirjeid, algfaile ja Smart Solutionsi CSV eksporti."""
    root = Path(data_root).resolve()
    records = {key(row): row for row in rows}
    if len(records) != len(rows):
        raise ValueError("Korduv tsüklivõti")
    selected = set(map(tuple, included_comparison_keys))
    if any(identity not in records or records[identity]["series"] != "comparison" for identity in selected):
        raise ValueError("Kattuvuse loend viitab tundmatule võrdlustsüklile")
    physical = {key(item) for item in physical_evidence
                if item.get("source_kind") == "physical" and item.get("source_ref")}
    if physical - records.keys():
        raise ValueError("Pärisandmete tõend viitab tundmatule tsüklile")
    missing_files, eligible = [], []
    for identity, row in records.items():
        team, station, cycle = identity
        has_files = True
        for field, expected in (("curve", f"curves/{team}/{station}/{cycle}.csv"),
                                ("image", f"images/{team}/{station}/{cycle}.jpg")):
            path = row[field]
            matched = path == expected and (root/path).resolve().is_relative_to(root) and (root/path).is_file()
            if not matched:
                has_files = False
                if path is not None or row["cycle_status"] == "completed":
                    missing_files.append({"key": identity, "field": field, "path": path})
        if (identity in physical and (row["series"] == "dataset" or identity in selected)
                and has_files and row["cycle_status"] == "completed"
                and row["label"] in LABELS and row["label_source"] and row["label_ref"]):
            eligible.append(row)
    labels = Counter(row["label"] or "unknown" for row in rows)
    settings = Counter((row["tip"], row["pressure_setpoint_kpa"], row["pulse_ms"]) for row in eligible)
    weigh = {(event["team"], event["station_id"], event["run_id"], event["after_run_cycle"], event["reason"])
             for event in weighing_events if numeric(event.get("mass_g")) and event["mass_g"] >= 0}
    schedules = {}
    for row in rows:
        if row["series"] != "dataset" and key(row) not in selected:
            continue
        run = row["team"], row["station_id"], row["run_id"]
        schedules.setdefault(run, []).append(row)
    unweighed = []
    for run, series in schedules.items():
        first = min(row["run_cycle"] for row in series)
        if (*run, first-1, "series_start") not in weigh:
            unweighed.append((*run, first-1, "series_start"))
        for row in sorted(series, key=lambda item: item["run_cycle"]):
            run_cycle = row["run_cycle"]
            if run_cycle % 25 == 0 and row["syringe_g"] is None and (*run, run_cycle, "every_25") not in weigh:
                unweighed.append((*run, run_cycle, "every_25"))
    for event in weighing_events:
        if event.get("reason") == "replacement":
            boundary = (event["team"], event["station_id"], event["run_id"], event["after_run_cycle"])
            for reason in ("syringe_out", "syringe_in"):
                if (*boundary, reason) not in weigh:
                    unweighed.append((*boundary, reason))
    result = dict(total=len(rows), qualifying=len(eligible), labels=dict(labels),
                  physical_provenance_n=len(physical),
                  qualifying_labels=dict(Counter(row["label"] for row in eligible)),
                  aborted=sum(row["cycle_status"] == "aborted" for row in rows),
                  missing={name: sum(row[name] is None for row in rows)
                           for name in ("drop_area_mm2", "pressure_kpa", "curve", "image", "label")},
                  settings=[dict(tip=tip, pressure_setpoint_kpa=pressure, pulse_ms=pulse, count=n)
                            for (tip, pressure, pulse), n in settings.items()],
                  missing_files=missing_files, missing_weighings=unweighed, reconciliation=None)
    if database_export is not None:
        remote = {key(row): row for row in csv_read(StringIO(database_export))}
        result["reconciliation"] = dict(
            missing_in_db=sorted(records.keys() - remote.keys()),
            extra_in_db=sorted(remote.keys() - records.keys()),
            changed=sorted(k for k in records.keys() & remote.keys() if records[k] != remote[k]),
        )
    return result
