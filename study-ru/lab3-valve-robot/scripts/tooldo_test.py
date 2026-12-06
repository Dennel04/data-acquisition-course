import socket, sys, time
out, secs = int(sys.argv[1]), float(sys.argv[2])
s = socket.create_connection(("192.168.1.6", 29999), timeout=5)
def cmd(c):
    s.send(c.encode()); r = s.recv(1024).decode().strip(); print(c, "->", r); return r
try:
    cmd("RobotMode()")
    cmd(f"ToolDOExecute({out},1)")
    time.sleep(secs)
finally:
    cmd(f"ToolDOExecute({out},0)")
    s.close()
