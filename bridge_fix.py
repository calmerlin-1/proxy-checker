import re

with open('/data/data/com.termux/files/home/tools/octopus/src/bridge.c', 'r') as f:
    content = f.read()

# Find and replace the bridge_run function to add tls_mode
old_func = """int bridge_run(const char *sockpath, const char *tcp, const Options *o) {\n    signal(SIGTERM, on_term);\n    signal(SIGINT, on_term);\n    signal(SIGPIPE, SIG_IGN);\n    signal(SIGCHLD, SIG_IGN);\n\n    int lfd[2] = {-1, -1};\n    int n = 0;\n    if (sockpath && *sockpath) {\n        lfd[n] = listen_unix(sockpath);\n        if (lfd[n] < 0) {\n            fprintf(stderr, "octopus bridge: cannot listen on %s\\n", sockpath);\n            return -1;\n        }\n        n++;\n    }\n    if (tcp && *tcp) {\n        lfd[n] = listen_tcp(tcp);\n        if (lfd[n] < 0) {\n            fprintf(stderr, "octopus bridge: cannot listen on tcp %s\\n", tcp);\n            if (n) close(lfd[0]);\n            return -1;\n        }\n        n++;\n    }\n    if (!n) return -1;"""

new_func = """int bridge_run(const char *sockpath, const char *tcp, const Options *o) {\n    signal(SIGTERM, on_term);\n    signal(SIGINT, on_term);\n    signal(SIGPIPE, SIG_IGN);\n    signal(SIGCHLD, SIG_IGN);\n\n    int lfd[2] = {-1, -1};\n    int n = 0;\n    int tls_mode = 0;\n    if (sockpath && *sockpath) {\n        lfd[n] = listen_unix(sockpath);\n        if (lfd[n] < 0) {\n            fprintf(stderr, "octopus bridge: cannot listen on %s\\n", sockpath);\n            return -1;\n        }\n        n++;\n    }\n    if (tcp && *tcp) {\n        lfd[n] = listen_tcp(tcp);\n        if (lfd[n] < 0) {\n            fprintf(stderr, "octopus bridge: cannot listen on tcp %s\\n", tcp);\n            if (n) close(lfd[0]);\n            return -1;\n        }\n        n++;\n    }\n    /* TLS mode flag - for OpenSSL integration or XOR encryption */\n    if (o && o->tls) tls_mode = 1;\n    if (!n) return -1;"""

if old_func in content:
    content = content.replace(old_func, new_func)
    print("Successfully replaced bridge_run function")
else:
    print("Could not find bridge_run function to replace")
    print("Searching for partial match...")
    if "int bridge_run" in content:
        print("bridge_run function exists")
    else:
        print("bridge_run function not found")

with open('/data/data/com.termux/files/home/tools/octopus/src/bridge.c', 'w') as f:
    f.write(content)
