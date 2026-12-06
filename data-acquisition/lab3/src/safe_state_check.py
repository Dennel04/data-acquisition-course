"""DA3 bench: checklist item 1 — pressure on the syringe branch with the valve unpowered vs. powered.

Streams the pressure ADC (DA3_VALVE_V1, 100 Hz) and records labelled phases. The operator
changes the bench between phases (relay Grove cable, pump) and presses Enter.

    python safe_state_check.py --port COM4                       # pump switched by hand
    python safe_state_check.py --port COM4 --mg400-url http://127.0.0.1:8000 --operator-present

Phases:
  1 baseline   relay cable OUT, pump OFF          -> atmosphere
  2 safe       relay cable OUT, pump BLOWING      -> must stay at atmosphere
  3 powered    relay cable IN,  pump BLOWING, dispense 2000 ms -> pressure rises

With --mg400-url the script acquires exclusive access to the Atom USB port before
contacting mg400-base. It connects the robot if needed (no Enable: the pump is only
DO lines, arm motors stay off), then switches the pump through mg400-base
(POST /api/pump, Lab 2 HttpPump reused, not copied): blow only while a phase records,
off after every phase, on Ctrl+C and on any error. Team decision 05.12.2026 (Denys):
automated pump use is allowed while an operator watches the bench -> --operator-present.

Writes data/safe_state_<timestamp>/raw.jsonl (every Atom line, unchanged) and summary.csv.
"""
import argparse
import csv
import json
import statistics
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import serial  # pyserial

LAB3 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB3.parent / "lab2" / "src" / "python"))
from pulse_series import HttpPump  # noqa: E402  (Lab 2, used on 15.11.2026 for 30+30 pulses)

# (name, bench setup shown to the operator, pump mode while recording, dispense ms)
PHASES = [
    ("baseline", "Grove-kaabel releest VÄLJAS, pump väljas", "off", None),
    ("safe", "Grove-kaabel releest VÄLJAS, pump PUHUB", "blow", None),
    ("powered", "Grove-kaabel releel SEES, pump PUHUB (dispense 2000 ms)", "blow", 2000),
]
PUMP_SETTLE_S = 1.0  # let the pressure settle after the pump starts, before recording


def collect(ser, raw, seconds, phase, dispense_ms=None):
    samples = []
    if dispense_ms:
        ser.write((json.dumps({"cmd": "dispense", "ms": dispense_ms}) + "\n").encode())
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        b = ser.readline()
        if not b:
            continue
        text = b.decode("ascii", "replace").strip()
        raw.write(json.dumps({"host_t": time.time(), "phase": phase, "line": text}) + "\n")
        try:
            msg = json.loads(text)
        except json.JSONDecodeError:
            continue
        if "adc" in msg:
            samples.append((msg["adc"], msg.get("valve", 0)))
        elif msg.get("ev"):
            print("   ", text)
    return samples


def ensure_connected(url, ip=None, transport=urllib.request.urlopen):
    """Connect mg400-base to the MG400 if it is not linked yet (no Enable: the pump is only DO lines,
    so the arm motors stay unpowered and the arm cannot move during this check)."""
    def call(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(url.rstrip("/") + path, data=data, headers={"Content-Type": "application/json"})
        with transport(req, timeout=10) as r:
            return json.loads(r.read().decode())

    if call("/api/status").get("connected"):
        return "already connected"
    reply = call("/api/connect", {"ip": ip} if ip else {})
    if reply.get("ok") is not True:
        raise RuntimeError(f"mg400-base could not connect: {reply}")
    return f"connected to {reply.get('ip')}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--seconds", type=float, default=4.0)
    ap.add_argument("--mg400-url", help="switch the pump through a running mg400-base, e.g. http://127.0.0.1:8000")
    ap.add_argument("--operator-present", action="store_true",
                    help="required with --mg400-url: someone watches the bench and the e-stop")
    ap.add_argument("--mg400-ip", help="robot IP for the automatic Connect (default: mg400-base's own, 192.168.1.6)")
    args = ap.parse_args()
    if args.mg400_url and not args.operator_present:
        ap.error("--mg400-url needs --operator-present (automated pump only under supervision)")
    if not 1.0 <= args.seconds <= 6.0:
        ap.error("--seconds 1..6 (pump on time per phase is limited)")

    out = LAB3 / "data" / f"safe_state_{datetime.now():%Y-%m-%d_%H%M%S}"
    rows = []
    with serial.Serial(args.port, 115200, timeout=0.2, exclusive=True) as ser:
        if args.mg400_url:
            print("mg400-base:", ensure_connected(args.mg400_url, args.mg400_ip))
        pump = HttpPump(args.mg400_url, transport=urllib.request.urlopen) if args.mg400_url else None
        try:
            if pump:
                pump.pump("off")
            out.mkdir(parents=True)
            _run(args, ser, pump, out, rows)
        finally:
            if pump:
                pump.pump("off")
                print("pump off")
    with open(out / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["phase"])
        w.writeheader()
        w.writerows(rows)
    print(f"\nSalvestatud: {out}")


def _run(args, ser, pump, out, rows):
    with open(out / "raw.jsonl", "w", encoding="utf-8") as raw:
        time.sleep(2.0)  # Atom restarts when the port opens
        ser.reset_input_buffer()
        ser.write(b'{"cmd":"stream","on":true}\n')
        for name, setup, mode, dispense_ms in PHASES:
            if pump:
                setup = setup.replace("pump PUHUB", "pump puhub AUTOMAATSELT").replace("pump väljas", "pump väljas (skript)")
            elif mode == "blow":
                setup += " — lülita pump käsitsi sisse"
            input(f"\n[{name}] {setup}\n  Valmis? Enter ")
            if pump and mode == "blow":
                pump.pump("blow")
                raw.write(json.dumps({"host_t": time.time(), "phase": name, "pump": "blow"}) + "\n")
                time.sleep(PUMP_SETTLE_S)
            try:
                s = collect(ser, raw, args.seconds, name, dispense_ms)
            finally:
                if pump and mode == "blow":
                    pump.pump("off")
                    raw.write(json.dumps({"host_t": time.time(), "phase": name, "pump": "off"}) + "\n")
            adc = [a for a, _ in s]
            if not adc:
                print("  ANDMEID EI TULNUD — kontrolli porti/püsivara")
                continue
            on = [a for a, v in s if v]
            row = {
                "phase": name, "setup": setup, "n": len(adc),
                "adc_mean": round(statistics.mean(adc), 1),
                "adc_sd": round(statistics.pstdev(adc), 1),
                "adc_min": min(adc), "adc_max": max(adc),
                "adc_mean_valve_on": round(statistics.mean(on), 1) if on else "",
            }
            rows.append(row)
            print(f"  ADC mean {row['adc_mean']} sd {row['adc_sd']} min {row['adc_min']} max {row['adc_max']}"
                  + (f" | klapp lahti: {row['adc_mean_valve_on']}" if on else ""))
        ser.write(b'{"cmd":"stream","on":false}\n')


if __name__ == "__main__":
    main()
