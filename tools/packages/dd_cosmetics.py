"""Fastball port: Diamond Dynasty equipment and unlockables, built from the player's own game files.

show26-pc serves only a few stand-in cosmetics; online, the publisher sends the whole catalogue. Offline the Switch's
collection screens (inventory.view_collection, filter_type Equipment / Unlockable) are empty and Team Equipment has
nothing to equip. With "unlock_all_cosmetics" on, every item listed here is owned.

  Bat skins: PS4/CHARACTERS/MASTERFILES/ACCESSORIES/ACCMODELS_BATSKINS.CSV (row n: skin n, style_<113+n>) and
             ACCPARTS_BATSKINS.CSV (its colour map, batskin_<name>-color). The item's texture_name is BATSKIN_<NAME>,
             the picture CROSS/LIVE/BATSKIN_<NAME>.WEBP. slot_type_id 0 (Bat).
  Socks:     one item per CROSS/LIVE/SOCK_STANCE_*.WEBP, slot_type_id 14 (Socks). sock_type_id is a guess (the
             picture's place in name order); THESHOW26 is 0, as in Fastball's Road to the Show equipment tool.
  Icons:     CROSS/LIVE/ICON_*_LG.WEBP, unlockable sub category 10005 (texture_name_lg).
  Banners:   CROSS/LIVE/PROFILEBANNER_*_SM.WEBP, unlockable sub category 10006 (texture_name_sm).

The item reader (main+0xd236f4) takes description, style_name, texture_name, is_official, brand_id, slot_type_id,
sock_type_id and servoy_equipment_id for equipment; main+0xd243ec takes unlock_id, unlock_id2, category_id,
sub_category_id, texture_name and sub_texture_name for unlockables. Audio unlockables pick their sound by unlock_id,
which is not in any file found so far, so there are none yet.
"""
from pathlib import Path

# Bat skins whose picture in CROSS/LIVE has another name than the skin's colour map (checked by hand).
PICTURE_ALIASES = {
    'CATBAT': 'CAT_BAT', 'SWEETHEART': 'SWEATHEART', 'LSPROPRIMEEDLC44': 'LS_EDLC44', 'LSLOUGERHIG': 'LSLOUGEHRIG',
    'MARUCCIGUITAR': 'GUITAR', 'MARUCCIGEARS': 'GEARS', 'CLEVELANDGUARDIANS': 'CLEVELANDINDIANS',
    'OAKLANDATHLETICS': 'ATHLETICS', 'LSMLBPROPRIMEVLAD': 'LSMLBPROPRIMEVG27VLADIMARGUERREROJR',
    'KINGSALSTRTO': 'KINGSAL_STRONGERTOGETHER', 'KINGSALHTC': 'KINGSAL_HEADINCLOUDS', 'KINGSALMB': 'KINGSAL_MONEYBEAR',
    'KINGSALOH': 'KINGSAL_OLDHABITS', 'SOEPHASEONE': 'SOEPHASEONETATER', 'LONDONSERIES': 'MLBLONDONSERIES2023',
    'CITYCONNECTPHP': 'CITYCONNECTPHI', 'CITYCONNECTMTS': 'CITYCONNECTNYM', 'CITYCONNECTTBR': 'CITYCONNECTTB',
    'NINEXCLUSIVE': 'NSWEXCLUSIVE', 'CITYCONNECTKS2026': 'CITYCONNECTKC2026',
}
BAT_BASE, SOCK_BASE, ICON_BASE, BANNER_BASE = 860000, 861000, 862000, 864000
BAT_SLOT, SOCK_SLOT = 0, 14
SOCK_TYPES = 23
# sock_type_id -> CROSS/LIVE picture, matched by the user from the game's item preview (Dec 16). Unused pictures:
# THESHOW25, DRIP, HRD, ASG (an older All-Star design than style 11). Style 6 is the 15th Anniversary design (UNIFORMS/EXTRA/ANIV15YR), no picture.
SOCK_PICTURES = {
    2: 'SOCK_STANCE_JUDGE', 3: 'SOCK_STANCE_4THOFJULY', 5: 'SOCK_STANCE_ROBINSON', 7: 'SOCK_STANCE_GRIFFEY', 8: 'SOCK_STANCE_GRIFFEY_RETRO',
    10: 'SOCK_STANCE_PATRICKSDAY', 12: 'SOCK_STANCE_ARMEDFORCES', 13: 'SOCK_STANCE_LIGHTNING',
    15: 'SOCK_STANCE_FATHERSDAY', 16: 'SOCK_STANCE_MOTHERSDAY', 18: 'SOCK_STANCE_THESHOW26', 19: 'SOCK_STANCE_FLAME',
    20: 'SOCK_STANCE_ICE', 21: 'SOCK_STANCE_RUNS', 22: 'SOCK_STANCE_BLUEW', 23: 'SOCK_STANCE_WALKS',
}
# Styles whose own game picture was matched to the preview by the user, kept over the site's picture.
GAME_PICTURE_FIRST = {3}
# Styles the game has no picture for, named from the preview.
SOCK_NAMES = {1: 'The Show 24 Socks', 6: '15th Anniversary Socks', 4: 'The Show Socks', 9: 'Stars and Stripes Socks',
              11: 'All-Star Game 2026 Socks', 14: 'Mariano Rivera Socks', 17: '20th Anniversary Socks',
              18: 'The Show 26 Socks'}
