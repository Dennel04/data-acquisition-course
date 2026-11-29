"""Kõik pildid ja mõõtearvud siin on sünteetilised testid."""

from copy import deepcopy
from io import BytesIO, StringIO
from itertools import product
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw, ImageFilter

from notebooks import analysis
from src.controller import Controller, quantize
from src.cycle import finish_cycle
from src.experiment_plan import generate
from src.model import Model, _compare_groups, fit_models, fit_variant, prior_fill, score
from src.records import FIELDS, SmartContract, csv_export, csv_read, key
from src.vision import Measurement, Vision


CHECKOUT = os.environ.get("DA4_SMART_CHECKOUT")


def frame(kind="drop"):
    image = Image.new("RGB", (100, 80), (180,)*3)
    draw = ImageDraw.Draw(image)
    for x in range(0, 100, 4):
        draw.rectangle((x, 0, x+1, 10), fill=(50,)*3)
    if kind == "drop":
        draw.ellipse((36, 30, 58, 52), fill=(30,)*3)
    elif kind == "reflection":
        draw.ellipse((36, 30, 58, 52), fill=(30,)*3)
        draw.rectangle((43, 37, 50, 44), fill="white")
    elif kind == "boundary":
        draw.ellipse((2, 25, 21, 44), fill=(30,)*3)
    elif kind == "multiple":
        draw.rectangle((32, 26, 39, 33), fill=(30,)*3)
        draw.rectangle((47, 39, 54, 46), fill=(30,)*3)
    elif kind == "merged":
        draw.rectangle((29, 26, 40, 40), fill=(30,)*3)
        draw.rectangle((49, 26, 60, 40), fill=(30,)*3)
        draw.rectangle((41, 33, 48, 33), fill=(30,)*3)
    elif kind == "noise":
        draw.point((37, 33), fill=(30,)*3)
    elif kind == "exposure":
        draw.rectangle((9, 18, 91, 69), fill="white")
    elif kind == "blur":
        image = image.filter(ImageFilter.GaussianBlur(radius=4))
    stream = BytesIO()
    image.save(stream, format="JPEG", quality=100, subsampling=0)
    return stream.getvalue()


def config():
    return {
        "calibration_id": "synthetic-scale", "image_size": [100, 80],
        "roi": [10, 20, 90, 67], "focus_roi": [5, 1, 92, 9], "threshold": 100,
        "calibration": {"points_px": [[20, 20], [70, 20]], "distance_mm": 5,
                        "distance_uncertainty_mm": .02, "point_uncertainty_px": .25},
        "quality": {"background_range": [140, 220], "focus_min": 20,
                    "area_px_range": [35, 900], "glare_level": 240,
                    "max_glare_fraction": .04, "merge_erosion_px": 2},
    }


