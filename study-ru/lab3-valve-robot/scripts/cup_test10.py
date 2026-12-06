import socket, time
s = socket.create_connection(("192.168.1.6", 29999), timeout=5)
def cmd(c):
    s.send(c.encode()); r = s.recv(1024).decode().strip(); print(time.strftime("%H:%M:%S"), c, "->", r); return r
try:
    cmd("ToolDOExecute(1,0)")                    # valve off: pump A <-> R cup
    cmd("DOExecute(1,0)"); cmd("DOExecute(2,0)")
    cmd("DOExecute(2,1)"); time.sleep(10)        # suck: hold glass
    cmd("DOExecute(2,0)"); time.sleep(0.2)
    cmd("DOExecute(1,1)"); time.sleep(0.5)       # short blow: release
finally:
    cmd("DOExecute(1,0)"); cmd("DOExecute(2,0)")
    s.close()
