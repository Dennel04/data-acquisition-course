"""Lõpetatud tsükli failipõhine töötlus. Saatja ja täitur asuvad väljaspool moodulit."""

import csv
from dataclasses import dataclass
from io import BytesIO, StringIO
import math
from statistics import mean

from PIL import Image, UnidentifiedImageError

from .controller import Decision
from .records import FIELDS, key


@dataclass(frozen=True)
class CycleResult:
    measurement: object
    record: dict
    files: dict
    manifest: dict
    canonical: bytes
    decision: Decision
    atom_event: dict | None


def curve_csv(samples, pressure_window_ms):
    start, end = pressure_window_ms
    if not all(type(t) in (int, float) and math.isfinite(t) for t in (start, end)) or end < start:
        raise ValueError("Vigane rõhuaken")
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("t_ms", "adc", "p_kpa"))
    previous = -math.inf
    selected = []
    pending = False
    for sample in samples:
        t, adc, pressure = (sample[name] for name in ("t_ms", "adc", "p_kpa"))
        if (type(t) not in (int, float) or not math.isfinite(t) or t <= previous
                or type(adc) is not int or not 0 <= adc <= 4095
                or pressure is not None and (type(pressure) not in (int, float)
                                             or not math.isfinite(pressure) or abs(pressure) > 1e100)):
            raise ValueError("Vigane või järjestamata rõhuproov")
        previous = t
        writer.writerow((t, adc, pressure))
        if start <= t <= end:
            if pressure is None or adc in {0, 4095}:
                pending = True
            else:
                selected.append(pressure)
    pressure = mean(selected) if selected and not pending else None
    return (stream.getvalue().encode() if previous > -math.inf else None), pressure


def original_jpeg(data):
    if data is None:
        return False
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != "JPEG":
                return False
            image.verify()
            return True
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        return False


def finish_cycle(contract, vision, context, *, image, samples, pressure_window_ms,
                 atom_event, label_evidence=None, absence_ref=None, alarm=None,
                 syringe_weighing=None, controller=None):
    """Töötle üks broneeritud tsükkel. Edastamiseks kasuta tagastatud baite muutmata."""
    try:
        return _finish(contract, vision, context, image, samples, pressure_window_ms,
                       atom_event, label_evidence, absence_ref, alarm, syringe_weighing, controller)
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as error:
        if controller is not None:
            controller.stop("invalid_cycle_evidence")
        raise ValueError(f"Tsükli tõend ei kehti: {error}") from error


def _finish(contract, vision, context, image, samples, pressure_window_ms,
            event, evidence, absence_ref, alarm, syringe_weighing, controller):
    identity = key(context)
    team, station, cycle = identity
    derived = {"pressure_kpa", "drop_area_mm2", "label", "label_source", "label_ref",
               "curve", "image", "measurement_status", "cycle_status", "syringe_g", "note"}
    if set(context) - (set(FIELDS) - derived):
        raise ValueError("Seadistus sisaldab tuletatavaid või tundmatuid välju")
    if controller is not None and (context["mode"] != controller.mode
                                   or context["drop_target_mm2"] != controller.target):
        raise ValueError("Juhtimisviis või siht erineb kinnitatud seadistusest")
    if event is not None and (key(event) != identity or event["result"] not in {"completed", "aborted"}
                              or not event.get("boot_id") or not event.get("operation_id")
                              or event.get("event_id") != f'{event["boot_id"]}-{event["operation_id"]}'):
        raise ValueError("Atomi lõpusündmus ei vasta tsüklile")
    if alarm is not None and (not isinstance(alarm, str) or not alarm.strip()):
        raise ValueError("Alarm vajab põhjust")
    syringe_g = None
    if syringe_weighing is not None:
        if (key(syringe_weighing) != identity
                or syringe_weighing["after_run_cycle"] != context["run_cycle"]
                or not syringe_weighing["ref"] or syringe_weighing["mass_g"] is None):
            raise ValueError("Kaalumine peab kuuluma sellele tsüklile")
        syringe_g = syringe_weighing["mass_g"]
    curve, pressure = curve_csv(samples, pressure_window_ms)
    jpeg = original_jpeg(image)
    measurement = vision.measure(image if jpeg else None, absence_ref=absence_ref)
    if image is not None and not jpeg:
        measurement = type(measurement)("not_measured", "original_jpeg_required", {},
                                        {**measurement.provenance, "image_sha256": contract.record.digest(image)})
    scenario, source, ref = (None, None, None) if evidence is None else (
        evidence["label"], evidence["source"], evidence["ref"])
    controls = {"blocked", "empty"}
    if evidence is not None and (scenario is None or source is None or not ref
                                 or scenario in controls and source == "image"):
        raise ValueError("Olukord vajab sõltumatut tõendit")
    outcome = "completed" if event and event["result"] == "completed" and curve else "aborted"
    reasons = []
    if outcome == "aborted":
        reasons.append("missing_pressure_curve" if event and event["result"] == "completed"
                       else "aborted_or_unconfirmed_execution")
    if alarm:
        reasons.append(alarm)
    missing_pressure = outcome == "completed" and scenario == "normal" and pressure is None
    if missing_pressure:
        reasons.append("missing_measured_pressure")
    if measurement.reason:
        reasons.append(measurement.reason)
    if scenario is None:
        reasons.append("scenario_unconfirmed")
    if event and event.get("source_kind") == "synthetic":
        reasons.append("SYNTHETIC")
    stem = f"{team}/{station}/{cycle}"
    curve_ref = f"curves/{stem}.csv" if curve else None
    image_ref = f"images/{stem}.jpg" if jpeg else None
    files = {name: data for name, data in ((curve_ref, curve), (image_ref, image)) if name}
    row = contract.validate(dict(context, pressure_kpa=pressure, drop_area_mm2=measurement.area,
                                 label=scenario, label_source=source, label_ref=ref, syringe_g=syringe_g,
                                 curve=curve_ref, image=image_ref, measurement_status=measurement.status,
                                 cycle_status=outcome, note=" | ".join(reasons) or None))
    manifest = contract.artifacts(row, files)
    canonical = contract.record.canonical(row)
    if controller is None:
        reason = alarm or (scenario if scenario in controls else None) or (
            "uncertain_execution" if outcome != "completed" else measurement.reason) or (
            "missing_measured_pressure" if missing_pressure else "no_controller")
        decision = Decision(None, reason=reason)
    else:
        decision = controller.observe(identity, row["pulse_ms"], measurement, scenario,
                                      outcome=outcome,
                                      alarm=alarm or ("missing_measured_pressure" if missing_pressure else None))
    return CycleResult(measurement, row, files, manifest, canonical, decision,
                       dict(event) if event is not None else None)