# A bat item's servoy_equipment_id goes into the player's appearance when equipped (main+0x6a8190); for a bat a value
# above 129 is a skin, value - 130 (found by Fastball's equipment tool, tools/equipment/equipment.py). Skin n is row n
# of ACCMODELS_BATSKINS.CSV.
BAT_SKIN_STYLE = 130
_CACHE = {}


def _title(stem, prefix, suffix=''):
    words = stem.removeprefix(prefix).removesuffix(suffix).replace('_', ' ').strip()
    return words.title() if words else stem


# ---- MLB The Show 26's public item list (fetch-cosmetics.bat: fetch_cosmetics.py + match_cosmetics.py) -------------
SITE = Path(__file__).resolve().parent / 'content' / 'cosmetics'
RARITY_IDS = {'Common': 0, 'Bronze': 1, 'Silver': 2, 'Gold': 3, 'Diamond': 4}
PICTURE_SCORE = 1.0          # match_cosmetics score at or below which the site picture is the game picture
# Sock styles (sock_type_id) the user confirmed against the game's preview, by the site item's name. The site lists
# only these sock designs; the other styles keep SOCK_NAMES.
SOCK_SITE = {2: 'All Rise!', 3: '4th of July', 5: 'Jackie Robinson Day', 7: 'Ken Griffey Jr. "The Kid"',
             8: 'Ken Griffey Jr. "Retro"', 10: 'Lucky Clovers', 12: 'Armed Forces', 13: 'Lightning Socks',
             15: "Father's Day", 16: "Mother's Day", 18: 'The Show&trade; 26'}


def plain(text):
    """Text as the game's own item files write it: ASCII only (® is ^r^ there), no line breaks. Test 41 put the
    site's text in as it is (™, ®, curly quotes) and sock equipping stopped working."""
    import unicodedata
    text = str(text).replace('\u00ae', '').replace('\u2122', '').replace('\u2019', "'").replace('\u2018', "'")
    text = text.replace('\u201c', '"').replace('\u201d', '"').replace('\u2013', '-').replace('\u2014', '-')
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii').replace('"', "'")
    return ' '.join(text.split())


def site_texture_name(uuid):
    return f'ddeq_{uuid[:20]}'


