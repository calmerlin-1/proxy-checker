#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>
#include <strings.h>
#include <stdint.h>
#include <ctype.h>
#include <sys/stat.h>
#include <unistd.h>

#define MAGIC "NFB2"
#define MAX_CAT 32
#define MAX_NAME 64
#define MAX_PATH 512
#define MAX_MATCHES 2048

/* ===== On-disk record, fixed size ===== */
typedef struct __attribute__((packed)) {
    char     pattern[128];
    char     category[MAX_CAT];
    char     name[MAX_NAME];
    int16_t  weight;      /* base prior */
    int16_t  learned;     /* accumulated from training */
    uint32_t hit_count;
} record_t;

/* ===== Brain ===== */
typedef struct {
    record_t* recs;
    uint32_t  count;
    uint32_t  capacity;
    /* 4-gram hash index: bucket b holds list of record indices */
    int32_t*  buckets[256];
    uint32_t  bucket_n[256];
    uint32_t  bucket_cap[256];
} brain_t;

/* ===== Colors ===== */
#define G "\033[92m"
#define C "\033[96m"
#define R "\033[91m"
#define Y "\033[93m"
#define D "\033[2m"
#define RS "\033[0m"
#define B "\033[1m"

/* ===== Utility ===== */
static int ci_find(const char* hay, const char* needle, size_t nl) {
    if (!nl || nl > 127) return 0;
    for (const char* p = hay; *p; p++)
        if (strncasecmp(p, needle, nl) == 0) return 1;
    return 0;
}

static const char* ci_find_ptr(const char* hay, const char* needle, size_t nl) {
    if (!nl || nl > 127) return NULL;
    for (const char* p = hay; *p; p++)
        if (strncasecmp(p, needle, nl) == 0) return p;
    return NULL;
}

/* ===== Load ===== */


/* compare two version strings semantically: "2.4.62" > "2.4.50" > "2.4" */
static int version_cmp(const char* a, const char* b) {
    if (!a || !b) return 0;
    while (*a && *b) {
        if (isdigit((unsigned char)*a) && isdigit((unsigned char)*b)) {
            long va = strtol(a, (char**)&a, 10);
            long vb = strtol(b, (char**)&b, 10);
            if (va != vb) return (va > vb) ? 1 : -1;
        } else {
            if (*a != *b) return (*a > *b) ? 1 : -1;
            a++; b++;
        }
        if (*a == '.') a++;
        if (*b == '.') b++;
    }
    if (*a) return 1;
    if (*b) return -1;
    return 0;
}

static int grab_version(const char* input, const char* pattern, size_t plen,
                        char* out, size_t outsz) {
    out[0] = 0;
    if (plen == 0 || plen > 127) return 0;

    char best_str[32] = {0};
    const char* scan = input;

    while (*scan) {
        /* find next occurrence of pattern from scan */
        const char* p = scan;
        int found = 0;
        while (*p) {
            int hit = 1;
            for (size_t k = 0; k < plen; k++) {
                if (!p[k] || tolower((unsigned char)p[k]) != tolower((unsigned char)pattern[k])) {
                    hit = 0; break;
                }
            }
            if (hit) { found = 1; break; }
            p++;
        }
        if (!found) break;
        scan = p + plen;

        const char* q = p + plen;
        char plast = pattern[plen-1];
        int pat_ends_sep = (plast=='/'||plast=='_'||plast=='-'||plast==' '||plast==':');
        if (!pat_ends_sep) {
            if (*q != '/' && *q != '_' && *q != '-' && *q != ' ' && *q != ':' && *q != '=') continue;
            q++;
        }
        while (*q == ' ' || *q == '\t') q++;
        if (!isdigit((unsigned char)*q)) continue;

        char cand[32] = {0};
        size_t ci = 0;
        while (*q && ci + 1 < sizeof(cand)) {
            if (isdigit((unsigned char)*q) || *q == '.' || *q == '-' || *q == '+') {
                cand[ci++] = *q++;
            } else if (ci > 0 && isdigit((unsigned char)cand[ci-1]) &&
                       islower((unsigned char)*q) && isdigit((unsigned char)q[1])) {
                cand[ci++] = *q++;
            } else break;
        }
        cand[ci] = 0;
        while (ci > 0 && (cand[ci-1]=='.'||cand[ci-1]=='-'||cand[ci-1]=='+')) cand[--ci]=0;
        if (ci == 0) continue;
        int dots = 0, digits = 0;
        for (size_t k = 0; k < ci; k++) {
            if (cand[k]=='.') dots++;
            if (isdigit((unsigned char)cand[k])) digits++;
        }
        if (dots > 4 || digits == 0) continue;
        if (dots == 0 && ci > 6) continue;

        if (best_str[0] == 0 || version_cmp(cand, best_str) > 0) {
            strncpy(best_str, cand, sizeof(best_str)-1);
            best_str[sizeof(best_str)-1] = 0;
        }
    }

    if (best_str[0] == 0) return 0;
    strncpy(out, best_str, outsz - 1);
    out[outsz - 1] = 0;
    /* reject short pure-digit versions ("99", "5") that are likely random IDs */
    {
        size_t olen = strlen(out);
        if (olen > 0 && olen <= 3) {
            int all_digits = 1;
            for (size_t k = 0; k < olen; k++)
                if (!isdigit((unsigned char)out[k])) { all_digits = 0; break; }
            if (all_digits) return 0;
        }
    }
    return 1;
}



