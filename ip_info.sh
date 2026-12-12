#!/bin/bash
# ip_info.sh — no-key IP geolocation + VPN detection
# Sources: ipwho.is, ipwhois.app, ip-api.com, proxycheck.io, ipinfo.io

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; CYAN='\033[0;36m'; MAGENTA='\033[0;35m'
WHITE='\033[1;37m'; GRAY='\033[0;90m'; BOLD='\033[1m'; NC='\033[0m'

show_help() {
    cat <<EOF
Usage: $0 [OPTIONS] [IP]
OPTIONS:
  -h, --help          Show this help
  -j, --json          Output raw JSON from all APIs
  -m, --maps-only     Show only mapping URLs
  -v, --vpn-only      Show only VPN detection
  -g, --geo-only      Show only geolocation
  -n, --network-only  Show only network/ISP data
EOF
    exit 0
}

IP=""; MODE="full"
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)          show_help ;;
        -j|--json)          MODE="json"; shift ;;
        -m|--maps-only)     MODE="maps"; shift ;;
        -v|--vpn-only)      MODE="vpn"; shift ;;
        -g|--geo-only)      MODE="geo"; shift ;;
        -n|--network-only)  MODE="network"; shift ;;
        -*)                 echo -e "${RED}Unknown option: $1${NC}"; show_help ;;
        *)                  IP="$1"; shift ;;
    esac
done
IP="${IP:-8.8.8.8}"
echo "$IP" | grep -qE '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' || { echo -e "${RED}Invalid IP${NC}"; exit 1; }

# --- Fetch (all keyless) ---
WHOIS_IO=$(curl -s --max-time 8 "http://ipwho.is/$IP")
WHOIS_APP=$(curl -s --max-time 8 "https://ipwhois.app/json/$IP")
IPAPI=$(curl -s --max-time 8 "http://ip-api.com/json/$IP?fields=status,country,countryCode,region,regionName,city,zip,lat,lon,timezone,isp,org,as,proxy,hosting,query")
IPINFO=$(curl -s --max-time 8 "https://ipinfo.io/$IP/json")
PROXYCHECK=$(curl -s --max-time 8 "https://proxycheck.io/v2/$IP?vpn=1&asn=1")

# --- JSON dump mode ---
if [ "$MODE" = "json" ]; then
    for name in WHOIS_IO WHOIS_APP IPAPI IPINFO PROXYCHECK; do
        echo -e "${CYAN}=== $name ===${NC}"
        eval "echo \"\$$name\"" | python3 -m json.tool 2>/dev/null || eval "echo \"\$$name\""
        echo
    done
    exit 0
fi

# --- Python JSON extractor (replaces fragile grep) ---
jget() { python3 -c "
import sys,json
d=json.load(sys.stdin)
for k in sys.argv[1].split('.'):
    if isinstance(d,list): d=d[int(k)]
    else: d=d.get(k) if isinstance(d,dict) else ''
    if d in (None,''): break
print(d if d not in (None,'') else '')
" "$1" 2>/dev/null; }

# --- Primary: ipwho.is ---
COUNTRY_NAME=$(echo "$WHOIS_IO"      | jget country)
COUNTRY_CODE=$(echo "$WHOIS_IO"      | jget country_code)
REGION1=$(echo      "$WHOIS_IO"      | jget region)
CITY1=$(echo        "$WHOIS_IO"      | jget city)
ZIP1=$(echo         "$WHOIS_IO"      | jget postal)
LAT1=$(echo         "$WHOIS_IO"      | jget latitude)
LON1=$(echo         "$WHOIS_IO"      | jget longitude)
CONTINENT=$(echo    "$WHOIS_IO"      | jget continent)
IN_EU=$(echo        "$WHOIS_IO"      | jget is_eu)
CAPITAL=$(echo      "$WHOIS_IO"      | jget capital)
CALLING=$(echo      "$WHOIS_IO"      | jget calling_code)
TIMEZONE1=$(echo    "$WHOIS_IO"      | jget timezone.id)
ISP=$(echo          "$WHOIS_IO"      | jget connection.isp)
ORG=$(echo          "$WHOIS_IO"      | jget connection.org)
ASN=$(echo          "$WHOIS_IO"      | jget connection.asn)
TLD=$(echo          "$WHOIS_IO"      | jget country_code | tr 'A-Z' 'a-z')

# --- Secondary: ipwhois.app (currency only) ---
CURRENCY=$(echo     "$WHOIS_APP"     | jget currency_code)
CURRENCY_NAME=$(echo "$WHOIS_APP"    | jget currency)

# --- ip-api.com (proxy/hosting flags, alt geo) ---
PROXY=$(echo        "$IPAPI"         | jget proxy)
HOSTING=$(echo      "$IPAPI"         | jget hosting)
REGION2=$(echo      "$IPAPI"         | jget regionName)
CITY2=$(echo        "$IPAPI"         | jget city)
LAT2=$(echo         "$IPAPI"         | jget lat)
LON2=$(echo         "$IPAPI"         | jget lon)

# --- ipinfo.io (hostname, anycast) ---
HOSTNAME=$(echo     "$IPINFO"        | jget hostname)
ANYCAST=$(echo      "$IPINFO"        | jget anycast)

# --- proxycheck.io (risk, independent verdict) ---
PC_PROXY=$(echo     "$PROXYCHECK"    | jget "$IP.proxy")
RISK=$(echo         "$PROXYCHECK"    | jget "$IP.risk")
PC_TYPE=$(echo      "$PROXYCHECK"    | jget "$IP.type")
PC_RANGE=$(echo     "$PROXYCHECK"    | jget "$IP.range")

# --- Defaults ---
PROXY="${PROXY:-false}"; HOSTING="${HOSTING:-false}"
IN_EU="${IN_EU:-false}"; ANYCAST="${ANYCAST:-false}"
RISK="${RISK:-0}"; PC_PROXY="${PC_PROXY:-no}"

# --- Verdict ---
if [ "$PROXY" = "true" ] || [ "$PC_PROXY" = "yes" ]; then
    VERDICT="VPN/Proxy Detected"; VERDICT_COLOR="${RED}"
elif [ "$HOSTING" = "true" ] || [ "$PC_TYPE" = "Hosting" ] || [ "$PC_TYPE" = "Business" ]; then
    VERDICT="Hosting / Business IP"; VERDICT_COLOR="${YELLOW}"
else
    VERDICT="Residential IP"; VERDICT_COLOR="${GREEN}"
fi

color_value() {
    case "$2" in
        true|True|yes|Yes)  echo -e "${GREEN}$1${NC}" ;;
        false|False|no|No)  echo -e "${RED}$1${NC}" ;;
        *)                  echo -e "${CYAN}$1${NC}" ;;
    esac
}

