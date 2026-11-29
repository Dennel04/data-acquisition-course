"""CSV ja Smart Solutionsi validaatori adapter."""

import csv
import hashlib
import importlib
import io
import math
import re
from pathlib import Path
import sys
from types import ModuleType

FIELDS = tuple("""
cycle team t tip pressure_kpa pulse_ms drop_area_mm2 drop_target_mm2 label label_source
syringe_g curve image schema_version station_id run_id run_cycle series mode
pressure_setpoint_kpa measurement_status label_ref cad_config_id workflow_version
cycle_status duration_s note
""".split())
INTEGERS = {"cycle", "pulse_ms", "run_cycle"}
REALS = {"tip", "pressure_kpa", "drop_area_mm2", "drop_target_mm2", "syringe_g",
         "pressure_setpoint_kpa", "duration_s"}
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def key(row):
    team, station, cycle = (row[name] for name in ("team", "station_id", "cycle"))
    if (any(type(s) is not str or not IDENTIFIER.fullmatch(s) for s in (team, station))
            or type(cycle) is not int or not 0 < cycle < 2**63):
        raise ValueError("Vigane tsüklivõti")
    return team, station, cycle


def csv_read(stream):
    reader = csv.DictReader(stream)
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError("Vigane CSV päis")
    rows = []
    seen = set()
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"CSV real {reader.line_num} on vale arv välju")
        for field, value in row.items():
            if value == "":
                row[field] = None
            elif field in INTEGERS:
                if not re.fullmatch(r"[1-9][0-9]{0,18}", value) or int(value) >= 2**63:
                    raise ValueError(f"Vigane {field}")
                row[field] = int(value)
            elif field in REALS:
                row[field] = float(value)
                if not math.isfinite(row[field]) or abs(row[field]) > 1e100:
                    raise ValueError(f"Vigane {field}")
        identity = key(row)
        if identity in seen:
            raise ValueError("Korduv tsüklivõti")
        seen.add(identity)
        rows.append(row)
    return rows


def csv_export(rows, contract):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, FIELDS)
    writer.writeheader()
    seen = set()
    for raw in rows:
        row = contract.validate(raw)
        identity = key(row)
        if identity in seen:
            raise ValueError("Korduv tsüklivõti")
        seen.add(identity)
        writer.writerow(row)
    return stream.getvalue()


class SmartContract:
    """Eraldi paketinimi jätab kohaliku ja välise src paketi lahku."""

    def __init__(self, checkout):
        root = Path(checkout).resolve() / "smart-solutions/lab4"
        if not (root / "src/record.py").is_file():
            raise FileNotFoundError(f"Nutikate Lahenduste Lab 4 puudub: {root}")
        self.package = "_da4_smart_" + hashlib.sha256(str(root).encode()).hexdigest()[:20]
        package = sys.modules.setdefault(self.package, ModuleType(self.package))
        package.__path__ = [str(root)]
        self.record = self.module("src.record")
        if tuple(self.record.FIELDS) != FIELDS:
            raise ValueError("Nutikate Lahenduste 27 välja ei ühti")

    def module(self, name):
        return importlib.import_module(f"{self.package}.{name}")

    def validate(self, row):
        return self.record.validate(row)

    def artifacts(self, row, files):
        manifest = self.record.manifest_for(files)
        self.record.validate_manifest(row, manifest)
        return manifest