static uint32_t hash4(const char* s) {
    uint32_t h = 5381;
    for (int i = 0; i < 4 && s[i]; i++)
        h = ((h << 5) + h) + tolower((unsigned char)s[i]);
    return h & 0xFF;
}

static void build_index(brain_t* b) {
    for (int i = 0; i < 256; i++) {
        b->bucket_n[i] = 0;
        if (!b->buckets[i]) {
            b->bucket_cap[i] = 32;
            b->buckets[i] = malloc(b->bucket_cap[i] * sizeof(int32_t));
        }
    }
    for (uint32_t i = 0; i < b->count; i++) {
        size_t plen = strnlen(b->recs[i].pattern, 128);
        if (plen < 4) continue;
        for (size_t j = 0; j + 4 <= plen; j++) {
            uint32_t h = hash4(b->recs[i].pattern + j);
            if (b->bucket_n[h] >= b->bucket_cap[h]) {
                b->bucket_cap[h] *= 2;
                b->buckets[h] = realloc(b->buckets[h], b->bucket_cap[h] * sizeof(int32_t));
            }
            /* avoid duplicates in bucket */
            int32_t dup = 0;
            for (uint32_t k = 0; k < b->bucket_n[h]; k++)
                if (b->buckets[h][k] == (int32_t)i) { dup = 1; break; }
            if (!dup) b->buckets[h][b->bucket_n[h]++] = (int32_t)i;
        }
    }
}

static brain_t* brain_load(brain_t* b, const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) { memset(b, 0, sizeof(*b)); return NULL; }
    char magic[5] = {0};
    if (fread(magic, 1, 4, f) != 4 || memcmp(magic, MAGIC, 4)) { fclose(f); return NULL; }
    if (fread(&b->count, 4, 1, f) != 1) { fclose(f); return NULL; }
    b->capacity = b->count + 64;
    b->recs = calloc(b->capacity, sizeof(record_t));
    if (fread(b->recs, sizeof(record_t), b->count, f) != b->count) { fclose(f); return NULL; }
    fclose(f);
    return b;
}

static int rec_cmp(const void* a, const void* b) {
    const record_t* ra = a;
    const record_t* rb = b;
    return strcasecmp(ra->pattern, rb->pattern);
}

static int brain_save(brain_t* b, const char* path) {
    qsort(b->recs, b->count, sizeof(record_t), rec_cmp);
    FILE* f = fopen(path, "wb");
    if (!f) return -1;
    fwrite(MAGIC, 1, 4, f);
    fwrite(&b->count, 4, 1, f);
    fwrite(b->recs, sizeof(record_t), b->count, f);
    fclose(f);
    return 0;
}

static record_t* brain_find(brain_t* b, const char* pat, const char* cat, const char* name) {
    for (uint32_t i = 0; i < b->count; i++) {
        if (!strcasecmp(b->recs[i].pattern, pat) &&
            !strcasecmp(b->recs[i].category, cat) &&
            !strcasecmp(b->recs[i].name, name))
            return &b->recs[i];
    }
    return NULL;
}

static void brain_add(brain_t* b, const char* pat, const char* cat, const char* name, int weight) {
    record_t* r = brain_find(b, pat, cat, name);
    if (r) { r->learned += weight; return; }
    if (b->count >= b->capacity) {
        b->capacity = b->capacity ? b->capacity * 2 : 512;
        b->recs = realloc(b->recs, b->capacity * sizeof(record_t));
    }
    r = &b->recs[b->count++];
    memset(r, 0, sizeof(*r));
    strncpy(r->pattern, pat, 127);
    strncpy(r->category, cat, MAX_CAT - 1);
    strncpy(r->name, name, MAX_NAME - 1);
    r->weight = weight;
}

