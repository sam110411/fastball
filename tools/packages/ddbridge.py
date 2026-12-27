"""Diamond Dynasty on the local server: show26-pc's Diamond Dynasty service, behind Fastball's Switch login.

The game's Diamond Dynasty requests reach the same service connection as Road to the Show's Packages (handlers.py).
This module answers them with show26-pc's DiamondDynasty (dd.py and the dd_*.py modules, ChronoRixun/show26-pc, MIT),
which keeps the player's team, cards, Stubs and progress in <data>/dd-state.json. Its cards and CPU teams come from the
install's own FRONTEND/STATS roster files (PLAYERS_LIVE.BIN, ROSTERS_LIVE.BIN).

Ten service names are asked by both modes. route() decides which side answers them (see MERGED below).

Settings: mlb.cfg's MLB_DIAMOND_DYNASTY and MLB_DD_* keys (cfg_settings; the setup and the in-game menu write them)
win; then <data>/dd-settings.json (all optional):
  {"enabled": false}          true: Diamond Dynasty (MLB_DIAMOND_DYNASTY=1); false: the plain packages server
  {"roster_seed": true}       the install's rosters are put where the game keeps downloaded ones (see seed_rosters),
                              so it has them without downloading
  {"roster_download": false}  true: the rosters are offered for download (see roster_reply). The game's download
                              needs nn::socket calls Fastball 0.2.1 does not serve (SocketExempt): it closes the game
  {"roster_url": "http"}      where the game is told to download them: "http" (plain HTTP on this PC, the default),
                              "https" (The Show's name on the game's port, TLS), or a base URL
  {"max_stubs": false}        true (or a number): the wallet always shows that many Stubs (true: 9,999,999); buying
                              still works and never lowers it
  {"unlock_all_cards": false} true: every card can go in the squad without owning it (show26-pc's option)
  {"unlock_all_stadiums": true} every stadium can be picked for Diamond Dynasty games; false: those that packs and
                              rewards gave
  {"card_list": true}         false: leave out the publisher's card list (fetch-cards.bat): Live cards only
  {"card_art": true}          false: no card pictures put into the game's cache or listed at login
  {"card_animations": false} true: publisher cards keep their animation number; without the animation's own
                              art the game shows those cards zoomed and shifted
  {"short_quest_games": false} true: Diamond Quest stadium games last one inning (for testing)
  {"player_equipment": false} true: the disc's Live cards play as the roster players, with their own bat, gloves, shoes
  {"fast_play": true}        false: Diamond Dynasty games with the full Broadcast presentation
  {"home_tiles": true}        false: show26-pc's shop tiles (Turkey Bundle, bat skins) are left off the Home page
  {"trace": false}            true (MLB_DD_TRACE=1): every request's fields and reply go to <data>/dd-trace/ (for
                              working out what a Switch screen asks for)
"""
import hashlib
import io
import json
import re
import struct
import threading
import time
import xml.etree.ElementTree as ET
import zipfile

import login
from core import log, read_cfg

DD = None                   # dd.DiamondDynasty once init() loaded it
SETTINGS = {}
ROMFS = None                # the install's romfs (dd_cosmetics reads the equipment and unlockables from it)
LOCK = threading.Lock()     # one DiamondDynasty, many connections: one request at a time
TRACE = None                # <data>/dd-trace when tracing is on
TRACE_N = [0]
REPORTS = None              # folder for the game reports finished CPU games upload
ROSTER_FILES = {
    'LIVE_ROSTERS': ('roster_LIVE.dat', ('PLAYERS_LIVE.BIN', 'ROSTERS_LIVE.BIN', 'STATS_LIVE.BIN')),
    'DEFAULT_ROSTERS': ('roster.dat', ('PLAYERS.BIN', 'ROSTERS.BIN', 'STATS.BIN')),
}
ROSTERS = {}                # kind -> zip bytes, when roster_download is on

# Request names whose fields this log keeps (show26-pc's olserver logs the same ones), to follow a session in the log.
LOGGED = ('team_id', 'arena_team_id', 'squad_type', 'item_id', 'slot_from', 'slot_to', 'type', 'slot', 'game_type',
          'game_id', 'game_uuid', 'sub_mode', 'innings', 'difficulty', 'mission_id', 'moment_id', 'program_id',
          'collection_id', 'mission_group_id', 'run_id', 'raid_id', 'node_index', 'coachs_run_id', 'view_mode',
          'content_update_type')


def envelope(inner='<response/>', status=0, message='OK'):
    """The whole reply document, as show26-pc sends it: <result><status/>...<response/></result>."""
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<result><status><id>%d</id><message>%s</message></status>'
            '%s</result>\n' % (status, message, inner))


def error(message):
    return envelope(status=1, message=message)


# ---- start ------------------------------------------------------------------------------------------------------------

