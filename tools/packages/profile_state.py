"""The player's profile, which the game's servers keep and no save does (the game's UniversalProfileState).

The game reports what is new, over and over until the server answers with all it has. Every part has its own two
messages (field layouts from main 1.0.20's readers and writers):

  part                            game -> server                               server -> game
  icon and banner in use          0x1F8218A3 {u64 time, banner, icon, 3 u64}   0xB1C1C510 {banner, icon, 2 u64}
  seconds played, mode by mode    0x0A9910AE {u64 time, 10 numbers}            0x47C9BAFB {u64 time, 10 numbers}
  help screens seen               0x85A2FDF8 {u64 time, list of {name, u64}}   0x51E6E885 {list of names}
  "new" markers seen              0x35EBC378 {u64 time, list of {name, u64}}   0x6A669E05 {list of names}
  gameplay XP, every mode         0xCB3895AE {list of {u32 kind, u64 time,     0x761093DB {u32 XP, 5 u32 of the old
                                  u8 difficulty, 5 u8}, 2 u64, string}         levels, bool counted, u64 daily cap}
  games until the next package    0x0AD404ED {u32, u64 flags, u8 counter}      0xAFE1519A (the same)

The XP also moves Diamond Dynasty's XP Reward Path on, whichever mode it comes from. The game stops counting at 999
grants that no server has counted. The last one is Road to the Show's "Next Standard Package in N games": the game
counts it after each counted game, and only the server's message sets it back after a login. Without it the counter
restarts at 0 on every boot and the 10-game pack never comes. The rest feeds the menus' top bar and My Profile
(universal_profile.view).
"""
import struct
import time
import xml.etree.ElementTree as ET

import dd_gameplay_xp
import ddbridge
import login
from codec import Reader, Writer
from core import handles, log
from handlers import service

MSG_HELLO = 0x11EC81FA         # {account session}: the game's profile code is ready
MSG_STATE_UP, MSG_STATE_DOWN = 0x0AD404ED, 0xAFE1519A
MSG_LOOKS_UP, MSG_LOOKS_DOWN = 0x1F8218A3, 0xB1C1C510
MSG_PLAYED_UP, MSG_PLAYED_DOWN = 0x0A9910AE, 0x47C9BAFB
MSG_XP_UP, MSG_XP_DOWN = 0xCB3895AE, 0x761093DB
SEEN = {0x85A2FDF8: ('help', 0x51E6E885), 0x35EBC378: ('markers', 0x6A669E05)}
# The modes play time is counted in, in the messages' order: the attributes of universal_profile.view.
MODES = ('league', 'dd', 'playnow', 'playoff', 'franchise', 'season', 'showlive', 'rtts', 'cow', 'hrd')
# From 20 minutes of play on the game sets a marker that asks the publisher's website for a survey. They count as seen.
SURVEYS = tuple(f'Trigger{minutes}MinuteSurvey' for minutes in (20, 45, 60, 90, 120))
DEFAULT_LOOKS = {'icon': 'icon_theshow_logo', 'banner': 'profilebanner_theshow_logo'}     # the game's own


def kept(conn):
    return conn.server.state.d.setdefault('profile', {})


@handles(MSG_STATE_UP)
def state_up(conn, body):
    if len(body) < 13:
        log(f'{conn.tag()} profile state: short body {body.hex()}')
        return
    a, flags, counter = struct.unpack_from('<IQB', body, 0)
    st = conn.server.state
    st.d['profile_state'] = body[:13].hex()
    st.save()
    log(f'{conn.tag()} profile state saved: standard-package counter {counter} ({a:#x}, flags {flags:#x})')


def on_service_connect(conn):
    """Give the client its saved counter back once the service connection is up."""
    saved = conn.server.state.d.get('profile_state')
    if saved:
        body = bytes.fromhex(saved)
        conn.send(MSG_STATE_DOWN, body, note=f'standard-package counter {body[12]}')


@handles(MSG_HELLO)
def hello(conn, body):
    """Everything kept so far, but nothing about a part the game never reported."""
    if any(kept(conn).get(part) for part in DEFAULT_LOOKS):
        send_looks(conn)
    if kept(conn).get('played'):
        send_played(conn)
    if kept(conn).get('xp'):
        send_xp(conn)
    send_seen(conn, *SEEN[0x35EBC378])
    if kept(conn).get('help'):
        send_seen(conn, *SEEN[0x85A2FDF8])


