import urllib.request, re, time, os, threading, atexit, signal
from config import UA, PROBE_TIMEOUT, MAX_LATENCY, OUT, COLORS as C

W, SLOW, DEAD = [], [], []
INTERRUPTED   = [False]
CHAIN_FIRED   = [False]

# Colors that are allowed to print. Rejects are silent.
QUIET_COLORS = {"RED", "YEL"}   # suppress SLOW / TMO / DEAD lines

def log(color, msg):
    if color in QUIET_COLORS:
        return
    print(C[color] + str(msg) + C["R"], flush=True)

def write_alive():
    """Write alive proxies sorted by latency ascending."""
    W.sort(key=lambda x: x[1])
    try:
        with open(OUT, "w") as f:
            for p, ms in W:
                f.write("%s  # %.0fms\n" % (p, ms))
        return True
    except Exception as e:
        print(C["RED"] + "write failed: %s" % e + C["R"], flush=True)
        return False

def save_and_exit(signum=None, frame=None):
    if INTERRUPTED[0]:
        return
    INTERRUPTED[0] = True
    print()
    log("CYN", "PHASE SUMMARY (interrupted)")
    log("DIM", "collected: working=%d slow=%d dead=%d" % (len(W), len(SLOW), len(DEAD)))
    if W:
        if write_alive():
            log("GRN", "WROTE %d proxies to %s" % (len(W), OUT))
    else:
        log("YEL", "no working proxies to save")
    log("RED", "exiting on signal %s" % (signum or "CTRL+C"))
    os._exit(0)

def install_signal_handlers():
    signal.signal(signal.SIGINT, save_and_exit)
    signal.signal(signal.SIGTERM, save_and_exit)
    atexit.register(lambda: save_and_exit(None, None))

def fetch_source(url):
    host = url.split("/")[2]
    for attempt in range(1, 4):
        log("BLU", "%s try%d/3" % (host, attempt))
        try:
            req = urllib.request.Request(url, headers=UA)
            d   = urllib.request.urlopen(req).read().decode("utf8", "ignore")
            m   = re.findall(r"\d+\.\d+\.\d+\.\d+:\d+", d)
            log("GRN", "  OK %d candidates" % len(m))
            return m
        except Exception as e:
            log("RED", "  FAIL %s" % type(e).__name__)
            if attempt < 3:
                time.sleep(1)
    return []

def probe(proxy, url, timeout=PROBE_TIMEOUT):
    start = time.perf_counter()
    box   = [None]

    def worker():
        try:
            o = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": "http://" + proxy,
                                             "https": "http://" + proxy}))
            o.open(url, timeout=timeout).read()
            ms = (time.perf_counter() - start) * 1000
            box[0] = ("SLOW" if ms > MAX_LATENCY else "OK", proxy, ms)
        except Exception:
            box[0] = ("DEAD", proxy, (time.perf_counter() - start) * 1000)

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    th.join(timeout)
    if th.is_alive():
        return ("TMO", proxy, timeout * 1000)
    return box[0] or ("DEAD", proxy, (time.perf_counter() - start) * 1000)
