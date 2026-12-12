import socket
import ssl
import time
from colorama import Fore
from .output import COL
from .errors import explain

def ms(seconds):
    return f"{seconds * 1000:.3f} ms"

def inspect(host, port, out, v):
    lk = COL["tls"]
    ctx = ssl.create_default_context()
    v.log("tls", f"create_connection (2nd) {host}:{port}")
    tcp2_start = time.perf_counter()
    try:
        sock = socket.create_connection((host, port), timeout=10)
    except Exception as e:
        out.err("  tls connect failed", explain(e))
        return None
    tcp2_elapsed = time.perf_counter() - tcp2_start
    v.log("tls", f"wrap_socket server_hostname={host}")
    tls_start = time.perf_counter()
    try:
        ssock = ctx.wrap_socket(sock, server_hostname=host)
    except Exception as e:
        out.err("  tls handshake failed", explain(e))
        sock.close()
        return None
    tls_elapsed = time.perf_counter() - tls_start
    out.kv("  tcp connect", ms(tcp2_elapsed), lk["field"], lk["value"])
    out.kv("  handshake", ms(tls_elapsed), lk["field"], lk["value"])
    out.kv("  protocol", ssock.version(), lk["field"], lk["value"])
    cipher = ssock.cipher()
    if cipher:
        out.kv("  cipher", cipher[0], lk["field"], lk["value"])
        out.kv("  cipher proto", cipher[1], lk["field"], lk["value"])
        out.kv("  cipher bits", str(cipher[2]), lk["field"], lk["value"])
    try:
        shared = ssock.shared_ciphers()
        if shared:
            out.line("  shared ciphers:", lk["field"])
            for entry in shared:
                name = entry[0] if isinstance(entry, tuple) else entry
                out.line(f"    {name}", lk["value"])
    except Exception:
        pass
    try:
        out.kv("  compression", str(ssock.compression()), lk["field"], lk["value"])
    except Exception:
        pass
    try:
        out.kv("  session reused", str(ssock.session_reused), lk["field"], lk["value"])
    except Exception:
        pass
    try:
        sess = ssock.session
        if sess:
            out.kv("  session id", sess.id.hex() if sess.id else "None", lk["field"], lk["value"])
            out.kv("  ticket life", str(sess.ticket_lifetime_hint), lk["field"], lk["value"])
    except Exception:
        pass
    return ssock
