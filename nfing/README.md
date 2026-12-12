# nfing — Bayesian Fingerprinter

Single-binary fingerprinting tool. Detects OS, servers, frameworks, CMS, CDN, WAF,
databases, IoT devices, TLS/TCP stacks, and hundreds of other signatures from
HTTP headers, HTML bodies, SSH banners, TCP fingerprints, and gzipped responses.

    Binary: nfing            25 KB (stripped)
    Brain:  brain_memory.bin 117 KB (508 records, 26 categories)
    Total: ~142 KB

## Quick Start

    cd ~/nfing

    # Basic detection
    ./nfing detect "Server: nginx/1.24.0 (Ubuntu)"

    # Verbose (show posteriors)
    ./nfing detect -v "Server: nginx/1.24.0 (Ubuntu)"

    # Detect from gzipped response (auto-decompresses)
    curl -sI https://nginx.org | gzip > r.gz
    ./nfing detect --file r.gz

    # Full brain debug (shows every match + version)
    ./nfing debug "Server: nginx/1.24.0"

## Commands

| Command | Description |
|---------|-------------|
| `nfing detect <input>` | Analyze text input |
| `nfing detect --file <path>` | Analyze file (detects gzip/png/jpeg/etc, auto-decompress) |
| `nfing detect -v <input>` | Verbose — show all matches + posteriors |
| `nfing debug <input>` | Full brain scan — HIT/miss every record |
| `nfing categories` | List all 26 categories |
| `nfing list <filter>` | Show brain records matching filter |
| `nfing train <pattern> <cat> <name> [weight]` | Add a record (weight default 10) |
| `nfing reset` | Wipe brain |
| `nfing --version` | Show version |
| `nfing --help` | Show help |

## Example Output

    $ ./nfing detect "Server: nginx/1.24.0 (Ubuntu)
    X-Powered-By: PHP/8.2.0
    mysql/8.0.30"

    Database
      mysql 8.0.30

    Web Server
      nginx 1.24.0

    Programming Language
      php 8.2.0

    Operating System
      ubuntu_linux

## What It Detects

### Operating Systems
Linux distros (Ubuntu, Debian, CentOS, RHEL, Fedora, Arch, Alpine, Kali, Raspbian),
Windows (10, 11, Server 2016/2019/2022/2025), macOS, iOS, Android, FreeBSD,
OpenBSD, NetBSD, Cisco IOS/NX-OS, Juniper, MikroTik, pfSense, OpenWRT, DD-WRT.

### Web Servers
nginx, Apache, Microsoft IIS, lighttpd, Caddy, OpenResty, Tomcat, Jetty, LiteSpeed,
Cherokee, H2O, Kestrel, WEBrick.

### Languages
PHP, ASP.NET, Java, Node.js, Python, Ruby, Go, Perl, ColdFusion.

### Frameworks
Django, Flask, Spring, Rails, Laravel, Symfony, Express, Next.js, Nuxt,
ASP.NET MVC, CodeIgniter, jQuery, Bootstrap, React, Vue, Angular.

### CMS
WordPress, Drupal, Joomla, Magento, Shopify.

### CDN / WAF / Edge
Cloudflare, Fastly, AWS CloudFront, Azure Front Door, Google Cloud CDN, Akamai,
BunnyCDN, DDoS-Guard, KeyCDN, StackPath, Varnish, HAProxy, Envoy, Traefik,
Kong, Vercel, Netlify, GitHub.

### Databases
MySQL, MariaDB, PostgreSQL, Redis, MongoDB.

### Services (banner)
SSH (OpenSSH, Dropbear, Paramiko, libssh, Cisco, Solaris),
SMTP (Postfix, Exim, Sendmail, Exchange, Dovecot, Zimbra),
FTP (ProFTPD, vsFTPd, FileZilla, Pure-FTPd, Serv-U),
IMAP/POP3 (Dovecot).

### Hardware / IoT
Hikvision, Dahua, Axis cameras; IP webcams; routers (micro_httpd, RomPager,
Askey, D-Link); printers (EPSON, HP); UPnP devices.

### Network Fingerprints
- **TCP**: TTL (30, 32, 60, 62, 64, 126, 128, 254, 255), window sizes, MSS,
  SACK, window scale, timestamps, TCP options
- **TLS**: versions (1.0-1.3, SSL 3.0), JA3 client hashes (Chrome, Firefox,
  Safari, Android, Python, curl), cipher suites, ALPN, curves, extensions
- **DNS**: BIND, Windows DNS, PowerDNS, Unbound, dnsmasq, CoreDNS, Knot, NSD