def init(romfs, data, until=None):
    """Load Diamond Dynasty from the install's roster files. Anything wrong: logged, and the server runs without it.
    `until`: the time.monotonic() after which card pictures are left for the next start."""
    global DD, SETTINGS, REPORTS, TRACE, ROMFS
    DD = None
    ROMFS = romfs
    TRACE = None
    ROSTERS.clear()
    path = data / 'dd-settings.json'
    try:
        SETTINGS = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
        if not isinstance(SETTINGS, dict):
            raise ValueError('not a JSON object')
    except (OSError, ValueError) as e:
        log(f'diamond dynasty: {path.name} not read ({e}); defaults used')
        SETTINGS = {}
    from_cfg = cfg_settings(data)
    SETTINGS.update(from_cfg)
    if from_cfg:    # what the menu shows for a key mlb.cfg doesn't set yet: its default (cfg.c's table)
        for key, default in CFG_DEFAULTS.items():
            SETTINGS.setdefault(key, default)
    log(f'diamond dynasty: settings {json.dumps(SETTINGS, sort_keys=True)}' if SETTINGS else
        'diamond dynasty: settings: none set, defaults used')
    # Fixed for release (no longer settings): card list and pictures whenever fetch-cards.bat has fetched them,
    # no card animations, no roster-player test, shop tiles on, rosters seeded and never downloaded.
    SETTINGS.update(card_animations=False, player_equipment=False, card_list=True, card_art=True, home_tiles=True,
                    roster_seed=True, roster_download=False)
    SETTINGS.pop('fast_play', None)
    if not SETTINGS.get('enabled', False):
        log('diamond dynasty: off (MLB_DIAMOND_DYNASTY in mlb.cfg)')
        return None
    try:
        import dd_cosmetics
        dd_cosmetics.install_catalog(romfs, log)
    except Exception as e:  # noqa: BLE001 (equipment is extra: never stop Diamond Dynasty over it)
        log(f'diamond dynasty: equipment catalog not changed ({e})')
    stats = romfs / 'FRONTEND' / 'STATS'
    REPORTS = data / 'dd-game-reports'
    if SETTINGS.get('trace', False):
        TRACE = data / 'dd-trace' / time.strftime('%Y%m%d-%H%M%S')
        TRACE_N[0] = 0
        log(f'diamond dynasty: tracing requests and replies to {TRACE}')
    try:
        import dd
        dd.CARD_ANIMATIONS = SETTINGS.get('card_animations', False) is True
        dd.PLAYER_EQUIPMENT[0] = SETTINGS.get('player_equipment', False) is True
        import dd_quest
        dd_quest.SHORT_STADIUM_GAMES = SETTINGS.get('short_quest_games', False) is True
        if dd.CARD_ANIMATIONS:
            log('diamond dynasty: card animations on (dd-settings.json card_animations): animated cards show zoomed')
        players = dd.load_players(stats)
        identities = dd.load_players(stats, include_non_mlb=True)
        records = dd.load_card_records() if SETTINGS.get('card_list', True) else []   # fetch-cards.bat
        unlock = SETTINGS.get('unlock_all_cards')
        DD = dd.DiamondDynasty(data / 'dd-state.json',
                               dd.load_catalogue(stats, players=players, records=records),
                               dd.load_clubs(stats, players),
                               unlock_setting=data / 'unlock-all-cards.json',
                               unlock_all_cards=None if unlock is None else bool(unlock))
        DD.romfs = romfs
        logos_ready(put_back=True)
        set_max_stubs(SETTINGS.get('max_stubs'))
        art = load_card_art(records, identities, data.parent / 'cache' / '0', until)
        if art is not None:
            roster_art = live_card_art(art)
            DD.bind_card_art(art.bindings, roster_art)
            DD.bind_reward_metadata(records, identities.values(), roster_art, art.display_bindings,
                                    mounted_art=art.mounted_rewards)
        else:
            DD.bind_reward_metadata(records, identities.values(), {}, {})
        dd.dd_affinity.adopt(DD)
        imported = sum(card.imported is not None for card in DD.cards.values())
        if records:
            log(f'diamond dynasty: card list: {imported} of {len(records)} cards on the install\'s roster')
        log(f'diamond dynasty: {len(DD.cards)} cards from {stats}, {len(DD.clubs)} CPU clubs, '
            f'team {"made" if DD.has_team else "not made yet"}')
        if SETTINGS.get('roster_seed', True) or SETTINGS.get('roster_download', False):
            for kind in ROSTER_FILES:
                ROSTERS[kind] = roster_zip(stats, kind)
        if SETTINGS.get('roster_seed', True):
            seed_rosters(data.parent / 'cache' / '0')
        if ROSTERS:
            log(f'diamond dynasty: content_update.latest answers with the rosters ({", ".join(ROSTERS)}); '
                f'download {"on" if SETTINGS.get("roster_download", False) else "off"}')
    except Exception as e:      # noqa: BLE001  the packages keep working without it
        DD = None
        log(f'diamond dynasty: not loaded, {type(e).__name__}: {e}')
    return DD


def logos_ready(put_back=False):
    """The club's own logos (dd_logo), before the game reads them."""
    import dd_logo
    try:
        if put_back:
            dd_logo.install(DD)
        dd_logo.opened(DD)
    except (OSError, ValueError) as e:
        log(f'diamond dynasty: the club\'s logos not read ({e})')


def save_logos(params, data):
    """The Logo Editor's Save. The answer is a message: the game shows it, and keeps the new logos for the next game.
    (Not with Fastball's patch set dd_logos: dd_logo.py.)"""
    import dd_logo
    try:
        with LOCK:
            DD.update_uniform(ET.Element('response'),
                              {k: v for k, v in params.items() if k == 'uniform_favorite_colors'})
            dd_logo.save(DD, data)
    except (OSError, ValueError, AttributeError) as e:
        log(f'diamond dynasty: logos not saved ({type(e).__name__}: {e})')
        return error('The logo could not be saved.')
    # with a club in the answer the game takes the logos as saved, and reads the file again
    return dd_reply('arena_team.view', {}) if dd_logo.EXACT else error(dd_logo.SAVED)


TEXTURES = {'xml': ''}       # <textures> for mlb_login.post_update: the card pictures seeded into the cache


def cosmetic_textures():
    """The theshow.com pictures of the equipment items (dd_cosmetics.site_data) and those drawn for the bats that have
    none (dd_bat_pictures.py), as extra textures for the cache: [(name, id, webp)], each made small enough for one cache
    archive."""
    try:
        import dd_cosmetics
        _, _, textures = dd_cosmetics.site_data()
    except Exception as e:  # noqa: BLE001
        log(f'diamond dynasty: equipment pictures not loaded ({e})')
        return []
    out = []
    for name, ident, path in textures:
        try:
            data = path.read_bytes()
            if len(data) > 400 * 1024:
                import io
                from PIL import Image
                with Image.open(io.BytesIO(data)) as image:
                    image.thumbnail((512, 512))
                    buffer = io.BytesIO()
                    image.save(buffer, 'WEBP', quality=88)
                    data = buffer.getvalue()
            out.append((name, ident, data))
        except Exception as e:  # noqa: BLE001
            log(f'diamond dynasty: equipment picture skipped {path.name} ({e})')
    fetched = len(out)
    try:
        bare = dd_cosmetics.bare_bats(DD.romfs)
        if bare:
            import dd_bat_pictures
            out += [(*bare[bat], dd_bat_pictures.picture(design))
                    for bat, design in dd_bat_pictures.designs(DD.romfs, bare).items()]
    except Exception as e:  # noqa: BLE001
        log(f'diamond dynasty: bat pictures not drawn ({type(e).__name__}: {e})')
    log(f'diamond dynasty: equipment pictures: {fetched} from theshow.com, {len(out) - fetched} drawn')
    return out


