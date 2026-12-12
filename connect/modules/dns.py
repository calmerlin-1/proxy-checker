import socket
import struct
import random
import time
from colorama import Fore, Style
from .output import COL
from .errors import explain

def ms(seconds):
    return f"{seconds * 1000:.3f} ms"

def custom_dns_query(hostname, dns_server, v):
    results = []
    dns_start = time.perf_counter()
    s = None
    try:
        qid = random.randint(0, 65535)
        qname = b"".join(bytes([len(x)]) + x.encode() for x in hostname.split(".")) + b"\x00"
        header = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)
        query_a = header + qname + struct.pack(">HH", 1, 1)
        query_aaaa = header + qname + struct.pack(">HH", 28, 1)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(3)
        v.log("dns", f"query A {hostname} via {dns_server}")
        s.sendto(query_a, (dns_server, 53))
        data, _ = s.recvfrom(4096)
        results.extend(_parse_dns(data, "A", v))
        v.log("dns", f"query AAAA {hostname} via {dns_server}")
        s.sendto(query_aaaa, (dns_server, 53))
        try:
            data, _ = s.recvfrom(4096)
            results.extend(_parse_dns(data, "AAAA", v))
        except socket.timeout:
            v.log("dns", "AAAA timeout")
    except Exception as e:
        v.log("dns", f"error {explain(e)}")
    finally:
        if s:
            s.close()
    dns_elapsed = time.perf_counter() - dns_start
    return results, dns_elapsed, dns_server

def _parse_dns(data, qtype, v):
    out = []
    try:
        qd, an = struct.unpack(">HH", data[4:8])
        idx = 12
        for _ in range(qd):
            while data[idx] != 0:
                idx += data[idx] + 1
            idx += 5
        for _ in range(an):
            if data[idx] & 0xC0 == 0xC0:
                idx += 2
            else:
                while data[idx] != 0:
                    idx += data[idx] + 1
                idx += 1
            rtype, rclass, ttl, rdlen = struct.unpack(">HHIH", data[idx:idx+10])
            idx += 10
            rdata = data[idx:idx+rdlen]
            idx += rdlen
            if rtype == 1 and rdlen == 4:
                out.append(("A", socket.inet_ntoa(rdata), ttl))
            elif rtype == 28 and rdlen == 16:
                out.append(("AAAA", socket.inet_ntop(socket.AF_INET6, rdata), ttl))
    except Exception as e:
        v.log("dns", f"parse error {explain(e)}")
    return out

def system_resolve(host, port, out, v):
    dk = COL["dns"]
    dns_start = time.perf_counter()
    v.log("dns", f"getaddrinfo {host}:{port}")
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        dns_elapsed = time.perf_counter() - dns_start
        seen = set()
        for fam, typ, proto, canon, sockaddr in infos:
            ip, prt = sockaddr[0], sockaddr[1]
            if ip in seen:
                continue
            seen.add(ip)
            famname = {socket.AF_INET: "IPv4", socket.AF_INET6: "IPv6"}.get(fam, str(fam))
            out.kv(f"  {famname}", ip, dk["field"], dk["value"])
        out.kv("  resolve time", ms(dns_elapsed), dk["field"], dk["value"])
        return True
    except Exception as e:
        out.err("  resolve failed", explain(e))
        return False
