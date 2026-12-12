import base64
import os
import ssl
import time
from colorama import Fore
from .output import COL
from .errors import explain

def flatten_name(name):
    out = []
    if not name:
        return out
    for rdn in name:
        for pair in rdn:
            if len(pair) == 2:
                out.append((pair[0], pair[1]))
    return out

def flatten_san(san):
    out = []
    if not san:
        return out
    for entry in san:
        if len(entry) == 2:
            out.append((entry[0], entry[1]))
    return out

def inspect(ssock, host, port, out, outdir):
    ck = COL["cert"]
    out.line("certificate:", ck["field"])
    try:
        cert = ssock.getpeercert()
    except Exception as e:
        out.err("  cert parse failed", explain(e))
        return {}
    out.line("  subject:", ck["field"])
    for k, val in flatten_name(cert.get("subject")):
        out.kv(f"    {k}", val, ck["field"], ck["value"])
    out.line("  issuer:", ck["field"])
    for k, val in flatten_name(cert.get("issuer")):
        out.kv(f"    {k}", val, ck["field"], ck["value"])
    out.kv("  notBefore", cert.get("notBefore"), ck["field"], ck["value"])
    out.kv("  notAfter", cert.get("notAfter"), ck["field"], ck["value"])
    out.kv("  version", str(cert.get("version")), ck["field"], ck["value"])
    out.kv("  serial", cert.get("serialNumber"), ck["field"], ck["value"])
    san = flatten_san(cert.get("subjectAltName"))
    if san:
        out.line("  subjectAltName:", ck["field"])
        for k, val in san:
            out.kv(f"    {k}", val, ck["field"], ck["value"])
    try:
        exp = ssl.cert_time_to_seconds(cert.get("notAfter"))
        now = time.time()
        days_left = (exp - now) / 86400
        tc = COL["time"]
        out.kv("  days until expiry", f"{days_left:.2f}", tc["field"], tc["value"])
    except Exception:
        pass
    try:
        der = ssock.getpeercert(binary_form=True)
        out.kv("  der length", f"{len(der)} bytes", ck["field"], ck["value"])
        b64 = base64.encodebytes(der).decode()
        pem = "-----BEGIN CERTIFICATE-----\n" + b64 + "-----END CERTIFICATE-----\n"
        pem_path = os.path.join(outdir, f"{host.replace(':','_').replace('/','_')}_{port}.pem")
        with open(pem_path, "w") as pf:
            pf.write(pem)
        out.kv("  PEM saved", pem_path, ck["field"], ck["value"])
    except Exception as e:
        out.err("  PEM save failed", explain(e))
    return cert
