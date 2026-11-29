"""Impulsi otsus failidest. Käivitus ja taastamine jäävad operaatorile."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Decision:
    pulse_ms: int | None
    saturated: bool = False
    reason: str | None = None


def quantize(value, lower, upper):
    if not math.isfinite(value):
        raise ValueError("Impulss peab olema lõplik")
    clipped = min(max(value, lower), upper)
    whole = math.floor(clipped)
    return Decision(whole + (clipped - whole >= 0.5), clipped != value)


class Controller:
    def __init__(self, mode, target, gain, pulse_min_ms, pulse_max_ms):
        if mode not in ("recipe", "feedback", "model_feedback"):
            raise ValueError("Tundmatu juhtimisviis")
        if (type(pulse_min_ms) is not int or type(pulse_max_ms) is not int
                or not 0 < pulse_min_ms <= pulse_max_ms < 2**63 - 1024
                or type(target) not in (int, float) or not math.isfinite(target) or target <= 0
                or type(gain) not in (int, float) or not math.isfinite(gain) or gain < 0):
            raise ValueError("Vigane regulaatori seadistus")
        self.mode, self.target, self.gain = mode, target, gain
        self.lower, self.upper = pulse_min_ms, pulse_max_ms
        self.current = self.stop_reason = self._observation = None

    def start(self, *, recipe_ms=None, model=None, pressure=None, tip=None, fill=None):
        if self.stop_reason or self.current is not None:
            raise RuntimeError("Jätkamiseks on vaja operaatori kinnitatud taastamist")
        if self.mode == "model_feedback" and model is None:
            raise ValueError("Mudeli ja tagasiside režiim vajab sobitatud mudelit")
        pulse = model.inverse(self.target, pressure, tip, fill=fill) if self.mode == "model_feedback" else recipe_ms
        if type(pulse) not in (int, float) or not self.lower <= pulse <= self.upper:
            raise ValueError("Algimpulss jääb kinnitatud piiridest välja")
        initial = quantize(pulse, self.lower, self.upper)
        if self.mode == "model_feedback":
            model.predict(initial.pulse_ms, pressure, tip, fill=fill)
        self.current = initial.pulse_ms
        return initial

    def stop(self, reason):
        self.stop_reason = self.stop_reason or reason
        return Decision(None, reason=self.stop_reason)

    def recover(self, operator_ref):
        if not isinstance(operator_ref, str) or not operator_ref.strip():
            raise ValueError("Taastamiseks on vaja operaatori kinnitust")
        self.current = self.stop_reason = None
        if self._observation is not None:
            identity, fingerprint, _ = self._observation
            self._observation = (identity, fingerprint, None)

    def observe(self, identity, commanded, measurement, scenario, *, outcome, alarm=None):
        area = measurement.area
        fingerprint = (commanded, measurement.status, area, scenario, outcome, alarm)
        if self.stop_reason:
            return self.stop(self.stop_reason)
        if self._observation:
            previous, evidence, decision = self._observation
            if decision is not None and identity == previous and fingerprint == evidence:
                return Decision(None, reason="cycle_already_processed")
            if identity[:2] != previous[:2] or identity[2] <= previous[2]:
                return self.stop("cycle_identity_conflict")
        if alarm or outcome != "completed" or scenario in {"blocked", "empty"}:
            decision = self.stop(alarm or (scenario if outcome == "completed" else "uncertain_execution"))
        elif type(commanded) is not int or self.current != commanded:
            decision = self.stop("command_mismatch")
        elif scenario != "normal" or measurement.status != "measured":
            decision = self.stop(measurement.reason or "unconfirmed_or_missing_drop")
        elif type(area) not in (int, float) or not 0 < area <= 1e100:
            decision = self.stop("invalid_area")
        else:
            error = self.target - area
            requested = commanded if self.mode == "recipe" else commanded + self.gain * error
            if math.isfinite(requested):
                decision = quantize(requested, self.lower, self.upper)
                self.current = decision.pulse_ms
            else:
                decision = self.stop("invalid_correction")
        self._observation = (identity, fingerprint, decision)
        return decision
