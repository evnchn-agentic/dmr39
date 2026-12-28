"""Run: python3 server/test_on_demand.py  (about 15 s, stdlib only: a stand-in ffmpeg writes the files)"""
import http.client
import os
import sys
import tempfile
import threading
import time

import mjpeg_stream as m

tmp = tempfile.mkdtemp()
m.HLS_DIR, m.FRAME_PATH, m.IDLE_STOP = f"{tmp}/hls", f"{tmp}/frame.jpg", 3
runs = f"{tmp}/runs"  # one line per start, one per stop
with open(f"{tmp}/ffmpeg", "w") as f:
    f.write(f"""#!{sys.executable}
import os, signal, sys, time
def log(s): open({runs!r}, "a").write(s + "\\n")
signal.signal(signal.SIGTERM, lambda *a: (log("stop"), sys.exit(0)))
log("start"); time.sleep(1)
open(sys.argv[sys.argv.index("-hls_segment_filename") + 2], "w").write("#EXTM3U")
while os.getppid() != 1:  # do not outlive the test
    open(sys.argv[-1] + "~", "w").write("jpeg"); os.replace(sys.argv[-1] + "~", sys.argv[-1]); time.sleep(0.1)
""")
os.chmod(f"{tmp}/ffmpeg", 0o755)
os.environ["PATH"] = tmp + os.pathsep + os.environ["PATH"]

srv = m.ThreadedHTTPServer(("127.0.0.1", 0), m.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
threading.Thread(target=m.hls_loop, daemon=True).start()


def get(path):
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
    conn.request("GET", path)
    return conn.getresponse()


def log():
    return open(runs).read().split() if os.path.exists(runs) else []


time.sleep(1)
assert get("/").status == 200  # what an uptime check does
time.sleep(1)
assert log() == [], "encoding with nobody watching"

assert get("/hls/stream.m3u8").status == 200, "the first viewer must wait for the playlist, not get a 404"
for _ in range(5):  # a player polls about once a second, past IDLE_STOP
    time.sleep(1)
    assert get("/hls/stream.m3u8").status == 200
assert log() == ["start"], log()

time.sleep(m.IDLE_STOP + 2)
assert log() == ["start", "stop"], log()
assert not os.path.exists(m.FRAME_PATH) and not os.listdir(m.HLS_DIR), "old picture left behind"

stream = get("/mjpeg")  # the remote's fast view alone also starts it and keeps it going
end = time.time() + m.IDLE_STOP + 2
while time.time() < end:
    assert stream.read(64)
assert log() == ["start", "stop", "start"], log()
print("ok")