# --- Output modes ---
if [ "$MODE" = "vpn" ]; then
    echo -e "${BOLD}${WHITE}VPN DETECTION: ${CYAN}$IP${NC}\n"
    echo -e "${GRAY}Proxy (ip-api):${NC}      $(color_value "$PROXY" "$PROXY")"
    echo -e "${GRAY}Proxy (proxycheck):${NC}  $(color_value "$PC_PROXY" "$PC_PROXY")"
    echo -e "${GRAY}Hosting:${NC}             $(color_value "$HOSTING" "$HOSTING")"
    echo -e "${GRAY}IP Type:${NC}             ${CYAN}${PC_TYPE:-unknown}${NC}"
    echo -e "${GRAY}Risk Score:${NC}          ${CYAN}${RISK}${NC}"
    echo -e "${GRAY}Verdict:${NC}             ${VERDICT_COLOR}${VERDICT}${NC}"
    exit 0
fi

if [ "$MODE" = "maps" ]; then
    echo -e "${BOLD}${WHITE}MAPPING: ${CYAN}$IP${NC}\n"
    echo -e "${GRAY}Coords:${NC} ${CYAN}$LAT1,$LON1${NC}\n"
    echo -e "${GREEN}Google Maps:${NC}     https://www.google.com/maps?q=$LAT1,$LON1"
    echo -e "${GREEN}OpenStreetMap:${NC}   https://www.openstreetmap.org/?mlat=$LAT1&mlon=$LON1"
    echo -e "${GREEN}Bing Maps:${NC}       https://www.bing.com/maps?cp=$LAT1~$LON1"
    echo -e "${GREEN}Apple Maps:${NC}      https://maps.apple.com/?q=$LAT1,$LON1"
    exit 0
fi

if [ "$MODE" = "geo" ]; then
    echo -e "${BOLD}${WHITE}GEOLOCATION: ${CYAN}$IP${NC}\n"
    echo -e "${GRAY}Country:${NC}      ${GREEN}$COUNTRY_NAME${NC} (${CYAN}$COUNTRY_CODE${NC})"
    echo -e "${GRAY}Capital:${NC}      ${CYAN}$CAPITAL${NC}"
    echo -e "${GRAY}Region:${NC}       ${CYAN}$REGION1${NC} / ${CYAN}$REGION2${NC}"
    echo -e "${GRAY}City:${NC}         ${CYAN}$CITY1${NC} / ${CYAN}$CITY2${NC}"
    echo -e "${GRAY}Postal:${NC}       ${CYAN}$ZIP1${NC}"
    echo -e "${GRAY}Coordinates:${NC}  ${CYAN}$LAT1,$LON1${NC}"
    echo -e "${GRAY}Timezone:${NC}     ${CYAN}$TIMEZONE1${NC}"
    echo -e "${GRAY}Continent:${NC}    ${CYAN}$CONTINENT${NC}"
    echo -e "${GRAY}In EU:${NC}        $(color_value "$IN_EU" "$IN_EU")"
    exit 0