### Analytics / JS / CSS
jQuery, React, Vue, Angular, Bootstrap, Tailwind, FontAwesome,
Google Tag Manager, Google Analytics, Facebook Pixel, Hotjar,
jsDelivr, cdnjs, unpkg.

### Error Pages
Tomcat, Spring (Whitelabel), Django, Flask (Werkzeug), Laravel, Symfony,
Rails (ActionController), Express (`Cannot GET /`), PHP errors, ASP.NET errors.

## Features

### Version Extraction
Any banner with a version number is captured and compared **semantically**:

    nginx/1.24.0              → nginx 1.24.0
    Apache/2.4.62             → apache 2.4.62
    SSH-2.0-OpenSSH_8.9p1     → openssh 8.9p1
    Ubuntu-3ubuntu0.5         → ubuntu_linux 3ubuntu0.5
    MySQL 8.0.30              → mysql 8.0.30

When multiple versions are in the same response, the **highest wins**:

    "Apache/1.0 Apache/2.4 Apache/2.4.62"  →  apache 2.4.62

### Winner-Take-All (Softmax Lateral Inhibition)
Within each category, the strongest signature wins and contradictions are
suppressed to 0% posterior. Uses temperature-scaled softmax (`score⁴/best³`)
to sharpen the distribution. Verbose mode shows all:

    $ ./nfing detect -v "ubuntu/22.04 Windows NT 10.0.19045"
    Operating System
      ubuntu_linux 22.04 [82%]
      windows_10 [0%]

### gzip Decompression
`detect --file` auto-detects gzip magic, decompresses, and analyzes the text.
Also detects PNG, JPEG, GIF, PDF, ELF, MZ, RAR, 7z, WASM, zstd, bzip2, xz.

    $ ./nfing detect --file response.gz
    [file type: gzip]
    [decompressed: 91 bytes]

    CDN
      cloudflare 1234
    Web Server
      nginx 1.24.0
    ...

### Raw TLS Scanner
Even without trained patterns, `cipher:` and `ja3:` lines are printed:

    $ ./nfing detect "cipher: TLS_AES_128_GCM_SHA256
    cipher: TLS_CHACHA20_POLY1305_SHA256
    ja3: cd08e31494f9531f560d64c695473da9"

    Cipher Suites (raw)
      TLS_AES_128_GCM_SHA256
      TLS_CHACHA20_POLY1305_SHA256
    TLS (raw)
      ja3=cd08e31494f9531f560d64c695473da9

## Training

Add your own signatures:

    ./nfing train "<pattern>" <category> <name> [weight]

Examples:

    ./nfing train "myapp/" server myapp 50
    ./nfing train "X-Custom: Acme" services acme 40
    ./nfing train "ttl:1" tcp icmp_legacy 25

The pattern is a plain substring (case-insensitive). Longer patterns are
safer (min 4 chars enforced to prevent false positives). Weight is the base
prior; multiple trains accumulate learned weight.

## Brain Storage

    File:      brain_memory.bin
    Magic:     NFB2 (4 bytes)
    Records:   508 (4 bytes count follows magic)
    Record:    232 bytes each (fixed-size, packed)

    [pattern:128][category:32][name:64][weight:2][learned:2][hit_count:4]

Efficiency at scale:
    500 records    →  ~117 KB
    5,000 records  →  ~1.16 MB
    50,000 records →  ~11.6 MB

Linear scan per detect: O(records × input_length). At 500 records,
sub-millisecond on 100KB input. At 5,000 records, ~10ms. At 50,000,
needs index — planned.

## Design Notes

- **No external libraries** except `-lz` for gzip
- **Single binary**, no install, runs from any directory
- **Brain is portable** — copy `brain_memory.bin` anywhere
- **Deterministic** — same input always gives same output
- **Winner-take-all** per category, not global — you can't be nginx AND apache
- **Case-insensitive** substring matching
- **Pattern anchors** (`/`, `_`, ` `, `:`) enable reliable version extraction

## Limits

- Input is text (headers, HTML, banners). For binary use `--file`.
- Patterns must be ≥ 4 characters (shorter patterns are skipped to avoid false positives)
- Not a scanner — expects the response, doesn't connect to hosts
- No HTTP client built in — pipe curl output to `--file` or `detect`

## Files

    nfing              — the binary (25 KB)
    nfing.c            — the source (28 KB, single file)
    brain_memory.bin   — the brain (117 KB, 508 records)
    README.md          — this file
    Makefile           — `make` / `make clean`

## License

Public domain. Do what you want.