def send_looks(conn):
    banner, icon = (kept(conn).get(part, '') for part in ('banner', 'icon'))
    conn.send(MSG_LOOKS_DOWN, Writer().string(banner).string(icon).u64(0).u64(0).bytes(),
              note=f'icon {icon or "not picked"}, banner {banner or "not picked"}')


@handles(MSG_LOOKS_UP)
def looks_up(conn, body):
    """An icon or a banner was equipped: its item's texture_name. The other one comes empty."""
    fields = Reader(body)
    fields.u64()
    picked = {'banner': fields.string(), 'icon': fields.string()}
    kept(conn).update({part: name for part, name in picked.items() if name})
    conn.server.state.save()
    send_looks(conn)


def send_played(conn):
    played = kept(conn)['played']
    message = Writer().u64(int(time.time())).vector(played, Writer.u32).bytes()
    conn.send(MSG_PLAYED_DOWN, message, note=f'{sum(played) // 60} minutes played')


@handles(MSG_PLAYED_UP)
def played_up(conn, body):
    fields = Reader(body)
    fields.u64()
    more = fields.vector(Reader.i32)
    if len(more) != len(MODES):
        log(f'{conn.tag()} play time: {len(more)} modes, not {len(MODES)}')
        return
    so_far = kept(conn).get('played') or [0] * len(MODES)
    kept(conn)['played'] = [had + max(0, new) for had, new in zip(so_far, more)]
    conn.server.state.save()
    send_played(conn)


def send_xp(conn, counted=False):
    """The game shows after a game what its XP has grown by since the start of that game."""
    message = Writer().u32(kept(conn)['xp'])
    for _ in range(5):
        message.u32(0)
    conn.send(MSG_XP_DOWN, message.bool(counted).u64(0).bytes(), note=f'{kept(conn)["xp"]} XP')


@handles(MSG_XP_UP)
def xp_up(conn, body):
    """What was done since the last time, half-inning by half-inning. The game keeps its list until it is counted."""
    grants = Reader(body).vector(lambda reader: struct.unpack('<iQB5x', reader.raw(18)))
    more = sum(dd_gameplay_xp.points(kind, difficulty) for kind, _, difficulty in grants)
    kept(conn)['xp'] = max(0, kept(conn).get('xp', 0) + more)
    conn.server.state.save()
    ddbridge.gameplay_xp(more)
    send_xp(conn, counted=True)


def send_seen(conn, part, answer):
    names = [*kept(conn).get(part, ()), *(SURVEYS if part == 'markers' else ())]
    conn.send(answer, Writer().vector(names, Writer.string).bytes(), note=f'{len(names)} {part} seen')


@handles(*SEEN)
def seen_up(conn, body):
    part, answer = SEEN[conn.ctx['_mid']]
    fields = Reader(body)
    fields.u64()
    names = [name for name, _ in fields.vector(lambda reader: (reader.string(), reader.u64()))]
    kept(conn)[part] = list(dict.fromkeys((*kept(conn).get(part, ()), *(set(names) - set(SURVEYS)))))
    conn.server.state.save()
    send_seen(conn, part, answer)


def looks(conn):
    """{'icon', 'banner'}: the pictures in use."""
    return {part: kept(conn).get(part) or default for part, default in DEFAULT_LOOKS.items()}


@service('mlb_game.create')
def game_over(conn, params):
    """A finished game's report. Diamond Dynasty reads its own (ddbridge.route); here it only counts as played."""
    kept(conn)['games'] = kept(conn).get('games', 0) + 1
    conn.server.state.save()
    return ''


@service('universal_profile.view')
def view(conn, params):
    """My Profile: the name, icon and banner, the time played and, as Online Stats, the Diamond Dynasty games."""
    root = ET.Element('response')
    ET.SubElement(root, 'universal_profile', username=login.ACCOUNT.username, **{
        f'{mode}_time': str(seconds) for mode, seconds in zip(MODES, kept(conn).get('played', ()))})
    ET.SubElement(root, 'player_stats', games_played=str(kept(conn).get('games', 0)))
    using = looks(conn)
    ET.SubElement(root, 'vanity', icon_equipped=using['icon'], nameplate_equipped=using['banner'])
    ddbridge.add_years(root)
    return ''.join(ET.tostring(child, encoding='unicode') for child in root)
