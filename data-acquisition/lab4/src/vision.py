"""Seansipõhine pildikontroll Lab 3 mõõtja ees."""

from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from scipy.ndimage import binary_erosion, binary_fill_holes, label, laplace

_spec = spec_from_file_location("_da3_drop_logger",
                                Path(__file__).resolve().parents[2] / "lab3/src/drop_logger.py")
_lab3 = module_from_spec(_spec)
_spec.loader.exec_module(_lab3)
number = _lab3.number


@dataclass(frozen=True)
class Measurement:
    status: str
    reason: str | None
    values: dict
    provenance: dict
    contour: Image.Image | None = None

    @property
    def area(self):
        return self.values.get("area_mm2")


def pixels(data):
    with Image.open(BytesIO(data)) as image:
        return np.asarray(ImageOps.exif_transpose(image).convert("L"))


def roi_bounds(roi, shape):
    if len(roi) != 4 or any(type(n) is not int for n in roi):
        raise ValueError("ROI vajab nelja täisarvu")
    x0, y0, x1, y1 = roi
    if not (0 <= x0 < x1 <= shape[1] and 0 <= y0 < y1 <= shape[0]):
        raise ValueError("ROI väljub kaadrist")
    return slice(y0, y1), slice(x0, x1)


class Vision:
    def __init__(self, config, scale_image):
        self.scale = Path(scale_image).read_bytes()
        shape = pixels(self.scale).shape
        self.config_id = config["calibration_id"]
        if not isinstance(self.config_id, str) or not self.config_id.strip():
            raise ValueError("Kalibratsiooni tunnus puudub")
        if tuple(config["image_size"]) != shape[::-1]:
            raise ValueError("Skaalafoto mõõtmed erinevad seansi seadistusest")
        self.shape = shape
        self.roi = tuple(config["roi"])
        self.crop = roi_bounds(self.roi, shape)
        self.focus = roi_bounds(config["focus_roi"], shape)
        self.threshold = config["threshold"]
        self.calibration = deepcopy(config["calibration"])
        self.layer_height = config.get("layer_height_mm")
        if type(config.get("geometry_confirmed", False)) is not bool:
            raise ValueError("Geomeetria kinnitus peab olema tõeväärtus")
        if self.layer_height is not None:
            number(self.layer_height, "kihi kõrgus", True)
            if config.get("geometry_confirmed") is not True or not config.get("geometry_ref"):
                raise ValueError("Ruumala vajab kinnitatud kihi geomeetriat ja tõendiviidet")

        q = config["quality"]
        self.background = tuple(number(v, "taust") for v in q["background_range"])
        self.focus_min = number(q["focus_min"], "teravus", True)
        self.area_limits = tuple(q["area_px_range"])
        self.glare = q["glare_level"]
        self.glare_max = number(q["max_glare_fraction"], "peegeldus")
        self.bridge = q["merge_erosion_px"]
        if not (len(self.background) == 2 and type(self.threshold) is int
                and 0 <= self.threshold < self.background[0]
                <= self.background[1] <= 255 and type(self.glare) is int
                and self.threshold < self.glare <= 255 and 0 <= self.glare_max < 1
                and len(self.area_limits) == 2 and all(type(v) is int for v in self.area_limits)
                and 0 < self.area_limits[0] <= self.area_limits[1]
                and type(self.bridge) is int and self.bridge > 0):
            raise ValueError("Vigased pildikvaliteedi piirid")
        self._check_scale()
        self.provenance = {
            "algorithm": "Lab 3 image_measure + Lab 4 quality checks",
            "calibration_id": self.config_id, "scale_sha256": sha256(self.scale).hexdigest(),
            "calibration": self.calibration, "image_size": list(shape[::-1]),
            "roi": self.roi, "focus_roi": tuple(config["focus_roi"]),
            "threshold": self.threshold, "quality": deepcopy(q), "geometry_ref": config.get("geometry_ref"),
        }

    def _check_scale(self):
        points = self.calibration["points_px"]
        if len(points) != 2 or any(len(point) != 2 for point in points):
            raise ValueError("Vigased skaalapunktid")
        points = np.array([[number(v, "skaalapunkt") for v in point] for point in points])
        span = float(np.linalg.norm(points[1] - points[0]))
        mm = number(self.calibration["distance_mm"], "skaala mm", True)
        if (np.any(points < 0) or np.any(points >= self.shape[::-1]) or span <= 0
                or not 0 <= number(self.calibration["distance_uncertainty_mm"], "määramatus") < mm
                or not 0 <= number(self.calibration.get("point_uncertainty_px", 1), "määramatus") < span / 2):
            raise ValueError("Vigane skaala või määramatus")

    def measure(self, image_bytes, *, absence_ref=None):
        provenance = deepcopy(self.provenance)
        provenance["image_sha256"] = sha256(image_bytes).hexdigest() if image_bytes is not None else None

        def invalid(reason):
            return Measurement("not_measured", reason, {}, provenance)

        if image_bytes is None:
            return invalid("missing_image")
        try:
            gray = pixels(image_bytes)
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
            return invalid("invalid_image")
        if gray.shape != self.shape:
            return invalid("image_dimensions")
        crop = gray[self.crop]
        background = float(np.median(crop))
        if not self.background[0] <= background <= self.background[1]:
            return invalid("exposure")
        provenance["focus_score"] = float(np.std(laplace(gray[self.focus].astype(float))))
        if provenance["focus_score"] < self.focus_min:
            return invalid("blur")
        mask = crop <= self.threshold
        _, count = label(mask)
        if count == 0:
            if isinstance(absence_ref, str) and absence_ref.strip():
                return Measurement("no_drop", None, {"area_px": 0, "area_mm2": 0.0},
                                   {**provenance, "absence_ref": absence_ref})
            return invalid("absence_unconfirmed")
        if count != 1:
            return invalid("multiple_components")
        if mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any():
            return invalid("roi_boundary")
        if not self.area_limits[0] <= mask.sum() <= self.area_limits[1]:
            return invalid("contour_area")
        eroded = binary_erosion(mask, iterations=self.bridge)
        if label(eroded)[1] != 1:
            return invalid("merged_or_thin_contour")
        filled = binary_fill_holes(mask)
        if np.count_nonzero(filled & (crop >= self.glare)) / filled.sum() > self.glare_max:
            return invalid("reflection")
        values, contour = _lab3.image_measure(BytesIO(image_bytes), BytesIO(self.scale),
                                              self.calibration, self.roi, self.threshold,
                                              self.layer_height)
        return Measurement("measured", None, values, provenance, contour)
