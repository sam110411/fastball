"""Shared pieces of the stand-in server: the log, the message-handler registry (one copy for every module) and the
game's settings file."""
import re
import threading
import time

LOCK = threading.Lock()
LOGF = None                 # the log file (server.main opens it); without one, lines go to stderr
HANDLERS = {}               # msg id -> fn(conn, body)


def log(msg):
    """One line for the log. Never standard output: the runtime reads the server's "ready" line there."""
    line = f'{time.strftime("%H:%M:%S")} {msg}'
    with LOCK:
        if LOGF:
            LOGF.write(line + '\n')
            LOGF.flush()
        else:
            import sys
            print(line, file=sys.stderr, flush=True)


def handles(*ids):
    def deco(fn):
        for i in ids:
            HANDLERS[i] = fn
        return fn
    return deco


def read_cfg(data):
    """<install>\\mlb.cfg (data is <install>\\profile\\offline-packages) as {key: value}: one KEY=VALUE a line, # or ;
    starts a comment, MLB_X, TOTK_X and X are the same key (runtime/mlb/cfg.c)."""
    try:
        lines = (data.parent.parent / 'mlb.cfg').read_text(encoding='utf-8-sig', errors='replace').splitlines()
    except OSError:
        return {}
    out = {}
    for line in lines:
        key, found, value = re.split('[#;]', line, maxsplit=1)[0].partition('=')
        if found:
            out[re.sub('^(MLB|TOTK)_', '', key.strip().upper())] = value.strip()
    return out