/* ===== Match result ===== */
typedef struct {
    char category[MAX_CAT];
    char name[MAX_NAME];
    char pattern[128];
    char version[32];
    int  score;
    int  posterior;
} match_t;

static void refine(match_t* m, int n, int total);

typedef struct {
    const char* headers;
    size_t      headers_len;
    const char* body;
    size_t      body_len;
    int         is_http;
} parsed_input_t;

static parsed_input_t parse_input(const char* input) {
    parsed_input_t p;
    p.headers = input;
    p.headers_len = strlen(input);
    p.body = NULL;
    p.body_len = 0;
    p.is_http = 0;
    const char* sep = strstr(input, "\r\n\r\n");
    if (!sep) sep = strstr(input, "\n\n");
    if (sep) {
        p.headers_len = sep - input;
        p.body = sep + (sep[0] == '\r' ? 4 : 2);
        p.body_len = strlen(p.body);
        p.is_http = 1;
    } else if (!strncasecmp(input, "HTTP/", 5) ||
               !strncasecmp(input, "SSH-", 4) ||
               !strncmp(input, "220 ", 4)) {
        p.is_http = 1;
    }
    return p;
}

static const char* ci_find_in(const char* hay, size_t hlen,
                              const char* needle, size_t nlen) {
    if (nlen == 0 || hlen < nlen) return NULL;
    for (size_t i = 0; i + nlen <= hlen; i++) {
        if (strncasecmp(hay + i, needle, nlen) == 0) return hay + i;
    }
    return NULL;
}

static int analyze(brain_t* b, const char* input, match_t* out) {
    int n = 0, total = 0;
    size_t ilen = strlen(input);
    if (ilen < 4) return 0;
    parsed_input_t pi = parse_input(input);

    for (uint32_t i = 0; i < b->count && n < MAX_MATCHES; i++) {
        record_t* r = &b->recs[i];
        size_t plen = strnlen(r->pattern, 126);
        if (plen < 4) continue;

        int ctx = (unsigned char)r->pattern[126];
        const char* p = NULL;
        if (ctx == 1) {
            if (!pi.is_http) continue;
            p = ci_find_in(pi.headers, pi.headers_len, r->pattern, plen);
        } else if (ctx == 2) {
            if (!pi.body) continue;
            p = ci_find_in(pi.body, pi.body_len, r->pattern, plen);
        } else {
            p = ci_find_in(input, ilen, r->pattern, plen);
        }
        if (!p) continue;

        int score = r->weight + r->learned + (int)(r->hit_count / 20);
        if (r->hit_count < 100) r->hit_count++;

        int dup = -1;
        for (int j = 0; j < n; j++)
            if (!strcmp(out[j].category, r->category) && !strcmp(out[j].name, r->name))
                { dup = j; break; }

        if (dup >= 0) out[dup].score += score;
        else {
            memset(&out[n], 0, sizeof(out[n]));
            strncpy(out[n].category, r->category, MAX_CAT - 1);
            strncpy(out[n].name, r->name, MAX_NAME - 1);
            strncpy(out[n].pattern, r->pattern, sizeof(out[n].pattern)-1);
            out[n].version[0]=0;
            grab_version(input, r->pattern, plen, out[n].version, sizeof(out[n].version));
            out[n].score = score;
            n++;
        }
        total += score;
    }
    for (int i = 0; i < n; i++)
        out[i].posterior = total > 0 ? (out[i].score * 100) / total : 0;
    refine(out, n, total);
    return n;
}