fi

if [ "$MODE" = "network" ]; then
    echo -e "${BOLD}${WHITE}NETWORK INFO: ${CYAN}$IP${NC}\n"
    echo -e "${GRAY}ISP:${NC}           ${GREEN}$ISP${NC}"
    echo -e "${GRAY}Organization:${NC}  ${CYAN}$ORG${NC}"
    echo -e "${GRAY}ASN:${NC}           ${CYAN}AS$ASN${NC}"
    [ -n "$HOSTNAME" ] && echo -e "${GRAY}Hostname:${NC}      ${CYAN}$HOSTNAME${NC}"
    [ -n "$PC_RANGE" ] && echo -e "${GRAY}Network Range:${NC} ${CYAN}$PC_RANGE${NC}"
    exit 0
fi

# --- Full output ---
echo -e "${BOLD}${WHITE}IP: ${CYAN}$IP${NC}"
echo -e "${GRAY}Generated: $(date '+%Y-%m-%d %H:%M:%S')${NC}\n"

echo -e "${BOLD}${WHITE}GEOLOCATION${NC}"
echo -e "${GRAY}Country:${NC}      ${GREEN}$COUNTRY_NAME${NC} (${CYAN}$COUNTRY_CODE${NC})"
echo -e "${GRAY}Region:${NC}       ${CYAN}$REGION1${NC} / ${CYAN}$REGION2${NC}"
echo -e "${GRAY}City:${NC}         ${CYAN}$CITY1${NC} / ${CYAN}$CITY2${NC}"
echo -e "${GRAY}Postal Code:${NC}  ${CYAN}$ZIP1${NC}"
echo -e "${GRAY}Coordinates:${NC}  ${CYAN}$LAT1,$LON1${NC}"
echo -e "${GRAY}Timezone:${NC}     ${CYAN}$TIMEZONE1${NC}"
[ "$ANYCAST" = "true" ] && echo -e "${GRAY}Anycast:${NC}      ${GREEN}Yes${NC}"

echo -e "\n${BOLD}${WHITE}NETWORK${NC}"
echo -e "${GRAY}ISP:${NC}           ${GREEN}$ISP${NC}"
echo -e "${GRAY}Organization:${NC}  ${CYAN}$ORG${NC}"
echo -e "${GRAY}ASN:${NC}           ${CYAN}AS$ASN${NC}"
[ -n "$HOSTNAME" ] && echo -e "${GRAY}Hostname:${NC}      ${CYAN}$HOSTNAME${NC}"
[ -n "$PC_RANGE" ] && echo -e "${GRAY}Network Range:${NC} ${CYAN}$PC_RANGE${NC}"

echo -e "\n${BOLD}${WHITE}VPN/PROXY DETECTION${NC}"
echo -e "${GRAY}Proxy:${NC}        $(color_value "$PROXY" "$PROXY")"
echo -e "${GRAY}Hosting:${NC}      $(color_value "$HOSTING" "$HOSTING")"
echo -e "${GRAY}IP Type:${NC}      ${CYAN}${PC_TYPE:-unknown}${NC}"
echo -e "${GRAY}Risk Score:${NC}   ${CYAN}${RISK}${NC}"
echo -e "${GRAY}Verdict:${NC}      ${VERDICT_COLOR}${VERDICT}${NC}"

echo -e "\n${BOLD}${WHITE}ADDITIONAL${NC}"
echo -e "${GRAY}Capital:${NC}      ${CYAN}$CAPITAL${NC}"
echo -e "${GRAY}TLD:${NC}          ${CYAN}.$TLD${NC}"
echo -e "${GRAY}Continent:${NC}    ${CYAN}$CONTINENT${NC}"
echo -e "${GRAY}In EU:${NC}        $(color_value "$IN_EU" "$IN_EU")"
echo -e "${GRAY}Calling Code:${NC} ${CYAN}+$CALLING${NC}"
echo -e "${GRAY}Currency:${NC}     ${CYAN}$CURRENCY${NC} (${CURRENCY_NAME})"

echo -e "\n${BOLD}${WHITE}MAPPING${NC}"
echo -e "${GREEN}Google Maps:${NC}     https://www.google.com/maps?q=$LAT1,$LON1"
echo -e "${GREEN}OpenStreetMap:${NC}   https://www.openstreetmap.org/?mlat=$LAT1&mlon=$LON1"
