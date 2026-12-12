import time
from colorama import Fore, Style
from .output import Out, COL, Verb
from .dns import custom_dns_query, system_resolve
from .tcp import inspect as tcp_inspect
from .tls import inspect as tls_inspect
from .cert import inspect as cert_inspect, flatten_name

def ms(seconds):
    return f"{seconds * 1000:.3f} ms"

def run(host, port, out, outdir, dns_server, verbose, results):
    v = Verb(out, verbose)
    out.header(f"[{host}:{port}]", Fore.CYAN + Style.BRIGHT)

    dk = COL["dns"]
    if dns_server:
        answers, dns_elapsed, srv = custom_dns_query(host, dns_server, v)
        out.kv("  dns server", srv, dk["field"], dk["value"])
        for qtype, ip, ttl in answers:
            out.kv(f"    {qtype}", f"{ip}  ttl={ttl}", dk["field"], dk["value"])
        out.kv("  resolve time", ms(dns_elapsed), dk["field"], dk["value"])
    else:
        if not system_resolve(host, port, out, v):
            return

    tcp_elapsed, _ = tcp_inspect(host, port, out, v)
    if tcp_elapsed is None:
        return

    tcp2_start = time.perf_counter()
    ssock = tls_inspect(host, port, out, v)
    if ssock is None:
        return

    cert = cert_inspect(ssock, host, port, out, outdir)

    total_elapsed = time.perf_counter() - tcp2_start
    tc = COL["time"]
    out.kv("  total", ms(total_elapsed), tc["field"], tc["value"])
    ssock.close()

    results.append({
        "target": f"{host}:{port}",
        "tcp_connect_s": tcp_elapsed,
        "protocol": ssock.version(),
        "cipher": ssock.cipher(),
        "cert_subject": flatten_name(cert.get("subject")),
        "cert_issuer": flatten_name(cert.get("issuer")),
        "cert_notAfter": cert.get("notAfter"),
    })