static void refine(match_t* m, int n, int total) {
    if (n <= 0) return;

    /* ---- LATERAL INHIBITION / SOFTMAX per category ----
       For each category, sharpest competitor wins.
       Others get exponentially decayed. */
    /* group records by category */
    char cats[64][MAX_CAT];
    int nc = 0;
    for (int i = 0; i < n; i++) {
        int found = -1;
        for (int c = 0; c < nc; c++)
            if (!strcmp(cats[c], m[i].category)) { found = c; break; }
        if (found < 0 && nc < 64) {
            strncpy(cats[nc], m[i].category, MAX_CAT-1);
            cats[nc][MAX_CAT-1] = 0;
            nc++;
        }
    }

    for (int c = 0; c < nc; c++) {
        /* find best in this category */
        int best = 0;
        for (int i = 0; i < n; i++) {
            if (strcmp(m[i].category, cats[c])) continue;
            if (m[i].score > best) best = m[i].score;
        }
        if (best <= 0) continue;

        /* sharper: score' = (s/best)^4 * 100, winner=100, loser drops steeply */
        long long total_scaled = 0;
        for (int i = 0; i < n; i++) {
            if (strcmp(m[i].category, cats[c])) continue;
            long long s = m[i].score;
            long long b = best;
            /* compute s^4 / best^3 as integer approx */
            long long ratio = (b > 0) ? (s * s / b) : 0;      /* s^2/b */
            ratio = (b > 0) ? (ratio * ratio / b) : 0;        /* (s^2/b)^2 / b = s^4/b^3 */
            if (ratio > 1000000) ratio = 1000000;
            /* bonus for having version */
            if (m[i].version[0] && ratio > 0) ratio = ratio * 3 / 2;
            m[i].score = (int)ratio;
            total_scaled += ratio;
        }
        /* posterior = share of category */
        for (int i = 0; i < n; i++) {
            if (strcmp(m[i].category, cats[c])) continue;
            if (total_scaled > 0) {
                m[i].posterior = (int)(((long long)m[i].score * 100) / total_scaled);
            } else {
                m[i].posterior = 0;
            }
        }
        /* TOP-1 WINNER: if two records in category within 20pp,
           zero the loser (lower posterior) */
        int best_p = -1, best_idx = -1;
            for (int i = 0; i < n; i++) {
            if (strcmp(m[i].category, cats[c])) continue;
            int vi = m[i].version[0] ? 1 : 0; (void)vi;
            if (m[i].posterior > best_p) {
                best_p = m[i].posterior; best_idx = i;
            } else if (m[i].posterior == best_p && best_idx >= 0 &&
                       m[i].version[0] && m[best_idx].version[0] &&
                       version_cmp(m[i].version, m[best_idx].version) > 0) {
                best_idx = i;
            }
        }
        /* ALWAYS top-1: zero all but winner in category
           tiebreak: if scores equal, pick highest version numerically */
        if (best_idx >= 0) {
            for (int i = 0; i < n; i++) {
                if (strcmp(m[i].category, cats[c])) continue;
                if (i == best_idx) continue;
                if (m[i].posterior == m[best_idx].posterior && m[i].version[0] && m[best_idx].version[0]) {
                    /* compare versions numerically */
                    double vi = atof(m[i].version);
                    double vb = atof(m[best_idx].version);
                    if (version_cmp(m[i].version, m[best_idx].version) > 0) { best_idx = i; continue; }
                }
                m[i].posterior = 0;
            }
            /* zero original winner if replaced */
            for (int i = 0; i < n; i++) {
                if (strcmp(m[i].category, cats[c])) continue;
                if (i != best_idx) m[i].posterior = 0;
            }
        }
    }
}


static const char* detect_file_type(const unsigned char* buf, size_t len) {
    if (len < 4) return NULL;
    if (buf[0] == 0x1f && buf[1] == 0x8b)                       return "gzip";
    if (buf[0] == 0x78 && (buf[1] == 0x01 || buf[1] == 0x9c || buf[1] == 0xda))
                                                                 return "zlib";
    if (len >= 4 && buf[0] == 0x28 && buf[1] == 0xb5 && buf[2] == 0x2f && buf[3] == 0xfd)
                                                                 return "zstd";
    if (len >= 3 && buf[0] == 'B' && buf[1] == 'Z' && buf[2] == 'h') return "bzip2";
    if (len >= 6 && buf[0] == 0x37 && buf[1] == 0x7a && buf[2] == 0xbc && buf[3] == 0xaf)
                                                                 return "xz";
    if (len >= 4 && buf[0] == 0x50 && buf[1] == 0x4b && buf[2] == 0x03 && buf[3] == 0x04)
                                                                 return "zip";
    if (len >= 4 && buf[0] == 0x89 && buf[1] == 'P' && buf[2] == 'N' && buf[3] == 'G')
                                                                 return "png";
    if (len >= 3 && buf[0] == 0xff && buf[1] == 0xd8 && buf[2] == 0xff) return "jpeg";
    if (len >= 4 && buf[0] == 'G' && buf[1] == 'I' && buf[2] == 'F' && buf[3] == '8')
                                                                 return "gif";
    if (len >= 4 && buf[0] == '%' && buf[1] == 'P' && buf[2] == 'D' && buf[3] == 'F')
                                                                 return "pdf";
    if (len >= 4 && buf[0] == 0x7f && buf[1] == 'E' && buf[2] == 'L' && buf[3] == 'F')
                                                                 return "elf";
    if (len >= 4 && buf[0] == 0xcf && buf[1] == 0xfa && buf[2] == 0xed && buf[3] == 0xfe)
                                                                 return "macho";
    if (len >= 4 && buf[0] == 0x4d && buf[1] == 0x5a)           return "pe_exe";
    if (len >= 4 && buf[0] == 'R' && buf[1] == 'a' && buf[2] == 'r' && buf[3] == '!')
                                                                 return "rar";
    if (len >= 4 && buf[0] == '7' && buf[1] == 'z' && buf[2] == 0xbc && buf[3] == 0xaf)
                                                                 return "7z";
    if (len >= 4 && buf[0] == 0x00 && buf[1] == 0x61 && buf[2] == 0x73 && buf[3] == 0x6d)
                                                                 return "wasm";
    return NULL;
}

