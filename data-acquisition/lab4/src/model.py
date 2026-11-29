"""Tilga pindala regressioon ja pöördmudel päris mõõtmistele."""

from collections import Counter
from dataclasses import dataclass
import math
from statistics import mean

import numpy as np
from scipy.optimize import linprog


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e100


def prior_fill(rows, weighing_events, syringe_masses):
    """Seosta ainult samas jooksus enne impulssi kättesaadavaks muutunud kaal."""
    events = {}
    for event in weighing_events:
        group = event["run_id"], event["syringe_id"]
        tare, full = syringe_masses[event["syringe_id"]]
        mass = event["mass_g"]
        after = event["after_run_cycle"]
        if (not all(numeric(x) for x in (tare, full, mass)) or not 0 <= tare <= mass <= full
                or tare == full or type(after) is not int or after < 0):
            raise ValueError("Vigane süstla kaalumine")
        timeline = events.setdefault(group, {})
        if after in timeline:
            raise ValueError("Korduv kaalumine samal tsüklipiiril")
        timeline[after] = (mass - tare) / (full - tare)
    result = []
    for row in rows:
        timeline = events.get((row["run_id"], row["syringe_id"]), {})
        before = max((after for after in timeline if after < row["run_cycle"]), default=None)
        result.append({**row, "fill": timeline.get(before)})
    return result


def metrics(actual, predicted):
    actual, predicted = np.asarray(actual), np.asarray(predicted)
    error = predicted - actual
    absolute = np.abs(error)
    mean_actual = float(actual.mean())
    nonzero = actual != 0
    mae = float(absolute.mean())
    return {
        "n": len(actual), "mae_mm2": mae, "rmse_mm2": float(np.sqrt(np.mean(error**2))),
        "mean_reference_mm2": mean_actual,
        "mae_pct_of_mean_reference": 100 * mae / mean_actual if mean_actual > 0 else None,
        "mape_pct": float(np.mean(100 * absolute[nonzero] / np.abs(actual[nonzero]))) if nonzero.any() else None,
        "mape_n": int(nonzero.sum()),
    }


@dataclass(frozen=True)
class Model:
    quadratic: bool
    with_fill: bool
    center: list
    scale: list
    coefficients: list
    ranges_by_tip: dict
    support_by_tip: dict

    def supports(self, z, tip):
        """Kontrolli, kas sisend on selle otsiku õppepunktide kumeras kattes."""
        points = np.asarray(self.support_by_tip[format(float(tip), ".17g")])
        # Otsiku läbimõõt on juba fikseeritud. Katta tuleb impulsi, rõhu
        # ja vajadusel süstla täidetuse ühine piirkond.
        candidate = np.delete(z, 2)
        if np.any(np.all(points == candidate, axis=1)):
            return True
        constraints = np.vstack((points.T, np.ones(len(points))))
        return linprog(np.zeros(len(points)), A_eq=constraints,
                       b_eq=np.append(candidate, 1), bounds=(0, None), method="highs").success

    def feature_vector(self, pulse, pressure, tip, fill):
        values = [pulse, pressure, tip] + ([fill] if self.with_fill else [])
        if not all(numeric(value) for value in values):
            raise ValueError("Puuduv või vigane mudeli sisend")
        ranges = self.ranges_by_tip.get(format(float(tip), ".17g"))
        if not ranges or any(not low <= value <= high for value, (low, high) in zip(values, ranges)):
            raise ValueError("Seadistus väljub mudeli mõõdetud piirkonnast")
        return (np.asarray(values) - self.center) / self.scale

    def predict(self, pulse, pressure, tip, *, fill=None):
        z = self.feature_vector(pulse, pressure, tip, fill)
        if not self.supports(z, tip):
            raise ValueError("Seadistuste kooslus väljub mudeli mõõdetud piirkonnast")
        result = float(design(z[None, :], self.quadratic)[0] @ self.coefficients)
        if not math.isfinite(result) or result <= 0:
            raise ValueError("Mudeli pindala ei ole kasutatav")
        return result

    def inverse(self, target, pressure, tip, *, fill=None):
        if not numeric(target) or target <= 0 or not numeric(tip):
            raise ValueError("Vigane siht või otsik")
        ranges = self.ranges_by_tip.get(format(float(tip), ".17g"))
        if not ranges:
            raise ValueError("Otsik on mudelis toetamata")
        lo, hi = ranges[0]
        z = self.feature_vector(lo, pressure, tip, fill)
        coefficients = self.coefficients
        constant = coefficients[0] + np.dot(coefficients[2:1+len(z)], z[1:]) - target
        terms = ([coefficients[-1]] if self.quadratic else []) + [coefficients[1], constant]
        if max(abs(v) for v in terms[:-1]) < 1e-12:
            raise ValueError("Mudeli impulss ei ole üheselt määratav")
        roots = []
        for root in np.roots(terms):
            if abs(root.imag) > 1e-8:
                continue
            pulse = float(root.real * self.scale[0] + self.center[0])
            if not lo - 1e-8 <= pulse <= hi + 1e-8:
                continue
            pulse = min(max(pulse, lo), hi)
            if not self.supports(self.feature_vector(pulse, pressure, tip, fill), tip):
                continue
            if not any(math.isclose(pulse, previous, abs_tol=1e-8) for previous in roots):
                roots.append(pulse)
        if len(roots) != 1:
            raise ValueError("Siht on võimatu või annab mitu impulssi mõõdetud piirkonnas")
        return roots[0]


def design(z, quadratic):
    columns = [np.ones(len(z)), *z.T]
    if quadratic:
        columns.append(z[:, 0] ** 2)
    return np.column_stack(columns)


