import errno
import socket
import ssl

ERRNO_MAP = {
    errno.ECONNREFUSED:  "connection refused (port closed or filtered)",
    errno.ECONNRESET:    "connection reset by peer",
    errno.ETIMEDOUT:     "connection timed out",
    errno.ENETUNREACH:   "network unreachable (no route on this interface)",
    errno.EHOSTUNREACH:  "host unreachable",
    errno.EHOSTDOWN:     "host down",
    errno.ENETDOWN:      "network down",
    errno.EADDRINUSE:    "address already in use",
    errno.EADDRNOTAVAIL: "address not available",
    errno.EACCES:        "permission denied",
    errno.EPERM:         "operation not permitted",
    errno.EPIPE:         "broken pipe",
    errno.ENOENT:        "no such file or directory",
    errno.EISDIR:        "is a directory",
    errno.ENOTDIR:       "not a directory",
    errno.EIO:           "input/output error",
    errno.EINVAL:        "invalid argument",
    errno.ENOSPC:        "no space left on device",
    errno.EROFS:         "read-only filesystem",
}

GAI_MAP = {
    socket.EAI_NONAME:   "name not known to resolver",
    socket.EAI_AGAIN:    "temporary resolver failure, try again",
    socket.EAI_FAIL:     "permanent resolver failure",
    socket.EAI_NODATA:   "name exists but has no A or AAAA record",
    socket.EAI_FAMILY:   "address family not supported",
    socket.EAI_SOCKTYPE: "socket type not supported",
    socket.EAI_SERVICE:  "service not available for this socket type",
    socket.EAI_MEMORY:   "resolver out of memory",
    socket.EAI_OVERFLOW: "resolver buffer overflow",
    socket.EAI_SYSTEM:   "resolver system error, check errno",
    socket.EAI_BADFLAGS: "bad flags passed to resolver",
    socket.EAI_BADHINTS: "bad hints passed to resolver",
    socket.EAI_PROTOCOL: "resolver protocol error",
}

def explain(exc):
    if isinstance(exc, socket.gaierror):
        code = exc.args[0] if exc.args else None
        msg = GAI_MAP.get(code, exc.strerror if hasattr(exc, "strerror") else str(exc))
        return f"resolver: {msg} (EAI {code})"

    if isinstance(exc, ssl.SSLCertVerificationError):
        return f"cert verify failed: {exc.verify_message} (code {exc.verify_code})"

    if isinstance(exc, ssl.SSLError):
        reason = getattr(exc, "reason", None) or str(exc)
        return f"tls error: {reason}"

    if isinstance(exc, ssl.CertificateError):
        return f"certificate error: {exc}"

    if isinstance(exc, PermissionError):
        return f"permission denied: {exc.filename or 'n/a'}"

    if isinstance(exc, FileNotFoundError):
        return f"file not found: {exc.filename or 'n/a'}"

    if isinstance(exc, IsADirectoryError):
        return f"is a directory: {exc.filename or 'n/a'}"

    if isinstance(exc, TimeoutError):
        return "operation timed out"

    if isinstance(exc, ConnectionRefusedError):
        return "connection refused (port closed or filtered)"

    if isinstance(exc, ConnectionResetError):
        return "connection reset by peer"

    if isinstance(exc, BrokenPipeError):
        return "broken pipe"

    if isinstance(exc, ValueError):
        return f"bad value: {exc}"

    if isinstance(exc, KeyError):
        return f"missing key: {exc}"

    if isinstance(exc, TypeError):
        return f"type error: {exc}"

    if isinstance(exc, OSError):
        code = exc.errno
        if code is not None and code in ERRNO_MAP:
            return f"{ERRNO_MAP[code]} (errno {code})"
        if code is not None:
            return f"{exc.strerror or 'os error'} (errno {code})"
        return f"os error: {exc}"

    return f"{type(exc).__name__}: {exc}"