def site_data():
    """(bats by game picture, socks by style, textures): the site's item fields for each game bat skin picture and
    sock style it was matched to, and [(texture name, id, webp path)] for the pictures to put into the game's
    texture cache. Empty when fetch-cosmetics.bat has not been run."""
    import html
    import json
    try:
        items = {i['uuid']: i for i in json.loads((SITE / 'equipment.json').read_text(encoding='utf-8'))}
        match = json.loads((SITE / 'match.json').read_text(encoding='utf-8'))
    except (OSError, ValueError, KeyError, TypeError):
        return {}, {}, []
    bats, socks, textures = {}, {}, []

    def fields(uuid):
        item = items[uuid]
        out = dict(name=plain(html.unescape(item.get('name') or '')), uuid=uuid,
                   rarity_id=RARITY_IDS.get(item.get('rarity'), 4))
        if item.get('description'):
            out['description'] = plain(html.unescape(item['description']))[:200]
        stem = ''.join(c if c.isalnum() or c in '-_' else '_' for c in uuid)[:80]
        path = SITE / 'pictures' / 'equipment' / f'{stem}_img.webp'
        placeholder = (match.get(uuid, {}).get('score') or 0) > 40   # the site's crossed-bats "no picture" art
        if path.exists() and not placeholder:
            name = site_texture_name(uuid)
            out['texture_name'] = name
            textures.append((name, int(uuid[:8], 16) & 0x3fffffff or 1, path))
        return out

    for uuid, row in match.items():
        if uuid not in items or row.get('kind') != 'bat':
            continue
        game = row.get('game_picture') if (row.get('score') or 999) <= PICTURE_SCORE else row.get('name_match')
        if game and game not in bats:
            bats[game] = fields(uuid)
    by_name = {html.unescape(i.get('name') or '').strip(): u for u, i in items.items() if i.get('slot') == 'Socks'}
    for style, name in SOCK_SITE.items():
        uuid = by_name.get(html.unescape(name))
        if uuid:
            socks[style] = fields(uuid)
    return bats, socks, textures


def bat_name(colour_map):
    from dd_bat_names import BAT_NAMES
    key = colour_map.removeprefix('batskin_').removesuffix('-color')
    return BAT_NAMES.get(key) or _title(colour_map.removesuffix('-color').upper(), 'BATSKIN_')