/* decompress gzip into caller's buffer. returns bytes written or 0 on fail */
static size_t decompress_gzip(const unsigned char* in, size_t in_len,
                              unsigned char* out, size_t out_cap) {
    z_stream s = {0};
    if (inflateInit2(&s, 16+MAX_WBITS) != Z_OK) return 0;
    s.next_in = (Bytef*)in;
    s.avail_in = in_len;
    s.next_out = out;
    s.avail_out = out_cap;
    int r = inflate(&s, Z_FINISH);
    size_t written = out_cap - s.avail_out;
    inflateEnd(&s);
    if (r != Z_STREAM_END && r != Z_OK) return 0;
    return written;
}

static void print_results(match_t* m, int n, int verbose, int color) {
    const char* GG = color ? G : "";
    const char* CC = color ? C : "";
    const char* RR = color ? R : "";
    const char* YY = color ? Y : "";
    const char* SS = color ? RS : "";
    const char* BB = color ? B : "";

    if (n == 0) {
        printf("%sNo signature matched%s\n", RR, SS);
        printf("%s(raw input shown; brain has no pattern for this response)%s\n", YY, SS);
        return;
    }

    /* CVEs first */
    int has_cve = 0;
    for (int i = 0; i < n; i++) if (!strcmp(m[i].category, "cve")) { has_cve = 1; break; }
    if (has_cve) {
        printf("\n%s%sCVEs DETECTED%s\n", BB, RR, SS);
        for (int i = 0; i < n; i++) {
            if (strcmp(m[i].category, "cve")) continue;
            if (!verbose && m[i].posterior < 30 && n > 1) continue;
            printf("  %s%s%s", RR, m[i].name, SS);
            if (m[i].version[0]) printf(" %s%s%s", CC, m[i].version, SS);
            if (verbose) printf(" %s[%d%%]%s", YY, m[i].posterior, SS);
            printf("\n");
        }
    }

    /* Discover categories */
    char seen[64][MAX_CAT];
    int seen_n = 0;
    for (int i = 0; i < n; i++) {
        if (!strcmp(m[i].category, "cve")) continue;
        int already = 0;
        for (int s = 0; s < seen_n; s++)
            if (!strcmp(seen[s], m[i].category)) { already = 1; break; }
        if (already) continue;
        if (seen_n < 64) strncpy(seen[seen_n++], m[i].category, MAX_CAT - 1);
    }

    for (int s = 0; s < seen_n; s++) {
        const char* cat = seen[s];
        const char* label = cat;
        if      (!strcmp(cat, "os"))         label = "Operating System";
        else if (!strcmp(cat, "language"))   label = "Programming Language";
        else if (!strcmp(cat, "server"))     label = "Web Server";
        else if (!strcmp(cat, "cdn"))        label = "CDN";
        else if (!strcmp(cat, "waf"))        label = "WAF";
        else if (!strcmp(cat, "edge"))       label = "Edge / Proxy";
        else if (!strcmp(cat, "cms"))        label = "CMS";
        else if (!strcmp(cat, "framework"))  label = "Framework / SSO";
        else if (!strcmp(cat, "database"))   label = "Database";
        else if (!strcmp(cat, "services"))   label = "Running Services";
        else if (!strcmp(cat, "hardware"))   label = "Hardware Device";
        else if (!strcmp(cat, "tcp"))        label = "TCP Fingerprint";
        else if (!strcmp(cat, "tls"))        label = "TLS Fingerprint";
        else if (!strcmp(cat, "dns"))        label = "DNS Fingerprint";
        else if (!strcmp(cat, "smtp"))       label = "SMTP Fingerprint";
        else if (!strcmp(cat, "ssh"))        label = "SSH Fingerprint";

        printf("\n%s%s%s%s\n", BB, CC, label, SS);
        for (int i = 0; i < n; i++) {
            if (strcmp(m[i].category, cat)) continue;
            if (!verbose && m[i].posterior < 30 && n > 1) continue;
            printf("  %s%s%s", GG, m[i].name, SS);
            if (m[i].version[0]) printf(" %s%s%s", CC, m[i].version, SS);
            if (verbose) printf(" %s[%d%%]%s", YY, m[i].posterior, SS);
            printf("\n");
        }
    }
    printf("\n");
}

