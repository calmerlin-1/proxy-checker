import sys
import os
import time
from colorama import Fore, Style

_IMPORT_TIMES = {}

def enable_import_trace(trace_start):
    def _trace(frame, event, arg):
        if event == "import":
            name, filename = arg[0], arg[1]
            t = (time.perf_counter() - trace_start) * 1000
            _IMPORT_TIMES[name] = t
            if filename is None:
                print(f"{Fore.MAGENTA + Style.BRIGHT}[builtin]{Style.RESET_ALL} {Fore.WHITE + Style.BRIGHT}{name}{Style.RESET_ALL}")
            elif filename == "frozen":
                pass
            else:
                print(f"{Fore.CYAN + Style.BRIGHT}[import]{Style.RESET_ALL} {Fore.WHITE + Style.BRIGHT}{name:<40}{Style.RESET_ALL} {Fore.YELLOW + Style.BRIGHT}{t:>8.3f} ms{Style.RESET_ALL}")
                if filename.endswith(".py"):
                    print(f"{Fore.GREEN + Style.BRIGHT}[  file]{Style.RESET_ALL} {Fore.WHITE + Style.BRIGHT}{filename}{Style.RESET_ALL}")
        return _trace
    sys.settrace(_trace)

def enable_python_trace(project_dir):
    import linecache
    import dis
    _LINE_F = Fore.CYAN + Style.BRIGHT
    _LINE_V = Fore.WHITE + Style.BRIGHT
    _OP_F = Fore.MAGENTA + Style.BRIGHT
    _OP_V = Fore.WHITE + Style.BRIGHT
    _last = [None]
    project_dir = os.path.abspath(project_dir)

    def _trace(frame, event, arg):
        fname = frame.f_code.co_filename
        if not fname.startswith(project_dir):
            return None
        if event == "call":
            frame.f_trace_opcodes = True
            frame.f_trace_lines = True
            return _trace
        if event == "line":
            lineno = frame.f_lineno
            if lineno != _last[0]:
                _last[0] = lineno
                try:
                    src = linecache.getline(fname, lineno).rstrip()
                except Exception:
                    src = ""
                print(f"{_LINE_F}[line]  {Style.RESET_ALL}{_LINE_V}{os.path.basename(fname)}:{lineno:<4}{Style.RESET_ALL} {_LINE_V}{src}{Style.RESET_ALL}")
        elif event == "opcode":
            op = frame.f_code.co_code[frame.f_lasti]
            try:
                opname = dis.opname[op]
            except Exception:
                opname = f"OP_{op}"
            arg = ""
            if op >= dis.HAVE_ARGUMENT:
                arg = frame.f_code.co_code[frame.f_lasti + 1]
            print(f"{_OP_F}[opcode]{Style.RESET_ALL} {_OP_V}{os.path.basename(fname)}:{frame.f_lineno:<4}{Style.RESET_ALL} {_OP_V}{opname:<18} {arg}{Style.RESET_ALL}")
        return _trace
    sys.settrace(_trace)
