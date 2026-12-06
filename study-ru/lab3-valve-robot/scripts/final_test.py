import json, socket, statistics, threading, time
import serial, serial.tools.list_ports as L
port = next((p.device for p in L.comports() if (p.serial_number or "").endswith("B1:34")), None)
samples, phase, stop = [], ["rest"], False
ser = None
if port:
    ser = serial.Serial(); ser.port = port; ser.baudrate = 115200; ser.timeout = 0.2; ser.dtr = False; ser.rts = False; ser.open()
    ser.write(b'{"cmd":"stream","on":true}\n')
    def rd():
        while not stop:
            b = ser.readline()
            try: m = json.loads(b) if b else {}
            except Exception: m = {}
            if "adc" in m: samples.append((phase[0], m["adc"]))
    th = threading.Thread(target=rd); th.start()
print("Atom:", port)
rob = socket.create_connection(("192.168.1.6", 29999), timeout=5)
def cmd(c):
    rob.send(c.encode()); r = rob.recv(1024).decode().strip(); print(time.strftime("%H:%M:%S"), c, "->", r); assert r.startswith("0,")
def ph(name, cmds, secs):
    for c in cmds: cmd(c)
    phase[0] = name; time.sleep(secs)
try:
    ph("rest", ["ToolDOExecute(1,0)", "DOExecute(1,0)", "DOExecute(2,0)"], 2)
    ph("glass_suck_valve_off", ["DOExecute(2,1)"], 5)
    ph("glass_release", ["DOExecute(2,0)", "DOExecute(1,1)"], 0.5)
    ph("pause", ["DOExecute(1,0)"], 2)
    ph("syringe_blow_valve_on", ["ToolDOExecute(1,1)", "DOExecute(1,1)"], 1.5)
    ph("vent_valve_off", ["DOExecute(1,0)", "ToolDOExecute(1,0)"], 3)
finally:
    for c in ["DOExecute(1,0)", "DOExecute(2,0)", "ToolDOExecute(1,0)"]: cmd(c)
    rob.close(); stop = True
    if ser: th.join(); ser.write(b'{"cmd":"stream","on":false}\n'); ser.close()
if samples:
    json.dump(samples, open(f"final_test_{time.strftime('%H%M%S')}.json", "w"))
    base = statistics.mean(a for p, a in samples if p == "rest")
    print(f"rest adc {base:.0f}")
    for n in ["glass_suck_valve_off", "glass_release", "pause", "syringe_blow_valve_on", "vent_valve_off"]:
        v = [a for p, a in samples if p == n]
        if v: print(f"  {n:22s} mean {statistics.mean(v):6.0f} min {min(v):5d} max {max(v):5d} d {statistics.mean(v)-base:+6.0f}")
