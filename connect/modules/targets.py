def parse_targets(raw_targets, ports_arg):
    pairs = []
    default_ports = [443]
    if ports_arg:
        default_ports = []
        for p in ports_arg.split(","):
            p = p.strip()
            if not p:
                continue
            try:
                default_ports.append(int(p))
            except ValueError:
                print(f"warning: ignoring bad port '{p}'")
        if not default_ports:
            default_ports = [443]
    for t in raw_targets:
        if t.isdigit():
            try:
                default_ports = [int(t)]
            except ValueError:
                pass
            continue
        if t.startswith("[") and "]:" in t:
            h, p = t.rsplit("]:", 1)
            h = h[1:]
            try:
                pairs.append((h, int(p)))
            except ValueError:
                pairs.append((h, default_ports[0]))
            continue
        if t.startswith("["):
            h = t[1:]
            for p in default_ports:
                pairs.append((h, p))
            continue
        if t.count(":") >= 2:
            pairs.append((t, default_ports[0]))
            print(f"note: {t} treated as IPv6 with port {default_ports[0]}; use [addr]:port for a different port")
            continue
        if t.count(":") == 1:
            h, p = t.rsplit(":", 1)
            try:
                pairs.append((h, int(p)))
                continue
            except ValueError:
                pass
        for p in default_ports:
            pairs.append((t, p))
    return pairs
