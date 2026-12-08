#!/usr/bin/env python3
"""Board echo test, stream-compared: python3 uart_test2.py [dev] [nbytes].
Sends bytes at 4 ms spacing (9600 8N1), collects every echoed byte, then compares the whole received
stream with the sent one, so a late USB delivery is not counted as a lost byte plus a shifted tail.
Exit code 0 = PASS, 1 = FAIL."""
import serial, sys, random, time, difflib
dev = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB0"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 256
s = serial.Serial(dev, 9600, timeout=0, write_timeout=1)
time.sleep(0.05); s.reset_input_buffer()
random.seed(7)
data = bytes([0x55, 0xA3, 0x00, 0xFF, 0x31, 0x0D] + [random.randrange(256) for _ in range(n)])
rx = bytearray(); late = 0
for i, b in enumerate(data):
    s.write(bytes([b])); s.flush()
    time.sleep(0.006)
    got = s.read(64); rx += got
    if len(rx) < i + 1: late += 1
t = time.time()
while len(rx) < len(data) and time.time() - t < 2.0:
    rx += s.read(64); time.sleep(0.01)
rx = bytes(rx)
ok = rx == data
sm = difflib.SequenceMatcher(None, data, rx, autojunk=False)
bad = [op for op in sm.get_opcodes() if op[0] != "equal"]
print(f"sent {len(data)} received {len(rx)} late {late} mismatched-blocks {len(bad)}", "PASS" if ok else "FAIL")
for op in bad[:5]: print("  ", op)
sys.exit(0 if ok else 1)