def load_card_art(records, identities, cache, until=None):
    """The packed card pictures (fetch-cards.bat): bound to their cards, written into the game's texture cache, and
    listed for the login reply. The game then finds every picture already cached with the md5 the server names and
    downloads none (a download needs nn::socket calls Fastball lacks)."""
    TEXTURES['xml'] = ''
    if not records or not SETTINGS.get('card_art', True):
        return None
    try:
        from card_art_runtime import ArtBundle, PACKAGES, TextureCache, game_binding
        if not any(PACKAGES.glob('*.zip')):
            return None
        mine = DD.owned(DD.state) if DD.has_team else ()
        cards = sorted((card for card in DD.cards.values() if card.imported is not None),
                       key=lambda card: (card.item not in mine, -card.rank))
        names = {card.imported['uuid']: game_binding(card.first, card.last, card.item) for card in cards}
        store = TextureCache(cache)
        art = ArtBundle.load(PACKAGES, store, active=names.keys(), roster=DD.local_cards.values(),
                             identities=identities.values(), display_only={r['uuid'] for r in records} - names.keys(),
                             port=10000, log=log, extra_textures=cosmetic_textures(), names=names, until=until)
        if not art.count:
            return None
        TEXTURES['xml'] = art.textures.replace('https://localhost:10000',
                                               'https://production.mlb26.mlbtheshow.net:10000')
        log(f'diamond dynasty: card art: {art.count} pictures, {store.written} newly written to {cache}')
        if art.late:
            log(f'diamond dynasty: card art: {art.late} pictures are left for the next start, or it takes too long')
        if art.over:
            log(f'diamond dynasty: card art: {art.over} pictures left out, more than the game keeps')
        return art
    except Exception as e:      # noqa: BLE001  cards without pictures are better than no Diamond Dynasty
        log(f'diamond dynasty: card art not loaded, {type(e).__name__}: {e}')
        TEXTURES['xml'] = ''
        return None


def live_card_art(art):
    """Pictures for the disc's own Live cards. show26-pc takes them from the PS5 disc's portraits, which Fastball
    doesn't have (ArtBundle.load with app0=None leaves roster_bindings empty), so they went out as ACTIONGENERIC and
    the game showed a silhouette for many players. Each gets the website's Live card picture for the same roster
    player instead (the highest-rated one when he has more than one)."""
    result = dict(art.roster_bindings)
    best = {}
    for card in DD.cards.values():
        source = card.imported
        if source is None or source['series'] != 'Live':
            continue
        binding = art.bindings.get(source['uuid'])
        if binding is not None and (card.player_id not in best or card.rank > best[card.player_id][0]):
            best[card.player_id] = (card.rank, binding)
    added = 0
    for card in DD.local_cards.values():
        if card.player_id not in result and card.player_id in best:
            result[card.player_id] = best[card.player_id][1]
            added += 1
    log(f'diamond dynasty: card art: {added} of {len(DD.local_cards)} disc Live cards use the website\'s Live picture')
    return result


# The keys of mlb.cfg (core.read_cfg). The setup's Diamond Dynasty option writes MLB_DIAMOND_DYNASTY=1 there, and the
# in-game menu's Diamond Dynasty tab (F1) the rest. A key set there wins over dd-settings.json, which keeps only what
# the menu doesn't show (short_quest_games, trace).
CFG_KEYS = {'DIAMOND_DYNASTY': 'enabled', 'DD_MAX_STUBS': 'max_stubs', 'DD_UNLOCK_ALL_CARDS': 'unlock_all_cards',
            'DD_UNLOCK_ALL_STADIUMS': 'unlock_all_stadiums', 'DD_UNLOCK_ALL_COSMETICS': 'unlock_all_cosmetics',
            'DD_SHORT_QUEST_GAMES': 'short_quest_games', 'DD_TRACE': 'trace'}
CFG_DEFAULTS = {'enabled': False, 'max_stubs': False, 'unlock_all_cards': False, 'unlock_all_stadiums': True,
                'unlock_all_cosmetics': True}


def cfg_settings(data):
    """The Diamond Dynasty keys of the settings file -> settings."""
    return {CFG_KEYS[key]: value not in ('', '0') for key, value in read_cfg(data).items() if key in CFG_KEYS}


MAX_STUBS = 9_999_999
_WALLET = None


def set_max_stubs(value):
    """max_stubs: the wallet (dd_economy.wallet, the one place Stubs are counted) answers a fixed amount."""
    global _WALLET
    import dd_economy
    if _WALLET is None:
        _WALLET = dd_economy.wallet
    if value is True or (type(value) is int and value > 0):
        amount = MAX_STUBS if value is True else min(value, MAX_STUBS)
        dd_economy.wallet = lambda state: amount
        log(f'diamond dynasty: wallet fixed at {amount:,} Stubs (max_stubs)')
    else:
        dd_economy.wallet = _WALLET


# ---- rosters ----------------------------------------------------------------------------------------------------------

