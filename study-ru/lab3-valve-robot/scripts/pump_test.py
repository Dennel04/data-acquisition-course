import socket, time
s = socket.create_connection(("192.168.1.6", 29999), timeout=5)
def cmd(c):
    s.send(c.encode()); r = s.recv(1024).decode().strip(); print(time.strftime("%H:%M:%S"), c, "->", r); return r
try:
    cmd("RobotMode()")
    cmd("ToolDOExecute(1,0)")            # valve unpowered: pump A <-> R cup
    cmd("DOExecute(1,0)"); cmd("DOExecute(2,0)")
    cmd("DOExecute(2,1)"); time.sleep(3)  # suck
    cmd("DOExecute(2,0)"); time.sleep(1)
    cmd("DOExecute(1,1)"); time.sleep(3)  # blow
finally:
    cmd("DOExecute(1,0)"); cmd("DOExecute(2,0)")
    s.close()