static void cmd_categories(brain_t* b, int color) {
    const char* BB = color ? B : "";
    const char* CC = color ? C : "";
    const char* GG = color ? G : "";
    const char* YY = color ? Y : "";
    const char* SS = color ? RS : "";

    printf("%s%sCategories in brain%s\n", BB, CC, SS);

    char cats[128][MAX_CAT];
    int counts[128];
    int nc = 0;
    for (uint32_t i = 0; i < b->count; i++) {
        int found = -1;
        for (int j = 0; j < nc; j++)
            if (!strcmp(cats[j], b->recs[i].category)) { found = j; break; }
        if (found < 0 && nc < 128) {
            strncpy(cats[nc], b->recs[i].category, MAX_CAT - 1);
            counts[nc] = 0;
            found = nc++;
        }
        if (found >= 0) counts[found]++;
    }

    for (int i = 0; i < nc; i++)
        for (int j = i + 1; j < nc; j++)
            if (strcmp(cats[i], cats[j]) > 0) {
                char tmp[MAX_CAT]; strcpy(tmp, cats[i]); strcpy(cats[i], cats[j]); strcpy(cats[j], tmp);
                int t = counts[i]; counts[i] = counts[j]; counts[j] = t;
            }

    for (int i = 0; i < nc; i++)
        printf("  %s%-20s%s %s%d records%s\n", GG, cats[i], SS, YY, counts[i], SS);

    printf("\n%sTotal:%s %s%d categories, %u records%s\n", BB, SS, GG, nc, b->count, SS);
}

static void cmd_debug(brain_t* b, const char* input, int color) {
    const char* BB = color ? B : "";
    const char* CC = color ? C : "";
    const char* YY = color ? Y : "";
    const char* GG = color ? G : "";
    const char* RR = color ? R : "";
    const char* SS = color ? RS : "";
    const char* DD = color ? D : "";

    printf("%s%sNFING DEBUG — full brain scan%s\n", BB, CC, SS);
    printf("%sBrain:%s %s%u records%s\n", BB, SS, GG, b->count, SS);
    printf("%sInput:%s %s%zu bytes%s\n\n", BB, SS, YY, strlen(input), SS);
    printf("%s%.300s%s\n\n", YY, input, SS);

    int hits = 0, miss = 0;
    printf("%s%-4s %-10s %-24s %-16s %s%s\n", BB, "", "CATEGORY", "PATTERN", "NAME", "VERSION", SS);

    for (uint32_t i = 0; i < b->count; i++) {
        record_t* r = &b->recs[i];
        size_t plen = strnlen(r->pattern, 128);
        if (plen < 4) continue;   /* skip too-short patterns → false positives */
        int hit = ci_find(input, r->pattern, plen);
        if (!hit) { miss++; continue; }
        hits++;

        char ver[32] = {0};
        grab_version(input, r->pattern, plen, ver, sizeof(ver));

        printf("  %sHIT %s [%-10s] %s%-24s%s %s%-16s%s %s%s%s  base=%d learned=%+d hits=%u\n",
               GG, SS,
               r->category,
               RR, r->pattern, SS,
               GG, r->name, SS,
               ver[0] ? CC : DD, ver[0] ? ver : "-", SS,
               r->weight, r->learned, r->hit_count);
    }

    printf("\n%sTotal:%s %s%d hits%s  %s%d misses%s  %s%u records%s\n",
           BB, SS, GG, hits, SS, DD, miss, SS, BB, b->count, SS);
}

