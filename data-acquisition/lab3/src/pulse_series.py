"""DA3 bench: pulse series for checklist item 2 (command vs. measured pulse length).

Sends {"cmd":"dispense","ms":N} to the DA3_VALVE_V1 firmware, N times for each length,
waits for dispense_end, then (interactive mode) asks for the two oscilloscope readings:
pulse on the Atom pin and pulse on the valve coil. Empty answer = not measured.

    python pulse_series.py --port COM4 --ms 100 200 300 500 1000 --repeats 10

Writes data/pulse_series_<timestamp>/raw.jsonl (every line from the Atom, unchanged)
and pulses.csv (one row per pulse). Nothing is invented: scope columns stay empty
unless typed in.
"""
import argparse
import csv
import json
import time
from datetime import datetime
from pathlib import Path

import serial  # pyserial

LAB3 = Path(__file__).resolve().parents[1]


def read_until(ser, raw, want_ev, timeout_s):
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        b = ser.readline()
        if not b:
            continue
        text = b.decode("ascii", "replace").strip()
        raw.write(json.dumps({"host_t": time.time(), "line": text}) + "\n")
        try:
            msg = json.loads(text)
        except json.JSONDecodeError:
            continue
        if msg.get("ev") == "rejected":
            raise RuntimeError(f"Atom rejected: {msg}")
        if msg.get("ev") == want_ev:
            return msg
    raise TimeoutError(f"no '{want_ev}' within {timeout_s} s")


def ask_ms(prompt):
    while True:
        s = input(prompt).strip().replace(",", ".")
        if not s:
            return ""
        try:
            return f"{float(s):g}"
        except ValueError:
            print("  number in ms, or Enter to skip")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--ms", type=int, nargs="+", required=True, help="pulse lengths, e.g. 100 200 300 500 1000")
    ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between pulses (auto mode)")
    ap.add_argument("--auto", action="store_true", help="no scope questions, just fire with pauses")
    args = ap.parse_args()

    out = LAB3 / "data" / f"pulse_series_{datetime.now():%Y-%m-%d_%H%M}"
    out.mkdir(parents=True, exist_ok=False)
    with serial.Serial(args.port, 115200, timeout=0.2, exclusive=True) as ser, \
            open(out / "raw.jsonl", "w", encoding="utf-8") as raw, \
            open(out / "pulses.csv", "w", newline="", encoding="utf-8") as f:
        ser.reset_input_buffer()
        ser.write(b'{"cmd":"stop"}\n')
        read_until(ser, raw, "stopped", 3)
        w = csv.writer(f)
        w.writerow(["trial", "cmd_ms", "atom_n", "fw_us", "scope_pin_ms", "scope_coil_ms", "host_time"])
        trial = 0
        for ms in args.ms:
            print(f"\n=== {ms} ms x {args.repeats} ===")
            for k in range(args.repeats):
                trial += 1
                if not args.auto:
                    input(f"[{trial}] {ms} ms, pulse {k + 1}/{args.repeats}: Enter = fire ")
                ser.write(json.dumps({"cmd": "dispense", "ms": ms}).encode() + b"\n")
                start = read_until(ser, raw, "dispense_start", 2)
                end = read_until(ser, raw, "dispense_end", ms / 1000 + 2)
                print(f"  Atom counted {end['fw_us'] / 1000:.3f} ms")
                pin = coil = ""
                if not args.auto:
                    pin = ask_ms("  scope, Atom pin (ms, Enter = skip): ")
                    coil = ask_ms("  scope, valve coil (ms, Enter = skip): ")
                w.writerow([trial, ms, start["n"], end["fw_us"], pin, coil, datetime.now().isoformat(timespec="seconds")])
                f.flush()
                if args.auto:
                    time.sleep(args.pause)
    print(f"\nSaved: {out}")


if __name__ == "__main__":
    main()