def catalogue(romfs):
    """{item id: fields} for every cosmetic the install has. Read once per romfs."""
    key = str(romfs)
    if key in _CACHE:
        return _CACHE[key]
    items = {}
    live = Path(romfs) / 'CROSS' / 'LIVE'
    pictures = {p.stem.upper() for p in live.glob('*.WEBP')} if live.is_dir() else set()
    acc = Path(romfs) / 'PS4' / 'CHARACTERS' / 'MASTERFILES' / 'ACCESSORIES'
    site_bats, site_socks, _ = site_data()
    try:
        parts = {}
        for line in (acc / 'ACCPARTS_BATSKINS.CSV').read_text(encoding='latin-1').splitlines():
            bits = [b.strip() for b in line.split(',')]
            if len(bits) == 2 and bits[0].startswith('TXC_'):
                parts[bits[0]] = bits[1]
        for line in (acc / 'ACCMODELS_BATSKINS.CSV').read_text(encoding='latin-1').splitlines():
            bits = [b.strip() for b in line.split(',')]
            if len(bits) < 10 or bits[0] != 'T' or bits[1] != 'SKIN' or bits[5] not in parts:
                continue
            skin = int(bits[2])
            texture = parts[bits[5]].removesuffix('-color').upper()
            alias = 'BATSKIN_' + PICTURE_ALIASES.get(texture.removeprefix('BATSKIN_'), '')
            if texture not in pictures and alias in pictures:
                texture = alias
            items[BAT_BASE + skin] = dict(
                name=bat_name(parts[bits[5]]) + ' Bat Skin', type_id=2, rarity_id=4, texture_name=texture,
                style_name=bits[9], slot_type_id=BAT_SLOT, slot_type_name='Bat', sock_type_id=-1, brand_id=-1,
                is_official=1, servoy_equipment_id=BAT_SKIN_STYLE + skin,
                description='Equip this bat skin in Diamond Dynasty.')
            site = site_bats.get(texture)
            if site:
                items[BAT_BASE + skin].update({k: v for k, v in site.items() if k != 'uuid'})
                if not site['name'].lower().endswith('bat skin'):
                    items[BAT_BASE + skin]['name'] = site['name'] + ' Bat Skin'
    except OSError:
        pass
    # Socks: the game takes sock_type_id 1..23 (item +0x8c, main+0x4690a8; 0 or more is no socks) through a table
    # (main+0x1d8c3a0) into the player's sock style. Which design each number is, is not in any file found so far,
    # so for now one item per number, named by its number, to match them to the pictures in the preview.
    for n in range(1, SOCK_TYPES + 1):
        texture = SOCK_PICTURES.get(n, '')
        if texture and texture not in pictures:
            texture = ''
        name = SOCK_NAMES.get(n) or ((_title(texture, 'SOCK_STANCE_') + ' Socks') if texture else f'Socks Style {n}')
        items[SOCK_BASE + n] = dict(
            name=name, type_id=2, rarity_id=4, texture_name=texture,
            style_name='', slot_type_id=SOCK_SLOT, slot_type_name='Socks', sock_type_id=n, brand_id=-1,
            is_official=1, servoy_equipment_id=-1, description=f'Sock style {n}. Equip these socks in Diamond Dynasty.')
        site = site_socks.get(n)
        if site:
            items[SOCK_BASE + n].update({k: v for k, v in site.items() if k != 'uuid'})
            if not site.get('texture_name') or (n in GAME_PICTURE_FIRST and texture):
                items[SOCK_BASE + n]['texture_name'] = texture
    for n, texture in enumerate(sorted(p for p in pictures if p.startswith('ICON_') and p.endswith('_LG'))):
        items[ICON_BASE + n] = dict(name=_title(texture, 'ICON_', '_LG') + ' Icon', type_id=7, rarity_id=4,
                                    texture_name='', texture_name_lg=texture, sub_category_id=10005,
                                    category_id=0, unlock_id=0, unlock_id2=0)
    for n, texture in enumerate(sorted(p for p in pictures if p.startswith('PROFILEBANNER_') and p.endswith('_SM'))):
        items[BANNER_BASE + n] = dict(name=_title(texture, 'PROFILEBANNER_', '_SM') + ' Banner', type_id=7,
                                      rarity_id=4, texture_name='', texture_name_sm=texture, sub_category_id=10006,
                                      category_id=0, unlock_id=0, unlock_id2=0)
    _CACHE[key] = items
    return items


SPECIAL = {'Bat': lambda f: f.get('slot_type_id') == BAT_SLOT, 'Socks': lambda f: f.get('slot_type_id') == SOCK_SLOT,
           'Icons': lambda f: f.get('sub_category_id') == 10005, 'Banners': lambda f: f.get('sub_category_id') == 10006}


def full(item, fields):
    return dict(fields, id=item, item_id=item, uuid=f'00000000-0026-4000-8000-{item:012d}', captained=0,
                quick_sell_value=0, game_mode='DD', is_live_set=0, quantity=1, no_sell=1, is_new=0)


def listing(romfs, kind, special=None):
    """The owned cosmetics of one filter_type ('Equipment' or 'Unlockable'), optionally one filter_special."""
    type_id = {'Equipment': 2, 'Unlockable': 7}.get(kind)
    if special in (None, '', 'Default', 'All'):
        test = lambda f: True
    else:
        test = SPECIAL.get(special)
        if test is None:   # e.g. Stadium Sounds, Home Run Calls: nothing yet
            return []
    return [full(item, fields) for item, fields in sorted(catalogue(romfs).items())
            if fields['type_id'] == type_id and test(fields)]


