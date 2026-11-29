"""PC-side script for Data Acquisition Lab 1, part 2 and part 4.

Graded coursework (SVNC.00.325) -- know this well enough to walk through
it at the oral defense. See ../BUILD_NOTES.md for what's still a
placeholder pending real hardware measurements.

Responsibilities, per README:
  - part 2: read the Atom's JSON telemetry line-by-line, write a CSV with
    columns t_ms, adc, p_kpa, pump (100 Hz target, checked as 1000+-5 rows
    per 10s).
  - part 4: send {"cmd":"mode",...} / {"cmd":"band",...} / {"cmd":"stop"}
    to the Atom, and drive the MG400's pump box over mg400-base's HTTP
    API (POST /api/pump {"mode":"suck"|"blow"|"off"}) based on the Atom's
    own "pump" decision field -- with a 500ms watchdog: if no line has
    arrived in the last 500ms, force the pump off regardless of the last
    known state (README: "Kui 500 ms jooksul rida ei tule, DO maha").

mg400-base API confirmed from https://github.com/KKallas/mg400-base:
  - `mg400 serve` starts an HTTP server on localhost:8000 by default.
  - POST /api/pump  {"mode": "suck" | "blow" | "off"}
  Verify this still matches the version your team actually installed --
  package APIs drift; don't take this comment as a substitute for reading
  its current README.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import requests
import serial

WATCHDOG_TIMEOUT_S = 0.5  # README part 4: 500ms


@dataclass
class Args:
    port: str | None
    baud: int
    csv_out: Path
    mg400_url: str
    mode: str  # "suction" | "blow" | "off"
    on_kpa: float | None
    off_kpa: float | None
    min_off_ms: int | None
    max_cycles_per_min: int
    dry_run: bool
    duration: float
    zero: bool
    station: str | None = None
    capture_only: bool = False
    replay: Path | None = None


def parse_args() -> Args:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", help="local USB port for capture, e.g. COM5")
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--csv-out", type=Path, default=Path("data/lab1_log.csv"))
    p.add_argument("--mg400-url", default="http://127.0.0.1:8000")  # not localhost: Windows tries IPv6 first, +200 ms per call
    p.add_argument("--mode", choices=["suction", "blow", "off"], default="off")
    # These four numbers are the lab's own measured/tuned values (README
    # part 4's "five numbers", minus atmospheric which sensor.h handles on
    # the firmware side) -- pass in what YOUR team measured, don't reuse
    # placeholders across teams/sensors.
    p.add_argument("--on-kpa", type=float)
    p.add_argument("--off-kpa", type=float)
    p.add_argument("--min-off-ms", type=int)
    p.add_argument("--max-cycles-per-min", type=int, default=0)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true", help="validate arguments or replay a local file offline")
    modes.add_argument("--capture-only", action="store_true", help="receive USB telemetry without commands")
    p.add_argument("--replay", type=Path, help="local JSONL input for --dry-run; report the number of valid rows")
    p.add_argument("--duration", type=float, default=0,
                   help="stop cleanly (Atom stop + pump off) after this many seconds; 0 = until Ctrl+C")
    p.add_argument("--zero", action="store_true",
                   help="re-take the Atom's atmospheric zero first (pump off, tube OPEN to air)")
    p.add_argument("--station", default=None,
                   help="Smart Solutions station URL, e.g. http://127.0.0.1:5000: forward the "
                        "Atom's letter lines there (merged Atom firmware, USB letter channel)")
    a = p.parse_args()
    if a.replay is not None and not a.dry_run:
        p.error("--replay requires --dry-run")
    if not math.isfinite(a.duration) or a.duration < 0:
        p.error("--duration must be finite and non-negative")
    if a.capture_only:
        if not a.port or "://" in a.port:
            p.error("--capture-only requires a local serial port")
        if a.zero or a.station is not None or a.mode != "off":
            p.error("--capture-only accepts no Atom commands or Station forwarding")
    elif not a.dry_run and (not a.port or None in (a.on_kpa, a.off_kpa, a.min_off_ms)):
        p.error("live options require --port, --on-kpa, --off-kpa and --min-off-ms")
    return Args(
        port=a.port,
        baud=a.baud,
        csv_out=a.csv_out,
        mg400_url=a.mg400_url,
        mode=a.mode,
        on_kpa=a.on_kpa,
        off_kpa=a.off_kpa,
        min_off_ms=a.min_off_ms,
        max_cycles_per_min=a.max_cycles_per_min,
        dry_run=a.dry_run,
        duration=a.duration,
        zero=a.zero,
        station=a.station,
        capture_only=a.capture_only,
        replay=a.replay,
    )


class StationLetters:
    """Forward {"letter":...} lines to the station's POST /api/letter.

    03.10.26, merged Atom firmware: the same USB line carries the 10 ms
    telemetry and, on a long button press, one letter line. The lab PC has
    no WiFi, so this port is the letter channel too. POSTs run on their own
    thread: a slow station must never delay the reader, or the 500 ms
    watchdog would switch the pump off."""

    def __init__(self, station_url: str) -> None:
        self.url = station_url.rstrip("/") + "/api/letter"
        self._session = requests.Session()
        self._queue: queue.Queue[dict | None] = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def submit(self, msg: dict) -> None:
        letter = msg.get("letter")
        if isinstance(letter, str) and len(letter) == 1 and "A" <= letter <= "Z":
            self._queue.put(msg)

    def close(self) -> None:
        self._queue.put(None)
        self._thread.join(3.0)

    def _run(self) -> None:
        while (msg := self._queue.get()) is not None:
            for attempt in range(3):
                try:
                    r = self._session.post(self.url, json=msg, timeout=2.0)
                    print(f"[{stamp()}] [letter] {msg['letter']} seq={msg.get('seq')} -> HTTP {r.status_code}")
                    break
                except requests.RequestException as exc:
                    print(f"[{stamp()}] [letter] {msg['letter']} attempt {attempt + 1}: {exc}")
                    time.sleep(0.25)


class Mg400Pump:
    """mg400-base's HTTP pump API, driven from its own sender thread.

    set_mode() only records the wanted state and returns at once; a sender
    thread posts the newest wanted state. 02.10.26: the read loop used to
    make the HTTP call itself and wait 0.2-1 s for the reply -- meanwhile
    nobody read the Atom, the watchdog saw silence and forced the pump off,
    over and over. Reading the Atom must never wait on the network."""

    def __init__(self, base_url: str, dry_run: bool, *, transport=None):
        if not dry_run and transport is None:
            raise ValueError("pump requires an authorised gateway transport")
        self.base_url = base_url.rstrip("/")
        self.dry_run = dry_run
        self._want: str | None = None
        self._request = 0
        self._settled = 0
        self._acknowledged = False
        self._faulted = False
        self._cond = threading.Condition()
        self._session = transport
        threading.Thread(target=self._sender, daemon=True, name="pump-sender").start()

    def set_mode(self, mode: str, force: bool = False) -> None:
        """mode: 'suck' | 'blow' | 'off' (mg400-base's own vocabulary --
        note this differs from the Atom's 'suction'/'blow'/'off', translate
        at the call site, don't blur the two). Non-blocking."""
        if mode not in {"suck", "blow", "off"}:
            raise ValueError("invalid pump mode")
        with self._cond:
            if self._faulted and mode != "off":
                return
            if mode != self._want or force:
                self._queue(mode)

    def _queue(self, mode: str) -> None:
        self._want = mode
        self._request += 1
        self._cond.notify_all()

    def trip(self) -> None:
        """Latch OFF for this session. Fresh telemetry cannot reauthorise it."""
        with self._cond:
            if not self._faulted:
                self._faulted = True
                self._queue("off")

    def flush(self, timeout: float = 3.0, *, expected_mode: str | None = None) -> bool:
        """Wait for an acknowledgement of this command generation."""
        with self._cond:
            if expected_mode is not None and self._want != expected_mode:
                return False
            request = self._request
            self._cond.wait_for(
                lambda: self._settled == request or self._request != request,
                timeout=timeout,
            )
            return self._request == self._settled == request and self._acknowledged

    def _sender(self) -> None:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._settled != self._request)
                request, mode = self._request, self._want
            acknowledged = self._post(mode)
            with self._cond:
                self._settled = request
                self._acknowledged = acknowledged
                if not acknowledged:
                    self._faulted = True
                    if self._want != "off":
                        self._queue("off")
                self._cond.notify_all()

    def _post(self, mode: str) -> bool:
        if self.dry_run:
            print(f"[dry-run] would request pump mode={mode}")
            return True
        try:
            reply = self._session.post(
                f"{self.base_url}/api/pump", json={"mode": mode},
                timeout=1.0, allow_redirects=False,
            )
            reply.raise_for_status()
            body = reply.json()
            return reply.status_code == 200 and isinstance(body, dict) and body.get("ok") is True
        except (requests.RequestException, ValueError):
            return False