class Images(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.scale = self.root/"scale.jpg"
        self.scale.write_bytes(frame("blank"))
        self.vision = Vision(config(), self.scale)

    def test_measure(self):
        raw = frame()
        result = self.vision.measure(raw)
        self.assertEqual(result.status, "measured")
        self.assertAlmostEqual(result.area, result.values["area_px"] * .01)
        self.assertEqual(result.provenance["calibration_id"], "synthetic-scale")
        self.assertIsNotNone(result.contour)
        self.assertNotIn("volume_ul", result.values)

    def test_quality_failures(self):
        for kind, reason in (("reflection", "reflection"), ("boundary", "roi_boundary"),
                             ("multiple", "multiple_components"), ("merged", "merged_or_thin_contour"),
                             ("noise", "contour_area"), ("exposure", "exposure"), ("blur", "blur")):
            with self.subTest(kind=kind):
                result = self.vision.measure(frame(kind), absence_ref="synthetic-check")
                self.assertEqual((result.status, result.reason, result.area), ("not_measured", reason, None))

    def test_invalid_and_absent_frames(self):
        for data in (None, b"bad JPEG"):
            self.assertIsNone(self.vision.measure(data, absence_ref="synthetic-check").area)
        self.assertEqual(self.vision.measure(frame("blank")).status, "not_measured")
        absent = self.vision.measure(frame("blank"), absence_ref="synthetic secondary check")
        self.assertEqual((absent.status, absent.area), ("no_drop", 0))
        stream = BytesIO()
        Image.new("L", (10, 10)).save(stream, format="JPEG")
        self.assertEqual(self.vision.measure(stream.getvalue()).reason, "image_dimensions")

    def test_invalid_calibration_and_optional_volume(self):
        bad = config()
        bad["calibration"]["points_px"][1] = [100, 20]
        with self.assertRaises(ValueError):
            Vision(bad, self.scale)
        geometry = {**config(), "layer_height_mm": .3}
        with self.assertRaises(ValueError):
            Vision(geometry, self.scale)
        valid = Vision(dict(geometry, geometry_confirmed=True, geometry_ref="synthetic"), self.scale).measure(frame())
        self.assertAlmostEqual(valid.values["volume_ul"], valid.area * .3)

    def test_reference_comparison_including_zero(self):
        for name, kind in (("drop.jpg", "drop"), ("blank.jpg", "blank")):
            (self.root/name).write_bytes(frame(kind))
        report = analysis.reference_comparison(self.vision, [
            dict(image="drop.jpg", area_mm2=2, review_ref="synthetic"),
            dict(image="blank.jpg", area_mm2=0, review_ref="synthetic", absence_ref="second synthetic check"),
            dict(image="missing.jpg", area_mm2=1, review_ref="synthetic"),
        ], self.root)
        self.assertEqual((report["evaluated"], report["invalid"]), (2, 1))
        self.assertEqual(report["rows"][1]["delta_mm2"], 0)
        self.assertIsNone(report["rows"][1]["delta_pct"])


class Weighing(unittest.TestCase):
    def test_strict_resolution_and_volume(self):
        exactly = analysis.gravimetric(10, 10.50, 5, 1.25, .01, pilot_mass_g=.1)
        self.assertFalse(exactly["resolution_pass"])
        self.assertEqual(exactly["minimum_drops_at_pilot_mass"], 6)
        self.assertAlmostEqual(exactly["mean_scale_volume_ul"], 80)
        more = analysis.gravimetric(10, 10.51, 5, 1.25, .01, areas_mm2=[102]*5,
                                    layer_height_mm=.8, geometry_ref="synthetic")
        self.assertTrue(more["resolution_pass"])
        self.assertAlmostEqual(more["signed_difference_pct"], 0)
        with self.assertRaises(ValueError):
            analysis.gravimetric(10, 10.51, 5, 1, .01, areas_mm2=[1]*5, layer_height_mm=.8)


class Regression(unittest.TestCase):
    @staticmethod
    def rows():
        return [dict(pulse_ms=u, pressure_kpa=p, tip=d, fill=f, syringe_id=group,
                     drop_area_mm2=1 + u*.02 + u*u*.0004 + p*.02 + d + f)
                for group, u, p, d, f in product(("train-a", "train-b", "control"),
                                                  (20, 40, 60), (5, 10), (.3, .6), (.1, .9))]

    def test_grouped_compare_and_inverse(self):
        synthetic = self.rows()
        train = [row for row in synthetic if row["syringe_id"] != "control"]
        holdout = [row for row in synthetic if row["syringe_id"] == "control"]
        chosen, variants = _compare_groups(train, holdout, ["train-a", "train-b"], "syringe_id")
        self.assertEqual(chosen, "quadratic_fill")
        self.assertEqual(len(variants), 4)
        self.assertLess(variants[chosen]["control"]["rmse_mm2"], 1e-10)
        model = variants[chosen]["model"]
        area = model.predict(40, 5, .3, fill=.9)
        self.assertAlmostEqual(model.inverse(area, 5, .3, fill=.9), 40)
        for invalid in ((area, 15, .3), (100, 10, .6), (area, 5, .4)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                model.inverse(*invalid, fill=.9)
        with self.assertRaisesRegex(ValueError, "Pärisandmetest"):
            fit_models(synthetic, ["control"])

    def test_ambiguous_quadratic(self):
        # A=(pulse-50)^2/100 + 1 has two roots for A=2.
        model = Model(True, False, [50, 5, .5], [10, 1, 1], [1, 0, 0, 0, 1],
                      {"0.5": [(20, 80), (5, 5), (.5, .5)]}, {"0.5": [[-3, 0], [3, 0]]})
        with self.assertRaisesRegex(ValueError, "mitu impulssi"):
            model.inverse(2, 5, .5)

    def test_weighing_as_of(self):
        rows = [dict(run_id="A", syringe_id="one", run_cycle=i) for i in (1, 25, 26)]
        events = [dict(run_id="A", syringe_id="one", after_run_cycle=i, mass_g=mass)
                  for i, mass in ((0, 14), (25, 12), (40, 11))]
        result = prior_fill(rows, events, {"one": [10, 15]})
        self.assertEqual([r["fill"] for r in result], [.8, .8, .4])
        self.assertNotIn("fill", rows[0])

    def test_joint_domain_rejects_extrapolation_inside_individual_ranges(self):
        train = [row for row in self.rows() if row["pulse_ms"] + 4 * row["pressure_kpa"] <= 80]
        model = fit_variant(train, quadratic=False, with_fill=True)
        area = model.predict(40, 10, .3, fill=.9)
        self.assertAlmostEqual(model.inverse(area, 10, .3, fill=.9), 40)
        with self.assertRaisesRegex(ValueError, "Seadistuste kooslus"):
            model.predict(60, 10, .3, fill=.9)
        extrapolated_target = model.predict(60, 5, .3, fill=.9) + .1
        with self.assertRaises(ValueError):
            model.inverse(extrapolated_target, 10, .3, fill=.9)
        outside = {**train[0], "pulse_ms": 60, "pressure_kpa": 10}
        report = score(model, [train[0], outside])
        self.assertEqual(report["outside_supported_domain"], 1)
        self.assertEqual(report["within_domain"]["n"], 1)


class Control(unittest.TestCase):
    measured = Measurement("measured", None, {"area_mm2": 4}, {})

    def test_integer_bounds_modes_and_same_cycle_retry(self):
        self.assertEqual(quantize(7.5, 2, 9).pulse_ms, 8)
        self.assertTrue(quantize(10, 2, 9).saturated)
        model = Model(False, False, [10, 5, .5], [1, 1, 1], [5, 1, 0, 0],
                      {"0.5": [(6, 12), (5, 5), (.5, .5)]}, {"0.5": [[-4, 0], [2, 0]]})
        for mode, expected in (("recipe", 10), ("feedback", 12), ("model_feedback", 12)):
            control = Controller(mode, 5, 4, 6, 12)
            self.assertEqual(control.start(recipe_ms=10, model=model, pressure=5, tip=.5).pulse_ms, 10)
            args = (("T", "S", 1), 10, self.measured, "normal")
            first = control.observe(*args, outcome="completed")
            self.assertEqual(first.pulse_ms, expected)
            replay = control.observe(*args, outcome="completed")
            self.assertEqual((replay.pulse_ms, replay.reason), (None, "cycle_already_processed"))
            self.assertEqual(control.current, first.pulse_ms)
            self.assertEqual(first.saturated, mode != "recipe")

    def test_unsafe_outcomes_latch(self):
        invalid = Measurement("not_measured", "blur", {}, {})
        for image, label, outcome, alarm in (
            (invalid, "normal", "completed", None), (self.measured, "blocked", "completed", None),
            (self.measured, "empty", "completed", None), (self.measured, "normal", "aborted", None),
            (self.measured, "normal", "completed", "comparator_alarm"),
            (Measurement("no_drop", None, {"area_mm2": 0}, {}), "normal", "completed", None),
            (Measurement("measured", None, {"area_mm2": 0}, {}), "normal", "completed", None),
        ):
            with self.subTest(label=label, outcome=outcome, alarm=alarm):
                c = Controller("feedback", 5, 4, 6, 12)
                c.start(recipe_ms=10)
                self.assertIsNone(c.observe(("T", "S", 1), 10, image, label,
                                            outcome=outcome, alarm=alarm).pulse_ms)
                self.assertIsNone(c.observe(("T", "S", 2), 10, self.measured, "normal",
                                            outcome="completed").pulse_ms)
                with self.assertRaises(ValueError):
                    c.recover("")
                c.recover("synthetic operator")
                self.assertEqual(c.start(recipe_ms=10).pulse_ms, 10)

    def test_recovery_does_not_reuse_an_old_decision(self):
        c = Controller("feedback", 5, 1, 6, 12)
        c.start(recipe_ms=10)
        args = (("T", "S", 1), 10, self.measured, "normal")
        self.assertEqual(c.observe(*args, outcome="completed").pulse_ms, 11)
        c.stop("invalid_cycle_evidence")
        c.recover("synthetic operator")
        c.start(recipe_ms=10)
        self.assertEqual(c.observe(*args, outcome="completed").reason, "cycle_identity_conflict")


class Analysis(unittest.TestCase):
    def test_random_plan(self):
        cfg = dict(seed=123, approved=True, approval_ref="synthetic-only", run_id="run",
                   cad_config_id="cad", workflow_version="v1", blocks=[
                       dict(block_id=mode, label=mode, syringe_id=f"s{i}", tip=.3+i*.1,
                            repeats=50, settings=[dict(pulse_ms=40, pressure_setpoint_kpa=5),
                                                  dict(pulse_ms=50, pressure_setpoint_kpa=7)])
                       for i, mode in enumerate(("normal", "blocked", "empty"))
                   ])
        result = generate(cfg)
        self.assertEqual(result, generate(deepcopy(cfg)))
        self.assertNotEqual(result["cycles"], generate(dict(cfg, seed=456))["cycles"])
        self.assertEqual(result["label_counts_planned"], {"normal": 100, "blocked": 100, "empty": 100})
        self.assertEqual(result["cycles"][0]["weigh_before"], ["series_start"])
        self.assertEqual(result["cycles"][24]["weigh_after"], ["every_25"])
        self.assertIn("syringe_out", result["cycles"][99]["weigh_after"])
        self.assertEqual(result["cycles"][100]["weigh_before"], ["syringe_in"])
        self.assertNotIn("drop_area_mm2", result["cycles"][0])
        with self.assertRaises(ValueError):
            generate(dict(cfg, approved=False))

    def test_comparison_figures_and_recovery(self):
        rows = [dict(run_cycle=i+1, run_id="synthetic", syringe_id="one",
                     cad_config_id="cad-a", workflow_version="v1", mode=analysis.MODES[i//100],
                     drop_target_mm2=5, drop_area_mm2=None if i == 99 else 5+i%2*.2,
                     cycle_status="completed", measurement_status="not_measured" if i == 99 else "measured",
                     label="normal", pulse_ms=10+i//100) for i in range(300)]
        report = analysis.compare(list(reversed(rows)), 5, 10, 12)
        self.assertEqual(report["blocks"][0]["within_tolerance_pct"], 99)
        self.assertFalse(report["blocks"][0]["qualifies_100_drops"])
        self.assertEqual(report["blocks"][2]["pulse_at_upper"], 100)
        with TemporaryDirectory() as directory:
            path = Path(directory)/"synthetic.png"
            analysis.plot_comparison(report, path)
            self.assertGreater(path.stat().st_size, 1000)
        new = [{**row, "syringe_id": "new", "after_syringe_replacement": i == 0,
                "drop_area_mm2": 6 if i == 0 else 5} for i, row in enumerate(rows[:4])]
        self.assertEqual(analysis.recovery(new, 5, 2)["drops_to_confirm"], 3)
        self.assertFalse(analysis.recovery(new, 5, 5)["recovered"])
        new[0].update(measurement_status="not_measured", drop_area_mm2=None)
        report = analysis.recovery(new, 5, 2)
        self.assertEqual((report["drops_to_confirm"], report["measured_drops_to_confirm"]), (3, 2))


@unittest.skipUnless(CHECKOUT, "Set DA4_SMART_CHECKOUT to verify Smart Solutions compatibility")
class Integration(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        scale = self.root/"scale.jpg"
        scale.write_bytes(frame("blank"))
        self.vision = Vision(config(), scale)
        self.contract = SmartContract(CHECKOUT)
        self.time = "2026-11-29T09:30:00Z"

    def cycle(self, cycle, image=frame(), label="normal", *, outcome="completed", pressure=True, **kwargs):
        context = dict(cycle=cycle, team="synthetic", station_id="test", t=self.time,
                       tip=.5, pulse_ms=10 if outcome == "completed" else None, drop_target_mm2=6,
                       schema_version="proposed-v1", run_id="synthetic",
                       run_cycle=cycle, series="verification", mode="feedback",
                       pressure_setpoint_kpa=10, cad_config_id="mock", workflow_version="v1",
                       duration_s=.2 if outcome == "completed" else None)
        event = None if outcome == "unknown" else dict(
            cycle=cycle, team="synthetic", station_id="test", boot_id="test-boot",
            operation_id=str(cycle), event_id=f"test-boot-{cycle}", result=outcome, source_kind="synthetic")
        samples = [dict(t_ms=t, adc=1000+t, p_kpa=6+t if pressure else None)
                   for t in (0, 5, 10)] if outcome == "completed" else []
        evidence = dict(label=label, source="human", ref="synthetic observation") if label else None
        return finish_cycle(self.contract, self.vision, context, image=image, samples=samples,
                            pressure_window_ms=(0, 5), atom_event=event, label_evidence=evidence, **kwargs)

    def test_real_validator_and_null_csv_roundtrip(self):
        control = Controller("feedback", 6, 1, 5, 12)
        control.start(recipe_ms=10)
        cases = [self.cycle(1, controller=control), self.cycle(2, image=b"bad jpeg"),
                 self.cycle(3, frame("blank"), "blocked", absence_ref="secondary synthetic observation"),
                 self.cycle(4, frame("blank"), "empty", absence_ref="secondary synthetic observation"),
                 self.cycle(5, None, None, outcome="unknown"),
                 self.cycle(6, frame("blank"), None, absence_ref="secondary synthetic observation")]
        rows = [case.record for case in cases]
        self.assertEqual(tuple(rows[0]), FIELDS)
        self.assertEqual(tuple(self.contract.record.FIELDS), FIELDS)
        self.assertEqual(csv_read(StringIO(csv_export(rows, self.contract))), rows)
        self.assertEqual((rows[0]["pressure_kpa"], rows[0]["pressure_setpoint_kpa"]), (8.5, 10))
        self.assertEqual(cases[0].files[rows[0]["image"]], frame())
        self.assertEqual((rows[1]["measurement_status"], rows[1]["drop_area_mm2"]), ("not_measured", None))
        self.assertEqual([(r["label"], r["drop_area_mm2"]) for r in rows[2:4]], [("blocked", 0), ("empty", 0)])
        self.assertEqual((rows[4]["cycle_status"], rows[4]["pulse_ms"], rows[4]["curve"]), ("aborted", None, None))
        self.assertEqual((rows[5]["label"], rows[5]["measurement_status"]), (None, "no_drop"))
        for case in cases:
            self.assertEqual(self.contract.record.canonical(case.record), case.canonical)
            self.contract.record.validate_manifest(case.record, case.manifest)
        with self.assertRaises(ValueError):
            self.contract.validate({**rows[0], "pulse_ms": 10.5})
        with self.assertRaises(ValueError):
            self.contract.validate({**rows[0], "pressure_kpa": float("inf")})
        with self.assertRaises(ValueError):
            self.contract.validate({**rows[0], "image": "images/other/test/1.jpg"})
        with self.assertRaises(ValueError):
            self.contract.validate({**rows[0], "t": "2026-11-29T09:30:00+00:00"})

    def test_in_process_retry_restart_and_scene(self):
        outbox_type = self.contract.module("src.outbox").Outbox
        receiver_api = self.contract.module("server.receiver")
        envelope = self.contract.module("server.mqtt").envelope
        workflow = self.contract.module("src.workflow")
        scene = workflow.Scene()
        demo = workflow.demo()
        positions = scene.preflight(demo)
        for step in demo["steps"]:
            scene.apply(step, positions)
        self.assertEqual(scene.snapshot()["holders"], [[2, 3, 4, 5], [1]])
        clock = [0]

        def queue():
            return outbox_type(self.root/"outbox.sqlite", "synthetic", "test", clock=lambda: clock[0])

        outbox = queue()
        result = self.cycle(outbox.reserve(self.time, 100_000))
        outbox.accept_atom(result.atom_event)
        outbox.finish(result.record, result.files)
        first = outbox.next_delivery()
        files = receiver_api.Files(self.root/"receiver")
        receiver = receiver_api.Receiver(self.root/"receiver.sqlite", files, {("synthetic", "test")})
        for name, data in result.files.items():
            files.put(name, key(result.record), data, result.manifest[name])
        topic = self.contract.record.topic("synthetic", "test", "cycles")
        ack = receiver.insert(topic, envelope(*first[:2]))
        self.assertEqual(ack["status"], "stored")
        # Esimene kinnitus jäi jaamal vastu võtmata.
        outbox = queue()
        self.assertIsNone(outbox.next_delivery())
        clock[0] = 1
        second = outbox.next_delivery()
        self.assertEqual(second, first)
        self.assertEqual(scene.snapshot()["holders"], [[2, 3, 4, 5], [1]])
        self.assertTrue(outbox.acknowledge(receiver.insert(topic, envelope(*second[:2]))))
        self.assertEqual(len(receiver.rows()), 1)
        exported = receiver.export()
        report = analysis.dataset([result.record], files.root, database_export=exported)
        self.assertEqual(report["reconciliation"], {"missing_in_db": [], "extra_in_db": [], "changed": []})
        self.assertEqual(outbox.reserve(self.time, 100_000), 2)
        aborted = self.cycle(2, None, None, outcome="aborted")
        outbox.finish(aborted.record, aborted.files)
        self.assertEqual(outbox.next_delivery()[0]["cycle_status"], "aborted")

    def test_mismatched_event_fails_closed(self):
        c = Controller("feedback", 6, 1, 5, 12)
        c.start(recipe_ms=10)
        row = self.cycle(1)
        with self.assertRaisesRegex(ValueError, "lõpusündmus"):
            finish_cycle(self.contract, self.vision,
                         {name: row.record[name] for name in ("cycle", "team", "station_id", "mode",
                                                               "drop_target_mm2")},
                         image=None, samples=[], pressure_window_ms=(0, 5),
                         atom_event={**row.atom_event, "cycle": 2}, controller=c)
        self.assertEqual(c.stop_reason, "invalid_cycle_evidence")

    def test_uncalibrated_pressure_stops_feedback_and_preserves_the_record(self):
        control = Controller("feedback", 6, 1, 5, 12)
        control.start(recipe_ms=10)
        result = self.cycle(1, pressure=False, controller=control)
        self.assertEqual((result.record["measurement_status"], result.record["pressure_kpa"]), ("measured", None))
        self.assertEqual(result.record["cycle_status"], "completed")
        self.assertIn("missing_measured_pressure", result.record["note"])
        self.assertIsNone(result.decision.pulse_ms)
        self.assertEqual(control.stop_reason, "missing_measured_pressure")

    def test_dataset_flags_missing_files_weighings_and_changed_database_row(self):
        cycle = self.cycle(25)
        row = {**cycle.record, "series": "dataset"}
        for name, data in cycle.files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        export = csv_export([{**row, "pressure_kpa": 10}], self.contract)
        report = analysis.dataset([row], self.root, database_export=export)
        self.assertEqual(report["qualifying"], 0)  # A synthetic row never counts as physical.
        self.assertEqual(report["reconciliation"]["changed"], [key(row)])
        self.assertEqual([event[-1] for event in report["missing_weighings"]], ["series_start", "every_25"])
        (self.root / row["image"]).unlink()
        report = analysis.dataset([row], self.root)
        self.assertEqual([item["field"] for item in report["missing_files"]], ["image"])

    def test_syringe_mass_belongs_to_the_current_cycle(self):
        event = dict(team="synthetic", station_id="test", cycle=25,
                     after_run_cycle=25, mass_g=6, ref="synthetic weighing")
        self.assertEqual(self.cycle(25, syringe_weighing=event).record["syringe_g"], 6)
        self.assertIsNone(self.cycle(26).record["syringe_g"])
        with self.assertRaisesRegex(ValueError, "Kaalumine"):
            self.cycle(26, syringe_weighing=event)


if __name__ == "__main__":
    unittest.main()