def roster_zip(stats, kind):
    """The roster download the game asks for (show26-pc build_roster): u32 sizes of the three LE90 files, then the
    files, as one member of a ZIP."""
    member, names = ROSTER_FILES[kind]
    parts = [(stats / n).read_bytes() for n in names]
    if any(not p.startswith(b'LE90') for p in parts):
        raise ValueError(f'{kind}: expected three LE90 files')
    packed = struct.pack('<III', *map(len, parts)) + b''.join(parts)
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr(zipfile.ZipInfo(member), packed, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    return out.getvalue()


def roster_route(kind):
    return f'/content/{kind}.zip'


def cache_name(name):
    """A user name as the game writes it into a file name (main+0x153bfe0): letters, digits and -._~ stay, other ASCII
    becomes %XX, and what isn't ASCII is left out but for the byte 0xF1, an n."""
    kept = (110 if byte == 0xF1 else byte for byte in name.encode('utf-8') if byte < 128 or byte == 0xF1)
    return ''.join(chr(byte) if chr(byte).isalnum() or chr(byte) in '-._~' else f'%{byte:02X}' for byte in kept)


def seed_prefixes():
    """The game's cache file for a content type (CContentDownloader, main+0xa881c0 in 1.0.20) is "<name>_<TYPE>.zip" in
    its cache storage, <name> being the online account's user name ("User" when there is none). The other two are
    fallbacks."""
    return dict.fromkeys((cache_name(login.ACCOUNT.username), 'Player', 'User'))



def seed_rosters(cache):
    """Put the install's rosters where the game keeps the ones it downloads, so it loads them from disk and, with the
    matching size and MD5 in content_update.latest, never downloads (main+0xa87ba4: a size or MD5 change drops the
    disk copy). A file already there with the same bytes is left alone."""
    if not cache.is_dir():
        log(f'diamond dynasty: no {cache} (the game makes it on its first start); rosters not seeded')
        return
    for kind, data in ROSTERS.items():
        for prefix in seed_prefixes():
            target = cache / f'{prefix}_{kind}.zip'
            try:
                if target.exists() and target.read_bytes() == data:
                    continue
                tmp = target.with_suffix('.tmp')
                tmp.write_bytes(data)
                tmp.replace(target)
                log(f'diamond dynasty: seeded {target} ({len(data)} B)')
            except OSError as e:
                log(f'diamond dynasty: could not seed {target}: {e}')


def roster_base(server):
    """Where the game downloads rosters from. http: the server's plain listener (the game's download then needs no TLS
    of its own); https: one of The Show's names on the game's port (10000), which the runtime sends to this server."""
    choice = SETTINGS.get('roster_url', 'http')
    if choice == 'http' and server.http_port:
        return f'http://127.0.0.1:{server.http_port}'
    if choice in ('https', 'http'):     # http without the plain listener (downloads off): The Show's own address
        return 'https://production.mlb26.mlbtheshow.net:10000'
    return str(choice).rstrip('/')


def roster_reply(kind, server):
    """content_update.latest for a roster: where to download it, its size and MD5."""
    data = ROSTERS[kind]
    md5 = hashlib.md5(data, usedforsecurity=False).hexdigest()
    number = list(ROSTER_FILES).index(kind) + 1
    url = roster_base(server) + roster_route(kind)
    return envelope(
        f'<response><content_update uuid="50626000-0000-4000-8000-{number:012d}" created_at="2026-03-17T00:00:00Z" '
        f'content_url="{url}" md5="{md5}" description="Local roster" id="{number}" name="{kind}" '
        f'size="{len(data)}"/></response>')


def download(path):
    """Bytes for an HTTP GET of `path`, or None."""
    for kind, data in ROSTERS.items():
        if path == roster_route(kind):
            return data
    return None


# ---- requests ---------------------------------------------------------------------------------------------------------

# Asked by both Road to the Show (services.py) and Diamond Dynasty. How each is answered:
#   inventory.view_packs, inventory.open_pack  RTTS's when the game asks for RTTS packs (view_mode RTTS, the
#                                              Packages screen's care_packages_only) or opens one of RTTS's pack ids
#   inventory.view                             both inventories in one list (equipment and card ids do not overlap)
#   inventory.check_for_rewards                RTTS's (it grants RTTS's queued packs); Diamond Dynasty's is empty too
#   mlb_game.view_post_game(2)                 RTTS's grants always run; the first is the XP path's page after a game of
#                                              any mode, the other RTTS's rewards screen, which takes nothing from it
#   universal_profile.update_currency          Diamond Dynasty's wallet (RTTS's is a fixed 0)
#   mlb_login.check_daily                      Diamond Dynasty's daily login once a team is made, else RTTS's "none"
#   dynamic_tiles.*                            RTTS's menu tiles and Diamond Dynasty's shop tiles in one answer
MERGED = {'inventory.view_packs', 'inventory.open_pack', 'inventory.view', 'inventory.check_for_rewards',
          'mlb_game.view_post_game', 'mlb_game.view_post_game2', 'universal_profile.update_currency',
          'mlb_login.check_daily',
          'dynamic_tiles.view', 'dynamic_tiles.view_mobile', 'dynamic_tiles.mark_viewed'}


def rtts_pack_request(name, params):
    import services
    if params.get('view_mode') == 'RTTS' or params.get('care_packages_only'):
        return True
    if name == 'inventory.open_pack':
        try:
            want = int(params.get('item_id') or 0)
        except (TypeError, ValueError):
            return False
        return any(p['id'] == want for p in services.STATE.d.get('packs', ()))
    return False


def gameplay_xp(points):
    """XP that the game counted, whichever mode was played: every one moves the XP Reward Path on (profile_state.py)."""
    if DD is not None and DD.state is not None:
        import dd_progression
        with LOCK:
            dd_progression.gameplay_xp(DD, points)


def dd_reply(name, params, report=None):
    """show26-pc's olserver.service_reply for Diamond Dynasty: the whole document, or None when it has no answer."""
    if DD is None:
        return None
    if name in ('marketplace.submit_order', 'marketplace.submit_orders'):
        return error('The Community Market is not available offline.')
    if name == 'playnow_settings.view':
        return envelope('<response><playnow_settings/></response>')
    from dd_economy import DDRequestError
    with LOCK:
        try:
            out = DD.reply(name, params, report=report) if name == 'raids.update_progress' else DD.reply(name, params)
        except DDRequestError as e:
            return error(str(e))
        except (TypeError, ValueError, KeyError) as e:
            log(f'diamond dynasty: {name} failed: {type(e).__name__}: {e}')
            return error('Invalid service request.')
    return None if out is None else envelope(out)


def owned_audio(doc):
    """inventory.view (the owned items: id, quantity) plus the audio unlockables: the Audio Unlockables screen lists them
    from the game's item catalog and locks any id missing here."""
    if doc is None or ROMFS is None:
        return doc
    import dd_cosmetics
    root = ET.fromstring(doc)
    response = root.find('response')
    if response is None:
        return doc
    items = response.find('items')
    if items is None:
        items = ET.SubElement(response, 'items')
    have = {i.get('id') for i in items}
    every = SETTINGS.get('unlock_all_cosmetics', True)
    mine = {} if every or DD is None or DD.state is None else dd_cosmetics.owned(DD)
    for item, fields in sorted(dd_cosmetics.catalogue(ROMFS).items()):
        audio = fields['type_id'] == 7 and fields.get('category_id') == dd_cosmetics.SOUND_CATEGORY
        if audio and (every or item in mine) and str(item) not in have:
            ET.SubElement(items, 'item', id=str(item), quantity='1', is_new='0', gid=str(item))
    return ET.tostring(root, encoding='unicode')


def merge(rtts_inner, dd_doc):
    """RTTS's inner <response> XML and Diamond Dynasty's whole document as one document. Children with the same tag
    at the top (<items>) are joined into one."""
    rtts = ET.fromstring(f'<response>{rtts_inner or ""}</response>')
    if dd_doc is not None:
        dd = ET.fromstring(dd_doc).find('response')
        if dd is not None:
            rtts.attrib.update(dd.attrib)
            for child in dd:
                same = rtts.find(child.tag)
                if same is not None and child.tag == 'items':
                    same.extend(list(child))
                else:
                    rtts.append(child)
    return envelope(ET.tostring(rtts, encoding='unicode'))


def save_report(name, blob):
    """A finished game's report (mlb_game.create, raids.update_progress): kept on disk and decoded. -> report or None."""
    import ol_report
    digest = hashlib.sha256(blob).hexdigest()
    try:
        REPORTS.mkdir(parents=True, exist_ok=True)
        target = REPORTS / f'{digest}.bin'
        if not target.exists():
            target.write_bytes(blob)
    except OSError as e:
        log(f'diamond dynasty: report not kept: {e}')
    try:
        report = ol_report.decode_cpu_report(blob)
    except (ValueError, struct.error, IndexError) as e:
        log(f'diamond dynasty: {name} report {digest[:12]} ({len(blob)} B, first byte {blob[:1].hex()}) not read: {e}')
        return None, digest
    log(f'diamond dynasty: {name} report {report["game_type"]} sub_mode {report["sub_mode"]} {report["outcome"]} '
        f'teams {report["teams"]} totals {report["totals"]}')
    return report, digest


def route(conn, name, params, blobs, rtts_fn):
    """The whole reply document for a request, or None to leave it to handlers.py (RTTS or the empty answer).
    rtts_fn: services.py's function for `name`, or None."""
    if DD is None:
        return None
    if any(k in params for k in LOGGED):
        log(f'{conn.tag()} [dd] {name} {{{", ".join(f"{k}: {params[k]}" for k in LOGGED if k in params)}}}')

    report = None
    upload = blobs.get('game_data') if name in ('mlb_game.create', 'raids.update_progress') else None
    if upload:
        report, digest = save_report(name, upload)
        if name == 'raids.update_progress':
            report = report or False        # show26-pc: an unreadable report is False, no report at all is None
        elif report and report['game_type'] == 'ARENA':         # else a game of another mode
            with LOCK:
                try:
                    outcome = DD.record_cpu_report(report, digest, login.ACCOUNT.account_id, login.ACCOUNT.username,
                                                   int(time.time()))
                    log(f'diamond dynasty: game {report["game_uuid"]} recorded: {outcome}')
                except ValueError as e:
                    log(f'diamond dynasty: game {report["game_uuid"]} not recorded: {e}')

    if name == 'mlb_login.post_update' and TEXTURES['xml'] and rtts_fn is not None:
        out = rtts_fn(conn, params)     # Fastball's reply, kept whole (its <response> attributes skip the EULA)
        inner, attrs = (out[0], out[3] if len(out) > 3 else '') if isinstance(out, tuple) else (out or '', '')
        return envelope(f'<response {attrs}>{inner}{TEXTURES["xml"]}</response>')

    if name == 'content_update.latest':
        kind = params.get('content_update_type')
        if kind in ROSTERS:
            log(f'{conn.tag()} [dd] {kind}: answered with the seeded roster\'s MD5')
            return roster_reply(kind, conn.server)
        return None                 # RTTS's answer (empty: the game keeps its own copy)

    if name == 'arena_team.check_arena_state':
        logos_ready()
    if name == 'arena_team.upload_creation' and 'data' in blobs:
        return save_logos(params, blobs['data'])

    if name not in MERGED:
        if rtts_fn is not None:
            return None
        if name == 'arena_game.summary':
            import profile_state
            using = profile_state.looks(conn)
            DD.looks = dict(owner_icon=using['icon'], owner_nameplate=using['banner'])
        cosmetic = name in ('arena_team.equip', 'arena_team.unequip') or (
            name == 'inventory.view_collection' and params.get('filter_type') in ('Equipment', 'Unlockable'))
        doc = (cosmetic and extra_reply(name, params)) or dd_reply(name, params, report) or extra_reply(name, params)
        _params_squad_type[0] = params.get('squad_type') or (6 if params.get('mini_squad_id') else 0)
        return switch_fixups(name, doc)

    if name in ('inventory.view_packs', 'inventory.open_pack'):
        return None if rtts_pack_request(name, params) else dd_reply(name, params)
    if name == 'inventory.view':
        return merge(plain(rtts_fn(conn, params)), owned_audio(dd_reply(name, params)))
    if name == 'inventory.check_for_rewards':
        return None
    if name in ('mlb_game.view_post_game', 'mlb_game.view_post_game2'):
        rtts_fn(conn, params)       # RTTS's queued pack grants
        return dd_reply(name, params) if name == 'mlb_game.view_post_game' and DD.state else envelope()
    if name in ('universal_profile.update_currency', 'mlb_login.check_daily'):
        return dd_reply(name, params)
    if name.startswith('dynamic_tiles.'):
        if not SETTINGS.get('home_tiles', True):
            return None             # RTTS's tiles only: show26-pc's Diamond Dynasty shop tiles left out
        return merge(plain(rtts_fn(conn, params)), switch_fixups(name, dd_reply(name, params)))
    return None


def trace(name, params, doc):
    """With tracing on: the request's fields and the reply, as <data>/dd-trace/<n>_<name>.xml (large replies cut)."""
    if TRACE is None:
        return
    try:
        TRACE.mkdir(parents=True, exist_ok=True)
        with LOCK:
            TRACE_N[0] += 1
            number = TRACE_N[0]
        text = doc if doc is not None else '(answered empty)'
        if len(text) > 200_000:
            text = text[:200_000] + f'\n... cut, {len(doc)} characters in all'
        head = json.dumps(params, default=str, ensure_ascii=False).replace('--', '- -')
        (TRACE / f'{number:05d}_{re.sub(r"[^A-Za-z0-9_.]", "_", name)}.xml').write_text(
            f'<!-- {name} {head} -->\n{text}', encoding='utf-8')
    except OSError as e:
        log(f'diamond dynasty: trace not written: {e}')


# Requests show26-pc leaves empty that the Switch Build page asks for. Best guesses, from the hub loader
# (main+0x8fb708: a reply's <team_items> goes to the menus' DD_TEAM_ITEMS, <inventory> to DD_BUILD_INVENTORY).
# main+0x8fc130 reads <stadiums><stadium id/></stadiums> into the unlocked set; main+0x90dd80 asks that set only for
# ids up to 217 (0xd9) that the stadium table marks as bought. Every id below 218, then.
STADIUM_IDS = 0xda


def attrs(fields):
    return {k: str(v) for k, v in fields.items()}


def squad_stats(dd):
    """The squad's ratings as arena_squad.view_lineup's <stats> gives them (show26-pc's DiamondDynasty.lineup)."""
    lineups = ET.Element('response')
    DD.lineup(lineups)
    found = lineups.find('arena_lineups/stats')
    return dict(found.attrib) if found is not None else {}


def diamond_cards(dd):
    """The squad as the Build tab draws it: the first starting pitcher, then the lineup by position (C .. DH)."""
    squad = DD.active_squad()
    cards = [(DD.cards[squad['starters'][0]], 0)]
    cards += sorted(((DD.cards[item], pos) for item, pos in squad['lineup']), key=lambda pair: pair[1])
    return cards


def recent_cards():
    """Recently Earned: the last cards of 80 OVR or more, newest first, then the player's best others."""
    import dd_hub
    owned = DD.owned(DD.state)
    earned = [int(item) for item in DD.state.get('recently_earned', ()) if int(item) in owned]
    others = sorted((DD.cards[item] for item in owned if item not in earned and DD.cards[item].rank >= dd_hub.RECENT_RANK),
                    key=lambda c: (-c.rank, c.last, c.first))
    cards = ([DD.cards[item] for item in earned] + others)[:dd_hub.RECENT]
    base = DD.base_owned(DD.state)
    return [dict(DD.grown(c).fields(), **DD.card_ownership(c.item, base)) for c in cards]


def build_tab(response):
    """The Build tab's Customize row (both replies fill it, main+0x8fb708 and main+0xb0b1ec): how much team equipment
    is owned, and the announcer's name and location for the club."""
    team = DD.state['team']
    lists = ET.fromstring(audio_lists())
    audio = ET.SubElement(response, 'audio_view')
    for tag, row, key in (('locations', 'location', 'audio_comm_location'), ('teams', 'team', 'audio_comm_name')):
        picked = str(team.get(key, 0))
        ET.SubElement(audio, tag, name=next((entry.get('name', '') for entry in lists.iter(row)
                                             if entry.get('index') == picked), 'None'))
    inventory = response.find('inventory')
    if inventory is None:
        inventory = ET.SubElement(response, 'inventory')
    import dd_cosmetics
    equipment = {row['id'] for row in dd_cosmetics.listing(ROMFS, 'Equipment')}
    owned = equipment if SETTINGS.get('unlock_all_cosmetics', True) else equipment & dd_cosmetics.owned(DD).keys()
    ET.SubElement(inventory, 'items', items_collected=str(len(owned)), items_total=str(len(equipment)))


_params_squad_type = [0]


def switch_fixups(name, doc):
    """Changes to show26-pc's replies for what the Switch menus read (FRONTEND.NSW bindings)."""
    if doc is None or DD is None or not DD.has_team:
        return doc
    try:
        root = ET.fromstring(doc)
    except ET.ParseError:
        return doc
    response = root.find('response')
    if response is None or root.findtext('status/id') != '0':
        return doc
    changed = False
    if name in ('arena.enter', 'arena_team.current'):
        with LOCK:
            build_tab(response)
        changed = True
    if name == 'arena.enter' and response.find('recently_earned') is None:
        # dd_Home: [ONLINE.RECENT.items.item]; main+0x8fb708 stores <recently_earned> as RECENT
        items = ET.SubElement(ET.SubElement(response, 'recently_earned'), 'items')
        with LOCK:
            for fields in recent_cards():
                ET.SubElement(items, 'item', attrs(fields))
        changed = True
    lineups = response.find('arena_lineups')
    if lineups is not None and not int(_params_squad_type[0] or 0):
        with LOCK:
            build_name = active_build_name()
        if build_name:
            lineups.set('name', build_name)
            changed = True
    # dynamic_tiles: show26-pc's tiles stay without box_type (0 = image tile; 1 is a stats box, tried in test 10)
    if name in ('arena_team.view', 'arena_team.current'):
        team = response.find('arena_team')
        if team is not None and team.get('id') == '10001':
            with LOCK:
                # The user name is the line under the club's name on the page while a game loads.
                team.attrib.update(attrs(dict(squad_stats(None), username=login.ACCOUNT.username)))
            changed = True
    if not changed:
        return doc
    return envelope(''.join(ET.tostring(child, encoding='unicode') for child in root if child.tag != 'status'))


# ---- squad builds (dd_MySquad: RARITY_COUNTS.SQUADS.SQUAD[i].name, SQUADS.ACTIVE; arena_squad.change/dupe/rename/
# delete). show26-pc keeps one squad; the others are kept in the save as state['squad_builds'].
MAX_BUILDS = 10


def builds_state(state):
    builds = state.get('squad_builds')
    if not builds or not builds.get('list'):
        builds = {'active': 0, 'list': [{'name': state['team']['name'], 'squad': state['squad'],
                                         'loaned': state.get('unlocked_squad')}]}
    return json.loads(json.dumps(builds))


def snapshot(state, builds):
    """The active build as it is now (edits go to state['squad'] / state['unlocked_squad'])."""
    entry = builds['list'][builds['active']]
    entry['squad'] = state['squad']
    entry['loaned'] = state.get('unlocked_squad') if DD.unlock_all_cards else None


def activate(state, builds, index):
    entry = builds['list'][index]
    builds['active'] = index
    DD.unlocked_squad = entry.get('loaned') if DD.unlock_all_cards else None
    DD.save(dict(state, squad=entry['squad'], unlocked_squad=entry.get('loaned'), squad_builds=builds))


def squad_index(params):
    for key in ('index', 'squad_index'):
        try:
            return int(params[key])
        except (KeyError, TypeError, ValueError):
            continue
    return None


def builds_reply(name, params):
    state = DD.state
    builds = builds_state(state)
    if name == 'arena_squad.change':
        index = squad_index(params)
        if index is not None and 0 <= index < len(builds['list']) and index != builds['active']:
            snapshot(state, builds)
            activate(state, builds, index)
        return envelope()
    if name == 'arena_squad.dupe':
        if len(builds['list']) >= MAX_BUILDS:
            return error(f'You can keep up to {MAX_BUILDS} squads.')
        snapshot(state, builds)
        copy = str(params.get('duplicate', '0')) == '1'
        current = builds['list'][builds['active']]
        new = {'name': f'Squad {len(builds["list"]) + 1}',
               'squad': current['squad'] if copy else json.loads(json.dumps(DD.initial)),
               'loaned': current.get('loaned') if copy else None}
        builds['list'].append(new)
        activate(state, builds, len(builds['list']) - 1)
        return envelope('<response num_squads="%d"/>' % len(builds['list']))
    if name == 'arena_squad.rename':
        text = str(params.get('name', '')).strip()[:24]
        if text:
            snapshot(state, builds)
            builds['list'][builds['active']]['name'] = text
            DD.save(dict(state, squad_builds=builds))
        return envelope()
    if name == 'arena_squad.delete':
        index = squad_index(params)
        if index is None:
            index = builds['active']
        if len(builds['list']) > 1 and 0 <= index < len(builds['list']):
            snapshot(state, builds)
            del builds['list'][index]
            active = builds['active']
            if index < active or active >= len(builds['list']):
                active = max(0, active - 1)
            builds['active'] = -1                   # activate() always loads the chosen one
            activate(state, builds, active)
        return envelope()
    # arena_squad.rarity_counts: the squads, and the player's cards by position and rarity
    response = ET.Element('response')
    squads = ET.SubElement(response, 'squads', active=str(builds['active']), has_curr_szn_squad='1',
                           num_squads=str(len(builds['list'])))
    for index, entry in enumerate(builds['list']):
        if index == builds['active']:
            squad = DD.active_squad()
        else:  # with every card unlocked, a build's lineup is its loaned copy (as change() restores it)
            squad = (entry.get('loaned') if DD.unlock_all_cards else None) or entry['squad']
        ET.SubElement(squads, 'squad', index=str(index), name=entry['name'], ovr=str(build_ovr(dict(squad=squad))),
                      is_active=str(int(index == builds['active'])))
    # The squad menu's gear button lists RARITY_COUNTS.SQUAD_OPTIONS.EXISTING.OPT rows by TYPE (FRONTEND.NSW
    # dd_MySquad); seen in game (test 26): 0 Generate Best Squad (arena_squad.generate_lineup), 1 Duplicate Squad,
    # 2 Rename, 3 Delete.
    options = ET.SubElement(ET.SubElement(response, 'squad_options'), 'existing')
    for number in range(4):
        ET.SubElement(options, 'opt', type=str(number))
    DD.count_rarities(response, DD.playable(state))
    return envelope(ET.tostring(response, encoding='unicode'))


def build_ovr(entry):
    """A squad build's overall, as arena_squad.view_lineup's stats give it for the active one."""
    try:
        holder = ET.Element('response')
        DD.lineup(holder, squad_override=entry['squad'])
        return int(holder.find('arena_lineups/stats').get('ovr'))
    except Exception:  # noqa: BLE001 (a build with cards no longer listed: no number rather than no menu)
        return 0


def active_build_name():
    builds = DD.state.get('squad_builds')
    if builds and builds.get('list'):
        return builds['list'][builds['active']]['name']
    return None


def audio_lists():
    """arena_audio.view: the announcer's recorded team nicknames and locations for Location Audio / Name Audio.
    The game ships the answer itself as FRONTEND/COMMON/CUSTOMTEAMAUDIO.XML (<teams total><team name index/>,
    <locations total><location name index/>; nicknames 2001+, places 1001+, the ids of CUSTOMTEAMNAMES.TDT and
    CUSTOMTEAMLOCATIONS.TDT). arena_team.edit_team sends the picks back as audio_comm_name / audio_comm_location."""
    if 'audio' not in _AUDIO:
        _AUDIO['audio'] = '<response/>'
        try:
            text = (ROMFS / 'FRONTEND' / 'COMMON' / 'CUSTOMTEAMAUDIO.XML').read_bytes().decode('utf-8-sig')
            response = ET.fromstring(text.split('?>', 1)[-1]).find('response')
            if response is not None:
                _AUDIO['audio'] = ET.tostring(response, encoding='unicode')
        except (OSError, TypeError, ValueError, ET.ParseError) as e:
            log(f'diamond dynasty: no announcer name lists ({e})')
    return _AUDIO['audio']


_AUDIO = {}


def add_years(parent):
    """The Diamond Dynasty games for My Profile."""
    if DD is None or not DD.has_team:
        return
    import dd
    import dd_hub
    with LOCK:
        dd_hub.years(DD, dd.node, parent, dd.TEAM_ID)


def extra_reply(name, params):
    if DD is None or not DD.has_team:
        return None
    import dd
    with LOCK:
        if name in ('arena_squad.rarity_counts', 'arena_squad.change', 'arena_squad.dupe', 'arena_squad.rename',
                    'arena_squad.delete') and not params.get('mini_squad_id') and not int(
                    params.get('squad_type') or 0):
            return builds_reply(name, params)
        if name == 'arena_buy_stadiums.unlocked_stadiums':
            import dd_cosmetics
            parks = range(STADIUM_IDS) if SETTINGS.get('unlock_all_stadiums', True) else dd_cosmetics.parks(DD)
            if parks:
                return envelope('<response><stadiums>%s</stadiums></response>'
                                % ''.join(f'<stadium id="{i}"/>' for i in parks))
        if name == 'arena_audio.view':
            return envelope(audio_lists())
        if name == 'arena_cards.recently_earned':
            items = ET.Element('items')
            for fields in recent_cards():
                ET.SubElement(items, 'item', attrs(fields))
            return envelope('<response>%s</response>' % ET.tostring(items, encoding='unicode'))
        if name == 'arena_team.current':
            return envelope('<response>%s</response>' % ET.tostring(
                ET.Element('arena_team', {k: str(v) for k, v in DD.team_attrs().items()}), encoding='unicode'))
        if name == 'inventory.view_collection' and params.get('filter_type') in ('Equipment', 'Unlockable') \
                and ROMFS is not None:
            import dd_cosmetics
            return envelope(ET.tostring(dd_cosmetics.collection(DD, ROMFS, params, SETTINGS.get(
                'unlock_all_cosmetics', True)), encoding='unicode'))
        if name in ('arena_team.equip', 'arena_team.unequip') and ROMFS is not None:
            import dd_cosmetics
            log(f'diamond dynasty: {name} {json.dumps(params, default=str)}')
            item = next((int(params[k]) for k in ('item_id', 'id', 'equipment_id', 'item') if
                         str(params.get(k, '')).lstrip('-').isdigit()), None)
            fields = dd_cosmetics.catalogue(ROMFS).get(item)
            slots = {s['slot_type_id']: s for s in DD.state.get('team_equipment', [])}
            if fields is not None and fields.get('type_id') == 2:
                if name == 'arena_team.equip':
                    slots[fields['slot_type_id']] = dd_cosmetics.full(item, fields)
                else:
                    slots.pop(fields['slot_type_id'], None)
                DD.save(dict(DD.state, team_equipment=[slots[k] for k in sorted(slots)]))
            return envelope()
        if name == 'arena_team.team_items':
            # main+0xb0b4b0: <items><item/>...</items>, stored in order as CARD0, CARD1, ... These are the team's
            # equipped items: the Team Equipment screen (dd_Equipment, which equips with arena_team.equip) draws
            # CARD0 as the team bat and CARD1 as the socks. Test builds up to 31 sent the squad's cards here, so the
            # screen showed a pitcher and a catcher as Bat/Socks. Nothing is equipped until equipment is served.
            items = ET.Element('items')
            for fields in DD.state.get('team_equipment', []):
                ET.SubElement(items, 'item', attrs(fields))
            return envelope('<response>%s</response>' % ET.tostring(items, encoding='unicode'))
        if name == 'arena_home.panels':
            # main+0x910820: <roster><position/>... becomes BADGE0.. (the Build tab's diamond), <best><player/>
            # becomes BEST0.. ; the rest (programs, packs, moments, curr_season) is left out.
            response = ET.Element('response')
            stats = squad_stats(dd)
            roster = ET.SubElement(response, 'roster', attrs(stats))
            ET.SubElement(roster, 'stats', attrs(stats))
            # The Build tab's Overall, Contact, Power, Defense, Speed and Pitching: [ARENA_PANELS.SQUAD_STATS.OVR] etc.
            ET.SubElement(response, 'squad_stats', attrs(stats))
            for index, (card, pos) in enumerate(diamond_cards(dd)):
                ET.SubElement(roster, 'position', attrs(dict(
                    card.fields(), new_position=pos, group='starters' if pos == 0 else 'lineup', order=index + 1,
                    display_order=index + 1, in_squad=1, **card.lineup_text(pos))))
            best = ET.SubElement(response, 'best')
            for card in sorted((DD.cards[i] for i in dd.ids(DD.active_squad())), key=lambda c: -c.rank)[:5]:
                ET.SubElement(best, 'player', attrs(card.fields()))
            return envelope(ET.tostring(response, encoding='unicode'))
    return None


def plain(out):
    """services.py's answer as inner XML (it may come with a status)."""
    if isinstance(out, tuple):
        return out[0]
    return out or ''