def open_atom(port: str, baud: int) -> serial.Serial:
    """Open the Atom's USB serial WITHOUT resetting it.

    02.10.26: pyserial's default open/close toggles DTR/RTS, and on the
    ESP32-S3's native USB that is the reset line -- every open rebooted the
    Atom, and the firmware takes its atmospheric zero at boot from whatever
    is in the tube. With the glass held at -62 kPa a reconnect made the
    display read 0. Setting DTR/RTS low before open() leaves it running."""
    ser = serial.serial_for_url(port, baud, timeout=0.2, do_not_open=True)
    ser.dtr = False
    ser.rts = False
    ser.open()
    return ser


def check_zero(ser: serial.Serial, seconds: float = 1.0) -> None:
    """Warn if the Atom just booted (zero taken now) or reads far from 0 kPa
    at rest -- either means the relative pressure may be offset."""
    end = time.monotonic() + seconds
    ps, uptime = [], None
    while time.monotonic() < end:
        try:
            m = json.loads(ser.readline().decode("ascii", errors="replace"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if "p" in m:
            ps.append(float(m["p"]))
            uptime = m.get("t")
    if not ps:
        print("[zero] no telemetry from the Atom yet")
        return
    avg = sum(ps) / len(ps)
    print(f"[zero] Atom up {uptime / 1000:.0f} s, reads {avg:+.1f} kPa now")
    if uptime is not None and uptime < 5000:
        print("[zero] Atom just booted: its zero is whatever was in the tube at boot")
    if abs(avg) > 3:  # the pump is off before the first mode command
        print("[zero] WARNING: not ~0 kPa with the pump off -- open the tube to air "
              "and press the Atom reset button to re-zero, or the band is shifted")


def stamp() -> str:
    return time.strftime("%H:%M:%S") + f".{int(time.time() * 1000) % 1000:03d}"


TELEMETRY_HEADER = ("t_ms", "adc", "p_kpa", "pump")


def decode_line(raw):
    try:
        msg = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    return msg if isinstance(msg, dict) else None


def telemetry_row(msg):
    if not isinstance(msg, dict):
        return None
    elapsed, adc, pressure, pump = (msg.get(key) for key in ("t", "adc", "p", "pump"))
    if type(elapsed) is not int or type(adc) is not int:
        return None
    if type(pressure) not in (float, int) or (type(pressure) is float and not math.isfinite(pressure)):
        return None
    if type(pump) not in (int, bool) or pump not in (0, 1):
        return None
    return elapsed, adc, pressure, pump


def telemetry_pump_mode(msg):
    row = telemetry_row(msg)
    if row is None:
        return None
    if not row[3]:
        return "off"
    mode = msg.get("mode")
    if not isinstance(mode, str):
        return None
    return {"suction": "suck", "blow": "blow"}.get(mode)


class Watchdog(threading.Thread):
    """README part 4: "Kui 500 ms jooksul rida ei tule, DO maha".

    Runs in its own thread so it fires on time even when the read loop is
    stuck: 02.10.26 an unplugged USB left readline() hanging inside Windows
    for ~1.5 s before it raised, and the in-loop check waited with it
    (pump went off 1.6 s after the last line). Call feed() on every line."""

    def __init__(self, pump: "Mg400Pump", timeout_s: float = WATCHDOG_TIMEOUT_S):
        super().__init__(daemon=True)
        self.pump = pump
        self.timeout_s = timeout_s
        self._last = time.monotonic()
        self._tripped = False
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def feed(self) -> None:
        with self._lock:
            self._last = time.monotonic()

    def stop(self) -> None:
        self._stop.set()

    @property
    def tripped(self) -> bool:
        with self._lock:
            return self._tripped

    def run(self) -> None:
        while not self._stop.wait(0.05):
            with self._lock:
                silent = time.monotonic() - self._last
                if silent > self.timeout_s and not self._tripped:
                    self._tripped = True
                    self.pump.trip()
                    print(f"[{stamp()}] [watchdog] telemetry lost; OFF requested and latched")


def request_zero(ser: serial.Serial, timeout_s: float = 2.0) -> None:
    """Ask the firmware to re-take its atmospheric zero ({"cmd":"zero"}).
    It refuses while the pump runs or the reading is not near atmosphere."""
    send_command(ser, {"cmd": "zero"})
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        try:
            m = json.loads(ser.readline().decode("ascii", errors="replace"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if "zero" in m:
            state = "set" if m.get("ok") else f"refused ({m.get('why')})"
            print(f"[zero] {state}: atmosphere = {m['zero']:.2f} kPa absolute")
            return
    print("[zero] no reply -- old firmware without the zero command?")


def send_command(ser: serial.Serial, obj: dict) -> None:
    ser.write((json.dumps(obj) + "\n").encode("ascii"))


def capture_only(args: Args) -> None:
    """Record the existing telemetry format without sending any commands."""
    if args.csv_out.exists():
        raise FileExistsError(f"output already exists: {args.csv_out}")
    args.csv_out.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + args.duration if args.duration else None
    with open_atom(args.port, args.baud) as source, args.csv_out.open("x", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(TELEMETRY_HEADER)
        try:
            while deadline is None or time.monotonic() < deadline:
                raw = source.readline()
                if raw and (row := telemetry_row(decode_line(raw))) is not None:
                    writer.writerow(row)
                    output.flush()
        except KeyboardInterrupt:
            pass


def main() -> None:
    args = parse_args()
    if args.dry_run:
        if args.replay is not None:
            with args.replay.open("rb") as recording:
                rows = sum(telemetry_row(decode_line(line)) is not None for line in recording)
            print(f"Dry-run: {rows} valid telemetry rows; no output file created.")
        else:
            print("Dry-run: arguments accepted; no USB, network or output files.")
        return
    if args.capture_only:
        try:
            capture_only(args)
        except (OSError, serial.SerialException) as exc:
            raise SystemExit(f"Capture stopped: {exc}") from exc
        return
    raise SystemExit("Legacy pump route disabled pending the shared MG400 gateway.")


def acquire(args: Args, pump: Mg400Pump) -> None:
    """Acquisition loop for a future locally authorised gateway session."""
    pump.set_mode("off", force=True)
    if not pump.flush(expected_mode="off"):
        pump.trip()
        raise RuntimeError("Pump OFF was not confirmed; acquisition refused.")
    args.csv_out.parent.mkdir(parents=True, exist_ok=True)

    letters = StationLetters(args.station) if args.station else None

    with open_atom(args.port, args.baud) as ser, open(
        args.csv_out, "w", newline=""
    ) as f:
        writer = csv.writer(f)
        writer.writerow(TELEMETRY_HEADER)
        if args.zero:
            request_zero(ser)
        check_zero(ser)

        # Configure the Atom once at startup. Re-send if you change these
        # live during a session -- this script doesn't watch for that.
        send_command(ser, {"cmd": "band", "on": args.on_kpa, "off": args.off_kpa})
        send_command(
            ser,
            {
                "cmd": "limits",
                "minOffMs": args.min_off_ms,
                "maxCyclesPerMin": args.max_cycles_per_min,
            },
        )
        send_command(ser, {"cmd": "mode", "mode": args.mode})

        watchdog = Watchdog(pump)
        watchdog.start()
        deadline = time.monotonic() + args.duration if args.duration > 0 else None

        try:
            while True:
                try:
                    raw = ser.readline()  # empty bytes on the 0.2s timeout
                except serial.SerialException as exc:
                    # 02.10.26: on Windows an unplugged USB cable raises here
                    # instead of returning empty bytes, so the watchdog below
                    # never got its chance and the script died with the pump
                    # still on. USB out = pump out, then stop.
                    print(f"[{stamp()}] [usb] serial port lost ({exc}), forcing pump off")
                    return
                now = time.monotonic()
                if deadline is not None and now >= deadline:
                    raise KeyboardInterrupt  # same clean stop as Ctrl+C

                if raw:
                    msg = decode_line(raw)
                    if msg is None:
                        continue
                    if "p" not in msg:
                        # e.g. {"letter":"A"} -- not telemetry, must not switch the pump
                        if letters is not None and "letter" in msg:
                            letters.submit(msg)
                        continue
                    mg400_mode = telemetry_pump_mode(msg)
                    if mg400_mode is None:
                        continue
                    watchdog.feed()

                    writer.writerow(telemetry_row(msg))
                    f.flush()

                    if not watchdog.tripped:
                        pump.set_mode(mg400_mode)

        except KeyboardInterrupt:
            pass
        finally:
            pump.trip()
            watchdog.stop()
            try:
                send_command(ser, {"cmd": "stop"})
            except (serial.SerialException, OSError):
                print("Atom stop was not acknowledged.")
            if not pump.flush(expected_mode="off"):
                print("Pump OFF was not confirmed; use the independent physical stop.")


if __name__ == "__main__":
    main()
