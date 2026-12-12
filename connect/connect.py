#!/data/data/com.termux/files/usr/bin/python3
import sys
import os
import time

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_DIR)

TRACE_START = time.perf_counter()

PYV = "-pyv" in sys.argv
if PYV:
    sys.argv.remove("-pyv")

if PYV:
    from modules.tracer import enable_import_trace
    enable_import_trace(TRACE_START)

from colorama import init, Fore, Style
init(autoreset=True)

import argparse
import json
from modules.runner import run
from modules.targets import parse_targets
from modules.output import Out, COL
from modules.errors import explain

if PYV:
    from modules.tracer import enable_python_trace
    enable_python_trace(PROJECT_DIR)

def main():
    parser = argparse.ArgumentParser(description="TLS/TCP inspector")
    parser.add_argument("targets", nargs="+", help="host or host:port or [ipv6]:port")
    parser.add_argument("-p", "--ports", default=None, help="comma-separated ports")
    parser.add_argument("-d", "--dns", default=None, help="DNS server to use")
    parser.add_argument("-v", "--verbose", action="store_true", help="verbose python execution")
    parser.add_argument("-t", "--trace", action="store_true", help="profile the run")
    parser.add_argument("--maxval", type=int, default=120, help="truncate values")
    args = parser.parse_args()

    outdir = os.path.join(PROJECT_DIR, "output")
    os.makedirs(outdir, exist_ok=True)

    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    stamp_file = stamp.replace(":", "")
    logpath = os.path.join(outdir, f"run_{stamp_file}.txt")
    jsonpath = os.path.join(outdir, f"run_{stamp_file}.json")

    targets = parse_targets(args.targets, args.ports)
    results = []

    out = Out(logpath, args.maxval)
    out.line(f"scan start: {stamp}", Fore.CYAN + Style.BRIGHT)
    out.line(f"targets: {len(targets)}", Fore.CYAN + Style.BRIGHT)
    if args.dns:
        out.line(f"dns server: {args.dns}", Fore.CYAN + Style.BRIGHT)
    if args.verbose:
        out.line("verbose: on", Fore.CYAN + Style.BRIGHT)
    if args.trace:
        out.line("profile: on", Fore.CYAN + Style.BRIGHT)

    if args.trace:
        import cProfile
        pr = cProfile.Profile()
        pr.enable()

    run_start = time.perf_counter()
    for host, port in targets:
        try:
            run(host, port, out, outdir, args.dns, args.verbose, results)
        except Exception as e:
            out.err(f"[{host}:{port}] unhandled", explain(e))
            if args.verbose:
                import traceback
                traceback.print_exc()
    run_total = time.perf_counter() - run_start

    if args.trace:
        import pstats, io
        pr.disable()
        s = io.StringIO()
        ps = pstats.Stats(pr, stream=s).sort_stats("cumulative")
        ps.print_stats(20)
        out.header("Python profile (top 20)")
        for line in s.getvalue().splitlines():
            out.line(line, Fore.WHITE)

    out.header("Run summary")
    tc = COL["time"]
    out.kv("targets", str(len(targets)), tc["field"], tc["value"])
    out.kv("run total", f"{(run_total)*1000:.3f} ms", tc["field"], tc["value"])

    with open(jsonpath, "w") as jf:
        json.dump({"stamp": stamp, "results": results}, jf, indent=2, default=str)

    out.close()

    print()
    print(Fore.GREEN + Style.BRIGHT + f"plain log: {logpath}" + Style.RESET_ALL)
    print(Fore.GREEN + Style.BRIGHT + f"json:      {jsonpath}" + Style.RESET_ALL)

if __name__ == "__main__":
    main()
