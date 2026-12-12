import os

SOURCES_FILE = os.path.join(os.path.dirname(__file__), "sources.txt")
OUT          = os.path.join(os.path.dirname(__file__), "alive_proxies.txt")
TEST_URL     = "http://api.ipify.org"

UA = {
    "User-Agent": "fetch/1.0",
    "Accept": "*/*",
    "Connection": "keep-alive",
}

MAX_LATENCY    = 3000
PROBE_TIMEOUT  = 4
EARLY_CHAIN_AT = 5
MAX_WORKING    = 500
WORKERS        = 50

COLORS = {
    "R": "\033[0m", "DIM": "\033[2m", "RED": "\033[31m", "GRN": "\033[32m",
    "YEL": "\033[33m", "BLU": "\033[34m", "MAG": "\033[35m", "CYN": "\033[36m",
}

def load_sources():
    with open(SOURCES_FILE) as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
