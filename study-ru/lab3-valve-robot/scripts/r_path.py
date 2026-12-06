"""Pressure on a tee (sensor on the Atom, COM port arg) while the robot runs pump/valve phases."""
import json, socket, statistics, sys, threading, time
import serial
port, label = sys.argv[1], sys.argv[2]
samples = []; phase = ["idle"]; stop = False
def reader(ser):
    while not stop:
        b = ser.readline()
        if not b: continue
        try: m = json.loads(b)
        except Exception: continue
        if "adc" in m: samples.append((phase[0], m["adc"]))
ser = serial.Serial(); ser.port = port; ser.baudrate = 115200; ser.timeout = 0.2; ser.dtr = False; ser.rts = False; ser.open()
ser.write(b'{"cmd":"stream","on":true}\n')
th = threading.Thread(target=reader, args=(ser,)); th.start()
rob = socket.create_connection(("192.168.1.6", 29999), timeout=5)
def cmd(c): rob.send(c.encode()); return rob.recv(1024).decode().strip()
def run(name, cmds, secs):
    for c in cmds: r = cmd(c); assert r.startswith("0,"), (c, r)
    phase[0] = name; time.sleep(secs)
PH = [("rest", [], 2),
      ("off_suck", ["ToolDOExecute(1,0)", "DOExecute(1,0)", "DOExecute(2,1)"], 3),
      ("off_pause1", ["DOExecute(2,0)"], 2),
      ("off_blow", ["DOExecute(1,1)"], 3),
      ("off_pause2", ["DOExecute(1,0)"], 2),
      ("on_suck", ["ToolDOExecute(1,1)", "DOExecute(2,1)"], 3),
      ("on_pause1", ["DOExecute(2,0)"], 2),
      ("on_blow", ["DOExecute(1,1)"], 3),
      ("on_pause2", ["DOExecute(1,0)", "DOExecute(2,1)"], 0.3),
      ("end", ["DOExecute(2,0)", "ToolDOExecute(1,0)"], 1.5)]
try:
    for n, c, s in PH: run(n, c, s)
finally:
    for c in ["DOExecute(1,0)", "DOExecute(2,0)", "ToolDOExecute(1,0)"]: cmd(c)
    rob.close(); stop = True; th.join(); ser.write(b'{"cmd":"stream","on":false}\n'); ser.close()
json.dump(samples, open(f"r_path_{label}_{time.strftime('%H%M%S')}.json", "w"))
base = statistics.mean(a for p, a in samples if p == "rest")
print(f"[{label}] rest adc {base:.0f}  (n={len(samples)})")
for n, _, _ in PH[1:]:
    v = [a for p, a in samples if p == n]
    if v: print(f"  {n:11s} mean {statistics.mean(v):7.0f}  min {min(v):5d}  max {max(v):5d}  dmean {statistics.mean(v)-base:+7.0f}")
