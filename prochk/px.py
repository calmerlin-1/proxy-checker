#!/usr/bin/env python3
import concurrent.futures as cf
import time
from config import (load_sources, TEST_URL, PROBE_TIMEOUT, MAX_LATENCY,
                    EARLY_CHAIN_AT, MAX_WORKING, WORKERS, OUT)
from utils  import (log, save_and_exit, install_signal_handlers, fetch_source,
                    probe, write_alive, W, SLOW, DEAD, INTERRUPTED, CHAIN_FIRED)

install_signal_handlers()

# ---------- PHASE 1 ----------
SRC = load_sources()
log("CYN", "PHASE START - source acquisition")
log("DIM", "sources: %d | max latency: %dms | hard deadline: %ds"
           % (len(SRC), MAX_LATENCY, PROBE_TIMEOUT))
print()

P = set(); counts = []
for u in SRC:
    m = fetch_source(u)
    counts.append(len(m))
    before = len(P); P |= set(m)
    log("MAG", "  MERGE: +%d new total=%d" % (len(P) - before, len(P)))
P = list(P)
print()
log("CYN", "PHASE SUMMARY")
log("GRN", "unique: %d" % len(P))
print()
if not P:
    save_and_exit()

# ---------- PHASE 2 ----------
log("CYN", "PHASE START - validation")
log("DIM", "candidates: %d | workers: %d | hard deadline: %ds"
           % (len(P), WORKERS, PROBE_TIMEOUT))
print()

done = [0]; ok = [0]; t0 = time.perf_counter()
stop_flag = [False]
executor  = cf.ThreadPoolExecutor(WORKERS)
try:
    futs = {executor.submit(probe, p, TEST_URL): p for p in P}
    for fut in cf.as_completed(futs):
        if INTERRUPTED[0] or stop_flag[0]:
            break
        done[0] += 1
        st, p, ms = fut.result()
        if st == "OK":
            W.append((p, ms)); ok[0] += 1
            log("GRN", "  ALIVE %-22s %6.0fms  working=%d tested=%d/%d"
                       % (p, ms, ok[0], done[0], len(P)))
            if not CHAIN_FIRED[0] and len(W) >= EARLY_CHAIN_AT:
                CHAIN_FIRED[0] = True
                log("CYN", "  *** %d alive, chain can start ***" % len(W))
            if len(W) >= MAX_WORKING:
                log("CYN", "  *** MAX_WORKING=%d reached ***" % MAX_WORKING)
                stop_flag[0] = True
                break
        elif st == "SLOW":
            SLOW.append((p, ms))
        elif st == "TMO":
            DEAD.append((p, ms))
        else:
            DEAD.append((p, ms))
finally:
    executor.shutdown(wait=False)

print()
log("CYN", "PHASE SUMMARY")
log("DIM", "tested: %d | elapsed: %.1fs" % (done[0], time.perf_counter() - t0))
log("GRN", "alive: %d (<=%dms)" % (len(W), MAX_LATENCY))
log("DIM", "discarded: slow=%d dead=%d" % (len(SLOW), len(DEAD)))
log("DIM", "hit rate: %.1f%%" % (100 * len(W) / max(done[0], 1)))
if not W:
    save_and_exit()

if write_alive():
    log("GRN", "WROTE %d alive proxies to %s (sorted by latency)" % (len(W), OUT))

# ---------- PHASE 3 ----------
print()
log("CYN", "PHASE START - dynamic chain")
for idx, (p, ms) in enumerate(W[:10]):
    log("DIM", "  #%d %s %.0fms" % (idx + 1, p, ms))

chain = [p for p, _ in W]
i = [0]

def req(url):
    for n in range(len(chain)):
        if INTERRUPTED[0]:
            return None
        p = chain[i[0]]; i[0] = (i[0] + 1) % len(chain)
        st, _, ms = probe(p, url)
        if st != "OK":
            continue
        log("GRN", "  try%d/%d %s OK %.0fms" % (n + 1, len(chain), p, ms))
        try:
            import urllib.request
            o = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": "http://" + p, "https": "http://" + p}))
            return o.open(url, timeout=PROBE_TIMEOUT).read()
        except Exception:
            return None
    return None

res = req(TEST_URL)
print()
log("CYN", "PHASE SUMMARY")
if res:
    log("GRN", "result: SUCCESS")
    log("DIM", "response: %r" % res[:80])
else:
    log("RED", "result: FAILED")
INTERRUPTED[0] = True