# ---- the game's item catalog ----------------------------------------------------------------------------------------
# An equipped bat or socks reaches the players only through the game's item catalog: the game setup reader
# (arena_team.view_by_team, main+0x9174e0) looks <arena_team item_slot_0 / item_slot_14> up there (main+0xd254e0), and
# so does the Team Equipment preview. Offline that catalog is the install's FRONTEND/RTTS/INVENTORYDATA.XML (Fastball
# answers inventory.client "not modified"). The equipment items are added to it between two marker comments, the way
# Fastball's own Road to the Show equipment tool adds its items (its block is left alone); the original is kept beside
# it as INVENTORYDATA.XML.dd-orig, and game/romfs_list.tsv gets the new size.
MARK = 'diamond-dynasty-equipment'
CATALOG_KEYS = ('brand_id', 'description', 'id', 'is_new', 'is_official', 'name', 'rarity_id', 'servoy_equipment_id',
                'slot_type_id', 'sock_type_id', 'style_name', 'texture_name', 'type_id')


def _quote(value):
    from xml.sax.saxutils import quoteattr
    return quoteattr(str(value))


def catalog_lines(romfs):
    lines = []
    for item, fields in sorted(catalogue(romfs).items()):
        if fields['type_id'] != 2:
            continue
        row = dict(fields, id=item, is_new=0)
        row.update(name=plain(row['name']), description=plain(row.get('description', '')))
        lines.append('\t\t<item ' + ' '.join(f'{k}={_quote(row[k])}' for k in CATALOG_KEYS) + '/>')
    return lines


def install_catalog(romfs, log=print, enabled=True):
    """Put the equipment into INVENTORYDATA.XML (or take it out when there is none to add). -> items in the file."""
    import os
    path = Path(romfs) / 'FRONTEND' / 'RTTS' / 'INVENTORYDATA.XML'
    try:
        raw = path.read_bytes()
    except OSError as e:
        log(f'diamond dynasty: equipment catalog not changed ({e})')
        return 0
    text = raw.decode('utf-8')
    start, end = f'<!-- {MARK} start -->', f'<!-- {MARK} end -->'
    if start in text and end in text:
        a = text.rindex('\n', 0, text.index(start)) + 1
        b = text.index('\n', text.index(end)) + 1
        text = text[:a] + text[b:]
    lines = catalog_lines(romfs) if enabled else []
    if lines:
        i = text.rindex('</items>')
        i = text.rindex('\n', 0, i) + 1
        block = f'\t\t{start}\r\n' + ''.join(line + '\r\n' for line in lines) + f'\t\t{end}\r\n'
        text = text[:i] + block + text[i:]
    data = text.encode('utf-8')
    if data == raw:
        log(f'diamond dynasty: equipment catalog: {len(lines)} items in {path.name} (unchanged)')
        return len(lines)
    backup = path.with_name(path.name + '.dd-orig')
    if not backup.exists():
        backup.write_bytes(raw)
    tmp = path.with_name(path.name + '.dd-new')
    tmp.write_bytes(data)
    os.replace(tmp, path)
    _sync_index(Path(romfs), path)
    log(f'diamond dynasty: equipment catalog: {len(lines)} items in {path.name}')
    return len(lines)


def _sync_index(romfs, path):
    """game/romfs_list.tsv (size, offset, /PATH per line): the new size of path, as Fastball's equipment tool keeps it."""
    import os
    tsv = romfs.parent / 'romfs_list.tsv'
    if not tsv.exists():
        return
    rel = '/' + path.relative_to(romfs).as_posix().upper()
    lines = tsv.read_text(encoding='utf-8', newline='').split('\n')
    size = str(path.stat().st_size)
    changed = False
    for i, line in enumerate(lines):
        p = line.split('\t')
        if len(p) == 3 and p[2].rstrip('\r').upper() == rel and p[0] != size:
            p[0] = size
            lines[i] = '\t'.join(p)
            changed = True
    if changed:
        tmp = tsv.with_name(tsv.name + '.dd-new')
        tmp.write_text('\n'.join(lines), encoding='utf-8', newline='')
        os.replace(tmp, tsv)
