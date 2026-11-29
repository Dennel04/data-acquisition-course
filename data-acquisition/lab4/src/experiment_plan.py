"""Juhuslikusta kinnitatud seadistused. Väljund koosneb ainult plaanitud ridadest."""

from collections import Counter
from random import Random

from .model import numeric
from .records import IDENTIFIER

LABELS = ("normal", "blocked", "empty")


def generate(config):
    ids = [config[name] for name in ("run_id", "cad_config_id", "workflow_version")]
    if any(type(value) is not str or not IDENTIFIER.fullmatch(value) for value in ids):
        raise ValueError("Jooks, CAD ja töövoog vajavad kehtivaid tunnuseid")
    approval = config["approval_ref"]
    if config.get("approved") is not True or not isinstance(approval, str) or not approval.strip():
        raise ValueError("Kasuta ainult kinnitatud katsekorraldust ja seadistusi")
    seed = config["seed"]
    if type(seed) is not int:
        raise ValueError("Seeme peab olema täisarv")
    blocks = config["blocks"]
    counts = Counter()
    block_ids = set()
    for block in blocks:
        label, tip, syringe = (block[name] for name in ("label", "tip", "syringe_id"))
        ident, repeat = block["block_id"], block["repeats"]
        if (label not in LABELS or not numeric(tip) or tip <= 0
                or any(type(value) is not str or not IDENTIFIER.fullmatch(value) for value in (ident, syringe))
                or ident in block_ids or type(repeat) is not int or repeat < 1 or not block["settings"]):
            raise ValueError("Vigane seadistusplokk")
        block_ids.add(ident)
        for setting in block["settings"]:
            pulse = setting["pulse_ms"]
            if type(pulse) is not int or not 0 < pulse < 2**63 or not numeric(setting["pressure_setpoint_kpa"]):
                raise ValueError("Vigane impulss või rõhusiht")
        counts[label] += len(block["settings"]) * repeat
    if sum(counts.values()) < 300 or any(counts[label] < 2 for label in LABELS):
        raise ValueError("Plaan vajab vähemalt 300 tsüklit ja iga olukorra kordusi")
    settings = {(s["pulse_ms"], s["pressure_setpoint_kpa"], b["tip"])
                for b in blocks for s in b["settings"]}
    if any(len({s[i] for s in settings}) < 2 for i in range(3)):
        raise ValueError("Plaanis peab varieeruma impulss, rõhk ja otsik")

    random = Random(seed)
    block_order = list(blocks)
    random.shuffle(block_order)
    plan = []
    for block in block_order:
        settings = list(block["settings"]) * block["repeats"]
        random.shuffle(settings)
        changed = bool(plan) and plan[-1]["syringe_id"] != block["syringe_id"]
        if changed:
            plan[-1]["weigh_after"].append("syringe_out")
        for index, setting in enumerate(settings):
            cycle = len(plan) + 1
            weigh_before = ["series_start"] if cycle == 1 else []
            if index == 0 and changed:
                weigh_before.append("syringe_in")
            plan.append({
                "run_id": ids[0], "run_cycle": cycle, "cad_config_id": ids[1], "workflow_version": ids[2],
                "block_id": block["block_id"], "setup_pause_before": index == 0,
                "syringe_id": block["syringe_id"], "tip": block["tip"], "expected_label": block["label"],
                "planned_pulse_ms": setting["pulse_ms"], "pressure_setpoint_kpa": setting["pressure_setpoint_kpa"],
                "independent_label_evidence_required": True,
                "weigh_before": weigh_before, "weigh_after": ["every_25"] if cycle % 25 == 0 else [],
            })
    return {"source_kind": "plan", "seed": seed, "approval_ref": approval,
            "label_counts_planned": dict(counts), "cycles": plan}