static void scan_raw_tls(const char* input, int color) {
    const char* BB = color ? B : "";
    const char* CC = color ? C : "";
    const char* GG = color ? G : "";
    const char* SS = color ? RS : "";
    int printed = 0;

    const char* p = input;
    while ((p = ci_find_ptr(p, "cipher:", 7))) {
        p += 7;
        while (*p == 32 || *p == 9) p++;
        const char* e = p;
        while (*e && *e != 10 && *e != 32 && *e != 44 && *e != 59 && (e - p) < 56) e++;
        while (e > p && (e[-1] == 32 || e[-1] == 13)) e--;
        if (e > p) {
            if (!printed) { printf("\n%s%sCipher Suites (raw)%s\n", BB, CC, SS); printed = 1; }
            printf("  %s%.*s%s\n", GG, (int)(e - p), p, SS);
        }
    }
    p = input;
    while ((p = ci_find_ptr(p, "ja3:", 4))) {
        p += 4;
        while (*p == 32) p++;
        const char* e = p;
        while (*e && *e != 10 && *e != 32 && *e != 59 && (e - p) < 40) e++;
        if (e - p >= 16) {
            if (!printed) { printf("\n%s%sTLS (raw)%s\n", BB, CC, SS); printed = 1; }
            printf("  %sja3=%.*s%s\n", GG, (int)(e - p), p, SS);
        }
    }
}

static void cmd_help(int color) {
    const char* BB = color ? B : "";
    const char* CC = color ? C : "";
    const char* GG = color ? G : "";
    const char* SS = color ? RS : "";
    printf("%s%sNFING v6.0 — Bayesian Fingerprinter%s\n\n", BB, CC, SS);
    printf("%sCommands:%s\n", BB, SS);
    printf("  nfing detect <input> [-v]                          Analyze\n");
    printf("  nfing debug <input>                                Show all matches\n");
    printf("  nfing list [filter]                                List brain records\n");
    printf("  nfing categories                                   List all categories\n");
    printf("  nfing train <pattern> <category> <name> [delta]    Add to brain\n");
    printf("  nfing reset                                        Wipe brain\n");
    printf("  nfing --version                                    Show version\n\n");
    printf("%sFlags:%s\n", BB, SS);
    printf("  -v, --verbose    Show Bayesian posterior %%\n");
    printf("  --no-color       Plain output\n\n");
    printf("%sEverything lives in ./brain_memory.bin%s\n", GG, SS);
}