def fit_variant(rows, quadratic, with_fill):
    fields = ["pulse_ms", "pressure_kpa", "tip"] + (["fill"] if with_fill else [])
    x = np.asarray([[row[field] for field in fields] for row in rows], dtype=float)
    y = np.asarray([row["drop_area_mm2"] for row in rows])
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale == 0] = 1
    matrix = design((x - center) / scale, quadratic)
    coefficients, _, rank, _ = np.linalg.lstsq(matrix, y, rcond=None)
    if rank != matrix.shape[1] or len(rows) <= rank:
        raise ValueError("Pärisandmetes on liiga vähe sõltumatuid mõõtepunkte")
    ranges, support = {}, {}
    for tip in sorted(set(x[:, 2])):
        subset = x[x[:, 2] == tip]
        name = format(tip, ".17g")
        ranges[name] = list(zip(subset.min(axis=0).tolist(), subset.max(axis=0).tolist()))
        support[name] = np.unique(np.delete((subset - center) / scale, 2, axis=1), axis=0).tolist()
    return Model(quadratic, with_fill, center.tolist(), scale.tolist(), coefficients.tolist(), ranges, support)


def score(model, rows):
    fields = ["pulse_ms", "pressure_kpa", "tip"] + (["fill"] if model.with_fill else [])
    x = np.array([[row[field] for field in fields] for row in rows])
    actual = [row["drop_area_mm2"] for row in rows]
    predicted = design((x - model.center) / model.scale, model.quadratic) @ model.coefficients
    # Kontrollandmed võivad väljuda õppevahemikust. Raporteeri need eraldi,
    # kuid hoia sama kontrollvalim kõigil variantidel.
    supported = []
    for row in rows:
        try:
            z = model.feature_vector(row["pulse_ms"], row["pressure_kpa"], row["tip"], row["fill"])
            supported.append(model.supports(z, row["tip"]))
        except ValueError:
            supported.append(False)
    return dict(metrics(actual, predicted), outside_supported_domain=len(rows) - sum(supported),
                within_domain=metrics(np.asarray(actual)[supported], predicted[supported]) if any(supported) else None)


def fit_models(rows, control_groups, *, group_field="syringe_id"):
    """Nelja mudeli võrdlus ühisel, täidetusega pärisandmete alamhulgal."""
    if group_field not in {"syringe_id", "run_id"}:
        raise ValueError("Rühm peab olema süstal või mõõtejooks")
    if not control_groups or any(type(group) is not str or not group for group in control_groups):
        raise ValueError("Määra sõltumatud kontrollrühmad")
    control_groups = set(control_groups)
    exclusions = Counter()
    eligible = []
    for row in rows:
        if row.get("source_kind") != "physical" or not row.get("source_ref"):
            exclusions["physical_provenance_missing"] += 1
        elif (row.get("cycle_status"), row.get("measurement_status"), row.get("label")) != (
            "completed", "measured", "normal"
        ) or not row.get("label_source") or not row.get("label_ref"):
            exclusions["not_verified_normal_measurement"] += 1
        elif (not all(numeric(row.get(f)) for f in ("pulse_ms", "pressure_kpa", "tip", "drop_area_mm2"))
              or min(row["pulse_ms"], row["tip"], row["drop_area_mm2"]) <= 0
              or type(row["pulse_ms"]) is not int):
            exclusions["invalid_feature_or_area"] += 1
        elif not numeric(row.get("fill")) or not 0 <= row["fill"] <= 1:
            exclusions["fill_unavailable_for_common_subset"] += 1
        elif type(row.get(group_field)) is not str or not row[group_field].strip():
            exclusions["missing_group"] += 1
        else:
            eligible.append(row)
    train = [row for row in eligible if row[group_field] not in control_groups]
    control = [row for row in eligible if row[group_field] in control_groups]
    groups = sorted({row[group_field] for row in train})
    if len(groups) < 2 or {row[group_field] for row in control} != control_groups:
        raise ValueError(f"Pärisandmetest ei piisa õppe- ja kontrollrühmadeks: {dict(exclusions)}")
    # Mõõtes sama süstalt eri jooksudes ei tohi jooksupõhine jaotus lubada leket.
    if group_field == "run_id":
        owners = {}
        for row in eligible:
            if not row.get("syringe_id"):
                raise ValueError("Jooksupõhine jaotus vajab süstla tunnust lekke kontrollimiseks")
            if owners.setdefault(row["syringe_id"], row["run_id"]) != row["run_id"]:
                raise ValueError("Süstal esineb mitmes jooksus; jaga andmed süstla järgi")

    selected, variants = _compare_groups(train, control, groups, group_field)
    return selected, variants, {
        "group_field": group_field, "training_groups": groups, "control_groups": sorted(control_groups),
        "training_n": len(train), "control_n": len(control), "exclusions": dict(exclusions),
        "source_refs": sorted({row["source_ref"] for row in eligible}),
    }


def _compare_groups(train, control, groups, group_field):
    variants = {}
    for quadratic in (False, True):
        for with_fill in (False, True):
            name = ("quadratic" if quadratic else "linear") + ("_fill" if with_fill else "")
            losses = []
            for group in groups:
                fit = [row for row in train if row[group_field] != group]
                validation = [row for row in train if row[group_field] == group]
                losses.append(score(fit_variant(fit, quadratic, with_fill), validation)["mae_mm2"])
            variants[name] = {"validation_mae_mm2": mean(losses),
                              "model": fit_variant(train, quadratic, with_fill)}
    selected = min(variants, key=lambda name: variants[name]["validation_mae_mm2"])
    for entry in variants.values():
        entry["control"] = score(entry["model"], control)
    return selected, variants
