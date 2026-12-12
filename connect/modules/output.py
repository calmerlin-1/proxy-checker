from colorama import Fore, Style

COL = {
    "dns":  {"field": Fore.CYAN + Style.BRIGHT,    "value": Fore.WHITE + Style.BRIGHT},
    "tcp":  {"field": Fore.GREEN + Style.BRIGHT,   "value": Fore.WHITE + Style.BRIGHT},
    "tls":  {"field": Fore.MAGENTA + Style.BRIGHT, "value": Fore.WHITE + Style.BRIGHT},
    "cert": {"field": Fore.BLUE + Style.BRIGHT,    "value": Fore.WHITE + Style.BRIGHT},
    "time": {"field": Fore.YELLOW + Style.BRIGHT,  "value": Fore.WHITE + Style.BRIGHT},
    "verb": {"field": Fore.RED + Style.BRIGHT,     "value": Fore.YELLOW + Style.BRIGHT},
    "err":  {"field": Fore.RED + Style.BRIGHT,     "value": Fore.RED + Style.BRIGHT},
}

def truncate(s, n):
    s = str(s)
    if len(s) <= n:
        return s
    return s[: n - 3] + "..."

class Out:
    def __init__(self, path, maxval):
        self.f = open(path, "w")
        self.maxval = maxval
    def line(self, text="", color=None):
        if color:
            print(color + text + Style.RESET_ALL)
        else:
            print(text)
        self.f.write(text + "\n")
        self.f.flush()
    def kv(self, field, value, field_color, value_color):
        v = truncate(value, self.maxval)
        display = f"{field_color}{field}{Style.RESET_ALL} {value_color}{v}{Style.RESET_ALL}"
        print(display)
        self.f.write(f"{field} {v}\n")
        self.f.flush()
    def err(self, field, message):
        ec = COL["err"]
        self.kv(field, message, ec["field"], ec["value"])
    def blank(self):
        print()
        self.f.write("\n")
        self.f.flush()
    def header(self, text, color=None):
        self.blank()
        c = color if color else Fore.CYAN + Style.BRIGHT
        print(c + text + Style.RESET_ALL)
        self.f.write(text + "\n")
        self.f.flush()
    def close(self):
        self.f.close()

class Verb:
    def __init__(self, out, enabled):
        self.out = out
        self.enabled = enabled
    def log(self, func, msg):
        if not self.enabled:
            return
        fc = COL["verb"]["field"]
        vc = COL["verb"]["value"]
        self.out.kv(f"[{func}]", msg, fc, vc)