/* ===== Main ===== */
int main(int argc, char** argv) {
    if (argc < 2) { cmd_help(1); return 1; }

    int verbose = 0, color = 1;
    const char* cmd = NULL;
    const char* arg = NULL;
    char* extra[8]; int extra_n = 0;

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-v") || !strcmp(argv[i], "--verbose")) verbose = 1;
        else if (!strcmp(argv[i], "--no-color")) color = 0;
        else if (!cmd) cmd = argv[i];
        else if (!arg) arg = argv[i];
        else if (extra_n < 8) extra[extra_n++] = argv[i];
    }

    if (!strcmp(cmd, "--help") || !strcmp(cmd, "-h")) { cmd_help(color); return 0; }

    const char* home = getenv("HOME");
    char bp[MAX_PATH];
    snprintf(bp, sizeof(bp), "%s", "./brain_memory.bin");
    mkdir("/data/data/com.termux/files/home/.nfing", 0755);
    mkdir(home, 0755);
    char dir[MAX_PATH];
    snprintf(dir, sizeof(dir), "%s/.nfing", home);
    mkdir(dir, 0755);

    brain_t b = {0};
    brain_load(&b, bp);

    if (!strcmp(cmd, "--version")) {
        printf("nfing 5.0 (%u records)\n", b.count);
        return 0;
    }
    if (!strcmp(cmd, "categories")) { cmd_categories(&b, color); return 0; }
    if (!strcmp(cmd, "list")) {
        printf("%s=== BRAIN (%u records) ===%s\n", color ? B : "", b.count, color ? RS : "");
        for (uint32_t i = 0; i < b.count; i++) {
            record_t* r = &b.recs[i];
            if (arg && !ci_find(r->pattern, arg, strlen(arg)) && !ci_find(r->name, arg, strlen(arg))) continue;
            printf("  [%-10s] %-25s -> %-25s base=%d learned=%+d hits=%u\n",
                   r->category, r->pattern, r->name, r->weight, r->learned, r->hit_count);
        }
        return 0;
    }
    if (!strcmp(cmd, "reset")) {
        FILE* f = fopen(bp, "wb");
        if (f) { fwrite(MAGIC, 1, 4, f); uint32_t z = 0; fwrite(&z, 4, 1, f); fclose(f); }
        printf("%sBrain wiped%s\n", color ? G : "", color ? RS : "");
        return 0;
    }
    if (!strcmp(cmd, "train")) {
        char* targs[8]; int tn = 0;
        if (arg) targs[tn++] = (char*)arg;
        for (int i = 0; i < extra_n; i++) targs[tn++] = extra[i];
        if (tn < 3) {
            printf("Usage: nfing train <pattern> <category> <name> [delta]\n");
            return 1;
        }
        int delta = tn >= 4 ? atoi(targs[3]) : 10;
        brain_add(&b, targs[0], targs[1], targs[2], delta);
        brain_save(&b, bp);
        printf("%sTrained%s %s%s%s -> %s%s:%s%s (delta=%+d)\n",
               color ? G : "", color ? RS : "",
               color ? Y : "", targs[0], color ? RS : "",
               color ? G : "", targs[1], targs[2], color ? RS : "",
               delta);
        printf("%sBrain:%s %u records\n", color ? B : "", color ? RS : "", b.count);
        return 0;

    }
    if (!strcmp(cmd, "train_ctx") && arg) {
        /* self-contained: parse argv[2..] as pattern, category, name, [delta], [ctx] */
        const char* a1 = argv[2];
        const char* a2 = argv[3];
        const char* a3 = argv[4];
        if (!a1 || !a2 || !a3) { fprintf(stderr, "usage: nfing train_ctx <pat> <cat> <name> [delta] [ctx]\n"); return 1; }
        int delta = argv[5] ? atoi(argv[5]) : 10;
        int ctx   = argv[6] ? atoi(argv[6]) : 0;
        brain_add(&b, a1, a2, a3, delta);
        for (uint32_t ii = 0; ii < b.count; ii++) {
            if (!strcasecmp(b.recs[ii].pattern, a1) &&
                !strcasecmp(b.recs[ii].category, a2) &&
                !strcasecmp(b.recs[ii].name, a3)) {
                b.recs[ii].pattern[126] = (char)ctx;
                break;
            }
        }
        brain_save(&b, bp);
        printf("%sTrained%s %s%s%s -> %s%s:%s%s ctx=%d delta=%+d\n",
               color ? G : "", color ? RS : "",
               color ? Y : "", a1, color ? RS : "",
               color ? G : "", a2, a3, color ? RS : "",
               ctx, delta);
        printf("%sBrain:%s %u records\n", color ? B : "", color ? RS : "", b.count);
        return 0;
    }

    if (!strcmp(cmd, "debug") && arg) { cmd_debug(&b, arg, color); return 0; }
    if (!strcmp(cmd, "detect") && arg && !strcmp(arg, "--file") && argv[3]) {
        FILE* ff = fopen(argv[3], "rb");
        if (!ff) { fprintf(stderr, "cannot open %s\n", argv[3]); return 1; }
        fseek(ff, 0, SEEK_END);
        long sz = ftell(ff);
        fseek(ff, 0, SEEK_SET);
        char* fb = malloc(sz + 1);
        if (!fb) { fclose(ff); return 1; }
        fread(fb, 1, sz, ff);
        fb[sz] = 0;
        fclose(ff);
        const char* ftype = detect_file_type((const unsigned char*)fb, sz);
        if (ftype) {
            printf("[file type: %s]\n", ftype);
            if (!strcmp(ftype, "gzip")) {
                char* db = malloc(65536);
                size_t got = decompress_gzip((unsigned char*)fb, sz, (unsigned char*)db, 65535);
                if (got > 0) {
                    db[got] = 0;
                    printf("[decompressed: %zu bytes]\n\n", got);
                    free(fb); fb = db;
                } else { free(db); }
            }
        }
        match_t m[MAX_MATCHES];
        int n = analyze(&b, fb, m);
        print_results(m, n, verbose, color);
        scan_raw_tls(fb, color);
        free(fb);
        return 0;
    }
    if (!strcmp(cmd, "detect") && arg) {
        match_t m[MAX_MATCHES];
        char decomp_buf[65536];
        const unsigned char* probe = (const unsigned char*)arg;
        const char* ftype = detect_file_type(probe, strlen(arg));
        if (ftype) {
            printf("[file type: %s]\n", ftype);
            if (!strcmp(ftype, "gzip")) {
                size_t got = decompress_gzip(probe, strlen(arg), (unsigned char*)decomp_buf, sizeof(decomp_buf)-1);
                if (got > 0) {
                    decomp_buf[got] = 0;
                    printf("[decompressed: %zu bytes]\n\n", got);
                    arg = decomp_buf;
                }
            }
        }
        int n = analyze(&b, arg, m);
        print_results(m, n, verbose, color);
            scan_raw_tls(arg, color);
        return 0;
    }
    if (arg) {
        match_t m[MAX_MATCHES];
        int n = analyze(&b, arg, m);
        print_results(m, n, verbose, color);
        scan_raw_tls(arg, color);
        return 0;
    }
    cmd_help(color);
    return 0;
}
