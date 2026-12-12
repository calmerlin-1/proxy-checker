import socket
import time
from colorama import Fore, Style
from .output import COL
from .errors import explain

def ms(seconds):
    return f"{seconds * 1000:.3f} ms"

def inspect(host, port, out, v):
    tk = COL["tcp"]
    v.log("tcp", f"create_connection {host}:{port}")
    tcp_start = time.perf_counter()
    try:
        s = socket.create_connection((host, port), timeout=10)
    except Exception as e:
        out.err("  tcp connect failed", explain(e))
        return None, None
    tcp_elapsed = time.perf_counter() - tcp_start
    local = s.getsockname()
    remote = s.getpeername()
    out.kv("  local", f"{local[0]}:{local[1]}", tk["field"], tk["value"])
    out.kv("  remote", f"{remote[0]}:{remote[1]}", tk["field"], tk["value"])
    out.kv("  connect time", ms(tcp_elapsed), tk["field"], tk["value"])
    def try_get(sock, level, opt, label):
        try:
            val = sock.getsockopt(level, opt)
            out.kv(f"  {label}", str(val), tk["field"], tk["value"])
        except Exception:
            pass
    try_get(s, socket.IPPROTO_TCP, socket.TCP_MAXSEG, "MSS")
    try_get(s, socket.SOL_SOCKET, socket.SO_RCVBUF, "SO_RCVBUF")
    try_get(s, socket.SOL_SOCKET, socket.SO_SNDBUF, "SO_SNDBUF")
    try_get(s, socket.IPPROTO_TCP, socket.TCP_NODELAY, "TCP_NODELAY")
    try:
        try_get(s, socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, "TCP_KEEPIDLE")
    except Exception:
        pass
    out.kv("  family", str(s.family), tk["field"], tk["value"])
    out.kv("  type", str(s.type), tk["field"], tk["value"])
    out.kv("  proto", str(s.proto), tk["field"], tk["value"])
    s.close()
    return tcp_elapsed, None
