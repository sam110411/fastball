"""Fastball port: Diamond Dynasty equipment and unlockables, built from the player's own game files.

show26-pc serves only a few stand-in cosmetics; online, the publisher sends the whole catalogue. With
"unlock_all_cosmetics" on, every item listed here is owned; without it, what packs and rewards gave (owned()).

  Bat skins: PS4/CHARACTERS/MASTERFILES/ACCESSORIES/ACCMODELS_BATSKINS.CSV (row n: skin n, style_<113+n>) and
             ACCPARTS_BATSKINS.CSV (its colour map, batskin_<name>-color). The item's texture_name is BATSKIN_<NAME>,
             the picture CROSS/LIVE/BATSKIN_<NAME>.WEBP. slot_type_id 0 (Bat).
  Socks:     one item per CROSS/LIVE/SOCK_STANCE_*.WEBP, slot_type_id 14 (Socks). sock_type_id is a guess (the
             picture's place in name order); THESHOW26 is 0, as in Fastball's Road to the Show equipment tool.
  Icons:     CROSS/LIVE/ICON_*.WEBP, unlockable sub category 10005. The card shows texture_name_lg; equipping one hands
             its texture_name to the server (profile_state.py), and the menus add _LG to that where they need it.
  Banners:   CROSS/LIVE/PROFILEBANNER_*.WEBP, unlockable sub category 10006. The card shows texture_name_sm; the
             equipped name is texture_name, and the menus take _SM off that. Both only as theshow.com lists them
             (dd_looks.py). The card's menu offers to equip an item by its category_name and sub_category_name.
  Uniforms:  one item per uniform of FRONTEND/UNIFORMS/MLBUNIS.JSON shown in menus (hideInFE 0) or in SDS's shop,
             unlockable sub category 10008 (theshow.com's uniform items). unlock_id is the team slot that owns it
             (gameid), unlock_id2 its MLBUNIS id, as show26-pc's uniform rewards (e.g. Mets alternate home 17 / 172).
             The picture is CROSS/LIVE/UNI_<TEAM>-<ASSET>.WEBP when there is one. The Uniform Selection screen asks
             inventory.view_collection {filter_type Unlockable, filter_special Uniforms}.

The item reader (main+0xd236f4) takes description, style_name, texture_name, is_official, brand_id, slot_type_id,
sock_type_id and servoy_equipment_id for equipment; main+0xd243ec takes unlock_id, unlock_id2, category_id,
sub_category_id, texture_name and sub_texture_name for unlockables.

  Stadium sounds: unlock_id is the "Unlockable Index" of the stadium effects bank NSW/AUDIO/STADIUMSFX (.KEY lists the
             samples, mostly "Unlockables\\<index> <name>.wav"; .CTL's unlockable events switch on the index, which
             gives the sample of the unnumbered ones). Category 10001 / sub category 10001, names from theshow.com's
             unlockable list (stadium_sounds()). The Audio Unlockables screen asks inventory.view_collection
             {filter_type Unlockable, filter_special Stadium Sounds}.
  Home run calls: the commentary bank NSW/AUDIO/PXP's "Unlockable For Approval" samples; unlock_id is the call's
             "Unlockable HR ID" (HR_IDS, from PXP.CTL). Sub category 10002 are the "No Doubt Home Run" rows, 10003
             the "Home Run" rows.
  The Audio Unlockables screen fills its rows from the game's item catalog (main+0xb5798c: type 7, category 10001,
  sub category 10001 / 10002 / 10003), so the audio items also go into INVENTORYDATA.XML (install_catalog).
"""
from pathlib import Path

import dd_looks

# Bat skins whose picture in CROSS/LIVE has another name than the skin's colour map (checked by hand, the last ten
# against the designs in NSW/OBJECTS/BATSKINS.TEX). Five have none and get one from dd_bat_pictures.py: seoulseries,
# nlbtribute, bristolspeedway, atlbristol and cinbristol.
PICTURE_ALIASES = {
    'CATBAT': 'CAT_BAT', 'SWEETHEART': 'SWEATHEART', 'LSPROPRIMEEDLC44': 'LS_EDLC44', 'LSLOUGERHIG': 'LSLOUGEHRIG',
    'MARUCCIGUITAR': 'GUITAR', 'MARUCCIGEARS': 'GEARS', 'CLEVELANDGUARDIANS': 'CLEVELANDINDIANS',
    'OAKLANDATHLETICS': 'ATHLETICS', 'LSMLBPROPRIMEVLAD': 'LSMLBPROPRIMEVG27VLADIMARGUERREROJR',
    'KINGSALSTRTO': 'KINGSAL_STRONGERTOGETHER', 'KINGSALHTC': 'KINGSAL_HEADINCLOUDS', 'KINGSALMB': 'KINGSAL_MONEYBEAR',
    'KINGSALOH': 'KINGSAL_OLDHABITS', 'SOEPHASEONE': 'SOEPHASEONETATER', 'LONDONSERIES': 'MLBLONDONSERIES2023',
    'CITYCONNECTPHP': 'CITYCONNECTPHI', 'CITYCONNECTMTS': 'CITYCONNECTNYM', 'CITYCONNECTTBR': 'CITYCONNECTTB',
    'NINEXCLUSIVE': 'NSWEXCLUSIVE', 'CITYCONNECTKS2026': 'CITYCONNECTKC2026',
    'SIXSTAR': 'BAT3_LS_SIXSTAR', 'PATRIOT': 'BAT3_LS_PATRIOT', 'BELLINGER': 'BAT3_LS_BELLINGER',
    'YELICH': 'BAT3_LS_YELICH', 'JONES': 'LS_TACO', 'TRINITYSTAR': 'STAR', 'AMERICANFLAG': 'WETHEPEOPLE',
    'AQUARIUM': 'SEADEPTHS', 'OPENINGDAY': 'JETSTAR', 'STARSANDSTRIPES': 'BAT3_LS_SUPRA',
}
BAT_BASE, SOCK_BASE, ICON_BASE, BANNER_BASE, UNIFORM_BASE = 860000, 861000, 862000, 864000, 870000
SOUND_BASE, SOUND_CATEGORY = 873000, 10001
HR_RESULT_BASE, HIT_CALL_BASE, HR_RESULT_SUB, HIT_CALL_SUB = 874000, 875000, 10003, 10002
UNIFORM_CATEGORY, UNIFORM_SUB = 10004, 10008
LOOKS_CATEGORY = 10002
# The Negro Leagues uniforms of SDS's Diamond Dynasty, which the game's list keeps out of its menus. {number: (the
# club's, picture, SDS's name)}
NEGRO_LEAGUES = {
    1038: (170, 'UNI_CHIG-HOME', 'Chicago American Giants Home'),
    1090: (170, 'UNI_CHIG-AWAY', 'Chicago American Giants Road'),
    1039: (170, 'UNI_CHIG-ALTH', 'Chicago American Giants Alternate Home'),
    1091: (170, 'UNI_CHIG-ALTA', 'Chicago American Giants Alternate Road'),
    1036: (171, 'UNI_KCAN-HOME', 'Kansas City All Nations Home'),
    1037: (171, 'UNI_KCAN-AWAY', 'Kansas City All Nations Road'),
    1034: (172, 'UNI_HILL-HOME', 'Hilldale Athletic Club Home'),
    1035: (172, 'UNI_HILL-AWAY', 'Hilldale Athletic Club Road'),
    1092: (173, 'UNI_KCM-HOME', 'Kansas City Monarchs Home'),
    1094: (173, 'UNI_KCM-AWAY', 'Kansas City Monarchs Road'),
    1093: (173, 'UNI_KCM-ALTH', 'Kansas City Monarchs Alternate Home'),
    1095: (173, 'UNI_KCM-ALTA', 'Kansas City Monarchs Alternate Road'),
    1129: (174, 'UNI_NLB-BIRM-DDHMBLKB', 'Birmingham Black Barons Home 1945'),
    1133: (174, 'UNI_NLB-BIRM-DDALTBB2', 'Birmingham Black Barons Road 1948'),
    1102: (176, 'UNI_HOMS-DDHOME', 'Homestead Grays Home 1935'),
    1105: (176, 'UNI_HOMS-DDAWAY', 'Homestead Grays Road 1935'),
    1103: (176, 'UNI_HOMS-DDALTH', 'Homestead Grays Alternate Home 1935'),
    1104: (176, 'UNI_HOMS-DDHM39', 'Homestead Grays Home 1939'),
    1108: (177, 'UNI_WASH-DDHOME', 'Washington Homestead Grays Home 1944'),
    1109: (177, 'UNI_WASH-DDAWAY', 'Washington Homestead Grays Road 1944'),
    1113: (178, 'UNI_INDI-DDHOME', 'Indianapolis Clowns Home 1951'),
    1115: (178, 'UNI_INDI-DDALTH', 'Indianapolis Clowns Home 1953'),
    1114: (178, 'UNI_INDI-DDAWAY', 'Indianapolis Clowns Road 1952'),
    1120: (179, 'UNI_PITT-DDHOME', 'Pittsburgh Crawfords Home 1932'),
    1121: (179, 'UNI_PITT-DDALTH1', 'Pittsburgh Crawfords Home 1935'),
    1122: (179, 'UNI_PITT-DDALTH2', 'Pittsburgh Crawfords Home 1938'),
    1123: (179, 'UNI_PITT-DDALTH3', 'Pittsburgh Crawfords Home 1944'),
    1126: (180, 'UNI_NEWK-DDHOME', 'Newark Eagles Home 1946'),
    1127: (180, 'UNI_NEWK-DDAWAY', 'Newark Eagles Road 1942'),
    1139: (181, 'UNI_STLS-DDHOME', 'St. Louis Stars 1931 Home'),
    1138: (181, 'UNI_STLS-DDAWAY', 'St. Louis Stars 1931 Road'),
    1136: (182, 'UNI_DETS-DDHOME', 'Detroit Stars 1920 Home'),
    1137: (182, 'UNI_DETS-DDAWAY', 'Detroit Stars 1921 Road'),
    1145: (184, 'UNI_BALT-DDHOME', 'Baltimore Elite Giants 1941 Home'),
    1147: (184, 'UNI_BALT-DDAWAY', 'Baltimore Elite Giants 1941 Road'),
    2248: (184, 'UNI_BALT-DDALTH', 'Baltimore Elite Giants ALT Home'),
    2249: (184, 'UNI_BALT-DDALTA', 'Baltimore Elite Giants ALT Road'),
}
# The parks that are items in Diamond Dynasty: {picture: the game's number}.
PARKS = {f'STADIUM_{name}': number for number, name in enumerate((
    'SHIBE_PARK', 'CROSLEY_FIELD', 'FORBES_FIELD', 'SPORTSMANS_PARK', 'POLO_GROUNDS', 'GRIFFITH_STADIUM',
    'YANKEE_STADIUM_OLD', 'SHEA_STADIUM', 'HUBERT_H_HUMPHREY', 'OLD_MIAMI', 'OLD_ATLANTA', 'OLD_TEXAS', 'KINGDOME',
    '', 'FIELD_OF_DREAMS', 'SPEEDWAY', 'TOKYO_DOME', 'ESTADIO_HIRAM_BITHORN', 'COMISKEY_PARK_NLB', 'FORBES_FIELD_NLB',
    'MUEHLEBACH_FIELD_NLB', 'SOUTHSIDE_PARK_NLB', 'BUSH_STADIUM_NLB', 'HILLDALE_PARK_NLB', 'GREENLEE_FIELD_NLB',
    'RICKWOOD_FIELD_NLB', 'RUPPERT_STADIUM_NLB', 'MACK_PARK_NLB', 'TERRAPIN_PARK_NLB'), 54) if name}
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
# The pictures of the audio items' cards.
SOUND_PICTURES = {SOUND_CATEGORY: 'UNLOCKABLE_STADIUMSOUNDS', HIT_CALL_SUB: 'UNLOCKABLE_NODOUBT',
                  HR_RESULT_SUB: 'UNLOCKABLE_HOMERUN'}
_CACHE = {}
_INDEX = {}         # by romfs: {the game's picture of an item, or its name: item id}
_BARE = {}          # by romfs: {bat skin without a picture: item id}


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
    """(bats by game picture or name, socks by style, textures): the site's item fields for each game bat skin picture
    and sock style it was matched to, those of the makers' bats by their names, and [(texture name, id, webp path)] for
    the pictures to put into the game's texture cache. Empty when fetch-cosmetics.bat has not been run."""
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
                   brand=plain(html.unescape(item.get('brand') or '')), rarity_id=RARITY_IDS.get(item.get('rarity'), 4))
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
    for uuid, item in items.items():
        if item.get('slot') == 'Bat' and uuid not in match:
            named = fields(uuid)
            bats[named['name']] = named
    by_name = {html.unescape(i.get('name') or '').strip(): u for u, i in items.items() if i.get('slot') == 'Socks'}
    for style, name in SOCK_SITE.items():
        uuid = by_name.get(html.unescape(name))
        if uuid:
            socks[style] = fields(uuid)
    return bats, socks, textures


def bat_name(bat):
    """What a bat skin is called and whose bat it is."""
    import dd_bat_names
    return dd_bat_names.BAT_NAMES.get(bat) or bat.title(), dd_bat_names.maker(bat)


def bare_bats(romfs):
    """{bat skin without a picture: (the name for one, item id)}."""
    catalogue(romfs)
    return {bat: (site_texture_name(bat), item) for bat, item in _BARE.get(str(romfs), {}).items()}


def brands(romfs):
    """{brand in small letters: (id, name with its ^r^)} of the install's item catalog."""
    import re
    try:
        text = (Path(romfs) / 'FRONTEND' / 'RTTS' / 'INVENTORYDATA.XML').read_text(encoding='utf-8')
    except OSError:
        return {}
    return {name.replace('^r^', '').strip().lower(): (int(number), name)
            for number, name in re.findall(r'<brand id="(\d+)" name="([^"]*)"', text)}


def site_rarities(sub):
    """{name: rarity id} of one kind of unlockable on theshow.com."""
    import html
    import json
    try:
        rows = json.loads((SITE / 'unlockable.json').read_text(encoding='utf-8'))
        return {plain(html.unescape(row.get('name') or '')): RARITY_IDS.get(row.get('rarity'), 4) for row in rows
                if row.get('sub_category_id') == sub}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def catalogue(romfs):
    """{item id: fields} for every cosmetic the install has. Read once per romfs."""
    if romfs is None:
        return {}
    key = str(romfs)
    if key in _CACHE:
        return _CACHE[key]
    items = {}
    pictured = {}
    bare = {}
    makers = brands(romfs)

    def maker(name):
        known = next((brand for brand in makers if f'{brand} '.startswith(f'{name.lower()} ')), '')   # Birdman (Bats)
        return dict(zip(('brand_id', 'brand_name'), makers.get(known, (-1, ''))))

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
            skin, bat = int(bits[2]), parts[bits[5]].removeprefix('batskin_').removesuffix('-color')
            own, alias = f'BATSKIN_{bat.upper()}', PICTURE_ALIASES.get(bat.upper(), '')
            texture = next((picture for picture in (own, f'BATSKIN_{alias}', alias) if picture in pictures), '')
            name, brand = bat_name(bat)
            site = site_bats.get(texture) or site_bats.get(name, {})
            if not texture and 'texture_name' not in site:
                bare[bat] = BAT_BASE + skin
            items[BAT_BASE + skin] = dict(
                name=name, type_id=2, rarity_id=4, texture_name=texture or site_texture_name(bat),
                style_name=bits[9], slot_type_id=BAT_SLOT, slot_type_name='Bat', sock_type_id=-1,
                is_official=1, servoy_equipment_id=BAT_SKIN_STYLE + skin,
                description='Equip this bat skin in Diamond Dynasty.', **maker(site.get('brand', brand)))
            items[BAT_BASE + skin].update({k: v for k, v in site.items() if k not in ('uuid', 'brand')})
            pictured[texture or own] = BAT_BASE + skin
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
            style_name='', slot_type_id=SOCK_SLOT, slot_type_name='Socks', sock_type_id=n, **maker('Stance'),
            is_official=1, servoy_equipment_id=-1, description=f'Sock style {n}. Equip these socks in Diamond Dynasty.')
        pictured[texture] = SOCK_BASE + n
        site = site_socks.get(n)
        if site:
            items[SOCK_BASE + n].update({k: v for k, v in site.items() if k not in ('uuid', 'brand')})
            if not site.get('texture_name') or (n in GAME_PICTURE_FIRST and texture):
                items[SOCK_BASE + n]['texture_name'] = texture
    for base, prefix, end, sub, tab, names in zip((ICON_BASE, BANNER_BASE), ('ICON_', 'PROFILEBANNER_'), ('_LG', '_SM'),
                                                  (10005, 10006), ('Icons', 'Banners'), dd_looks.names()):
        for n, texture in enumerate(sorted(p for p in pictures if p.startswith(prefix) and p.endswith(end))):
            name, rarity = names.get(texture.removeprefix(prefix).removesuffix(end), ('', 0))
            if name:
                items[base + n] = dict(name=plain(name), type_id=7, rarity_id=rarity,
                                       texture_name=texture if end == '_SM' else texture.removesuffix(end),
                                       category_id=LOOKS_CATEGORY, category_name='Universal Profile',
                                       sub_category_id=sub, sub_category_name=tab, unlock_id=0, unlock_id2=0,
                                       **{f'texture_name{end.lower()}': texture})
                pictured[texture] = base + n
    site_names = {name.lower(): (name, rarity) for name, rarity in site_rarities(UNIFORM_SUB).items()}
    for uni in uniforms(romfs):
        art, name = uniform_art(uni, pictures), uniform_name(uni)
        if uni['id'] in NEGRO_LEAGUES:
            _, art, name = NEGRO_LEAGUES[uni['id']]
        art, name = SPECIAL_UNIFORMS.get(uni['id'], (art, name))
        minor = str(uni.get('uniform_path')).startswith('AA')
        name, rarity = site_names.get(plain(name).lower(), (name, 2 if minor else 4))
        items[UNIFORM_BASE + uni['id']] = dict(
            name=name, type_id=7, rarity_id=rarity, texture_name=art, sub_texture_name=art,
            category_id=UNIFORM_CATEGORY, sub_category_id=UNIFORM_SUB, unlock_id=uni['gameid'], unlock_id2=uni['id'],
            description='Equip this uniform in Diamond Dynasty.')
        pictured.setdefault(art, UNIFORM_BASE + uni['id'])
    for index, fields in stadium_sounds(romfs).items():
        items[SOUND_BASE + index] = dict(fields, type_id=7, category_id=SOUND_CATEGORY, sub_category_id=SOUND_CATEGORY,
                                         unlock_id=index, unlock_id2=0, texture_name='', sub_texture_name='',
                                         description='Play this sound in your ballpark in Diamond Dynasty.')
    for sub, base in ((HR_RESULT_SUB, HR_RESULT_BASE), (HIT_CALL_SUB, HIT_CALL_BASE)):
        for number, fields in home_run_calls(romfs).get(sub, {}).items():
            items[base + number] = dict(fields, type_id=7, category_id=SOUND_CATEGORY, sub_category_id=sub,
                                        unlock_id=number, unlock_id2=0, texture_name='', sub_texture_name='',
                                        description='The announcer calls your home runs with this in Diamond Dynasty.')
    pictured.update((fields['name'], item) for item, fields in items.items())
    pictured.pop('', None)
    _INDEX[key] = pictured
    _BARE[key] = bare
    _CACHE[key] = items
    return items


def like(romfs, *pictures):
    """The id of the install's item with one of these pictures or names, or None."""
    catalogue(romfs)
    index = _INDEX.get(str(romfs), {})
    return next((index[picture] for picture in pictures if picture in index), None)


_UNIS = {}
MINI_SEASONS = 'MINIS/'         # the folder of its CPU clubs' uniforms: in SDS's shop, but hidden in the game's list
# Where the game's list of uniforms calls a club or a uniform otherwise than SDS's shop.
UNIFORM_CLUBS = {
    'St Louis Cardinals': 'St. Louis Cardinals', 'Sacramento Athletics': 'Athletics', 'Czech Republic': 'Czechia',
    'Worcestor Red Sox': 'Worcester Red Sox', 'Albeuquerque Isotopes': 'Albuquerque Isotopes', 'Columbia': 'Colombia',
    'Taipei': 'Chinese Taipei', 'United States': 'USA', 'Dominican Rep': 'Dominican Republic',
    'Frisco Rough Riders': 'Frisco RoughRiders', 'Midland Rock Hounds': 'Midland RockHounds',
    'Akron Rubberducks': 'Akron RubberDucks', 'Pasture Retired': 'New York Yankees'}
# Whose pictures go by another name than their uniforms: some of a club's, or all of those in a folder.
UNIFORM_PICTURES = {'ATH': 'ATHLETICS', 'LAA': 'ANGELS', 'LAD': 'DODGERS', 'MIN': 'TWINS', 'SF': 'GIANTS',
                    'RET': 'JETER'}
UNIFORM_FOLDERS = {
    'AAA/COL': 'COLUMBUS', 'AA/BOW': 'BOW', 'AA/MIS': 'MIS', 'AA/TNS': 'TNS',
    'MINIS/CAIRO': 'CAI', 'MINIS/LICHT': 'LIW', 'MINIS/LIMA': 'LIM', 'MINIS/LONDON': 'LON', 'MINIS/NEWORL': 'NOP',
    'MINIS/SEOUL': 'SS', 'MINIS/TOKYO': 'TOK'}
# {number: (picture, SDS's name)}
SPECIAL_UNIFORMS = {
    530: ('UNI_FUTURES-AL', 'American League All-Star Futures Game'),
    533: ('UNI_FUTURES-NL', 'National League All-Star Futures Game'),
    655: ('UNI_KOTH-HOME', 'King of the Swing'),
    789: ('UNI_LIGHTNING-HOME', 'Lightning Home'),
    790: ('UNI_MOONSHOT', 'Moonshot'),
    792: ('UNI_3PCSUIT', '3-Piece Suit'),
    796: ('UNI_LIGHTNING-AWAY', 'Lightning Road'),
    798: ('UNI_STARSSTRIPES-HOME', 'Stars & Stripes'),
    815: ('UNI_SHARK-HOME', 'Shark'),
    816: ('UNI_JESTER-HOME', 'Jester'),
    818: ('UNI_HOLIDAY-HOME', 'Holiday'),
    819: ('UNI_CHICKEN-HOME', 'Birds'),
    906: ('UNI_LAD-CC1H', 'Los Angeles Dodgers City Connect 2021'),
    1348: ('UNI_MIS-ALTH', 'Columbus Clingstones Home Alternate'),
}
UNIFORM_KINDS = {'MLB July 4th': '2026 4th of July', 'Field of Dreams 26': 'Field of Dreams',
                 'Alternate 2 OP': 'Alternate 2 Orange Pants', 'Away': 'Road'}
# What the minor league clubs call themselves on their Copa de la Diversion uniforms, by their folders.
COPAS = dict(club.split('=') for club in (
    'ABQ=Mariachis de Nuevo Mexico|AKR=Perros Calientes de Akron|ALT=Peces Dorados de Altoona|'
    'AMA=Pointy Boots de Amarillo|ARK=Diamantes de Arkansas|BOW=Cangrejos Fantasmas de Chesapeake|BUF=Luces de Buffalo|'
    'CC=Corpus Christi Dia de Los Hooks|CHA=Montanas de Chattanooga|DUR=Toros Bravos de Durham|ELP=El Paso Matachines|'
    'ERI=Erie Pinatas|FRI=Quesos de Frisco|GWN=Xolos de Gwinnett|HBG=Playeros de Harrisburg|HFD=Chivos de Hartford|'
    'IOW=Demonios de Des Moines|LHV=Lehigh Valley Coquis|LOU=Murcielagos de Louisville|LV=Las Vegas Reyes de Plata|'
    'MEM=Memphis Musica|MID=Midland Amigos|NAS=Vihuelas de Nashville|NOR=Caballitos del Mar de Norfolk|'
    'OKC=Cielo Azul de Oklahoma City|PNS=Pensacola Pok-Ta-Pok|RCT=Lunaticos de Rocket City|REA=Luchadores de Reading|'
    'RIC=Ardillas Voladoras de Richmond|RR=Chupacabras de Round Rock|SA=Flying Chanclas de San Antonio|'
    'SAC=Dorados de Sacramento|SL=Abejas del Lago Salado|SOM=Zorros de Somerset|STP=Santos de San Pablo|'
    'SUG=Payasos del Rodeo de Sugar Land|SWB=Vejigantes|SYR=Congueros de Syracuse|TAC=Familia de Tacoma|'
    'WCH=Tumba Vacas de Wichita|WOR=Wepas de Worcester').split('|'))


def uniform_art(uni, pictures):
    """The picture of a uniform in the game's files, or ''. Costumes ("chicken/home") have theirs without a club, and
    colleges none: two share the letters of a club. An "Alternate 1" was "Theme 1" when its picture was made."""
    club, kind, folder = uni['teamabb'], str(uni['assetname']).upper(), str(uni.get('uniform_path'))
    if folder.startswith('NCAA/'):
        return ''
    names = (f'UNI_{UNIFORM_FOLDERS.get(folder)}-{kind}', f'UNI_{club}-{kind}',
             f'UNI_{UNIFORM_PICTURES.get(club)}-{kind}', f'UNI_{club}-THM1' if kind == 'ALT1' else '',
             f"UNI_WBC_{club}_{'HOME' if uni.get('home_away') else 'AWAY'}",
             f"UNI_{kind.replace('/', '-')}", f"UNI_{kind.partition('/')[0]}")
    return next((name for name in names if name in pictures), '')


def uniform_name(uni):
    """SDS's name of a uniform out of the game's list."""
    club, kind = uni.get('teamname') or uni['teamabb'], uni.get('dpy_name') or uni['assetname']
    kind = UNIFORM_KINDS.get(kind, 'Alternate' + kind[3:] if kind.startswith('Alt ') else kind)
    if uni['teamabb'] == 'AD':                          # the costumes: "Actor Dudes", "Journey On Fire"
        return kind.removeprefix('Journey ').removeprefix('Jouney ')
    if kind == 'Copa':
        return f"{COPAS.get(str(uni.get('uniform_path')).rpartition('/')[2], club)} - Copa de la Diversion"
    half = club[:len(club) // 2]
    if club == f'{half} {half}':                        # "Japan Japan": the World Baseball Classic's
        return f'WBC Team {UNIFORM_CLUBS.get(half, half)} {kind}'
    if club == 'Cleveland Guardians' and kind[-4:].isdecimal() and kind[-4:] < '2022':
        club = 'Cleveland'
    return ' '.join(f'{UNIFORM_CLUBS.get(club, club)} {kind}'.split())


def uniforms(romfs):
    """The uniforms of the install's FRONTEND/UNIFORMS/MLBUNIS.JSON that menus or SDS's shop show, in file order."""
    key = str(romfs)
    if key not in _UNIS:
        import json
        try:
            path = Path(romfs) / 'FRONTEND' / 'UNIFORMS' / 'MLBUNIS.JSON'
            rows = json.loads(path.read_bytes().decode('utf-8-sig')).get('uniforms', [])
        except (OSError, ValueError, AttributeError):
            rows = []
        _UNIS[key] = [u for u in rows if isinstance(u, dict) and isinstance(u.get('id'), int)
                      and isinstance(u.get('gameid'), int) and u.get('teamabb')
                      and (not u.get('hideInFE') or u['id'] in NEGRO_LEAGUES
                           or str(u.get('uniform_path')).startswith(MINI_SEASONS))]
    return _UNIS[key]


def wardrobe(romfs, club):
    """What a uniform choice pack offers: the club's throwback and alternate uniforms, the home ones first, without City
    Connect and those of special days."""
    import re
    rows = [uni for uni in uniforms(romfs) if uni['gameid'] == club
            and re.match('tb|alt(?!ws)|hmred', uni['assetname'], re.IGNORECASE)]
    return [UNIFORM_BASE + uni['id'] for uni in
            sorted(rows, key=lambda uni: (not uni.get('home_away'), uniform_name(uni)))]


# theshow.com sells some stadium sounds under other names than the game's sample (matched by hand from the names, not
# yet by ear; the game index of each). The rest match by name.
SOUND_SITE_NAMES = {
    'Apple Bite': 29, 'Bubbles': 116, 'Car Brakes': 104, 'Car Horn': 4, 'Cartoon Bird Dizzy': 105,
    "Cartoon Run 'N' Scoot": 75, 'Cartoon Running on Air': 76, 'Cartoon Stumble Run': 106, 'Chipmunk Laugh': 108,
    'Church Bell': 7, 'Clock Ticking': 110, 'Clown Car': 73, 'Danger!': 49, 'Dive Bomber': 98, 'Dolphin Laugh': 114,
    'Donkey Laugh': 113, 'Drinking Water': 127, 'Drum Drone': 34, 'Game Over Horn': 16, 'Gigantism!': 139,
    'Glass Shattering': 53, 'Goal Horn': 27, 'Goat': 20, 'Headshot': 38, 'Heartbeat': 88, 'Jackpot': 2,
    'Just A Bit Outside': 132, 'Liberty Bell': 30, 'Liquid Pour': 100, 'Loon': 19, 'Ole': 50, 'Organ': 11,
    'Painful Scream': 33, 'Phone Call Sir': 90, 'Pirate': 23, 'Race Car': 10, 'Rattlesnake': 15, 'Razzberry': 124,
    'Shining Metal': 42, 'Sizzle': 9, 'Spring': 55, 'Suspense': 126, 'Swish': 70, "That'll Do, Pig": 143,
    'Tires Skid': 103, 'Was That You?': 117, 'Werewolf Howl': 101, 'Womp Womp Womp': 40, 'Yeehaw': 125,
    "You're Killing Me, Smalls!": 133}
_SOUNDS = {}


def _sound_key(text):
    import re
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', re.sub(r'_v\d.*$|_\d+$', '', text))
    return re.sub(r'[^a-z0-9]', '', text.lower())


def sound_files(romfs):
    """{unlockable index: sample file name} of the stadium effects bank. Numbered files carry their index; the
    unnumbered ones come from the .CTL: the unlockable events' switch on "Unlockable Index" (a table of (u16
    offset, u16 index) pairs, then one record per index starting 03 40 FE 05, the sample after 04 00 02 00 01 00)."""
    import re
    import struct
    audio = Path(romfs) / 'NSW' / 'AUDIO'
    try:
        key = (audio / 'STADIUMSFX.KEY').read_bytes().decode('cp1252')
        ctl = (audio / 'STADIUMSFX.CTL').read_bytes()
    except OSError:
        return {}
    samples = {int(v): f for v, f in re.findall(r'<SAMPLEFILE value="(\d+)">Unlockables\\([^<]*)</SAMPLEFILE>', key)}
    out = {}
    for sample, name in samples.items():
        m = re.match(r'(\d+)[ _](.+)\.wav$', name, re.I)
        if m:
            out[int(m.group(1))] = m.group(2)
    by_sample = {}
    for i in range(0, len(ctl) - 12, 2):
        if struct.unpack_from('<HHH', ctl, i + 2)[::2] != (1, 2):
            continue
        keys = []
        while i + 4 * len(keys) + 4 <= len(ctl):
            k = struct.unpack_from('<H', ctl, i + 4 * len(keys) + 2)[0]
            if keys and not keys[-1] < k <= keys[-1] + 8:
                break
            keys.append(k)
        if len(keys) < 50:
            continue
        pos, records = i + 4 * len(keys), []
        while len(records) < len(keys):
            pos = ctl.find(b'\x03\x40\xfe\x05', pos)
            j = ctl.find(b'\x04\x00\x02\x00\x01\x00', pos) if pos >= 0 else -1
            if j < 0:
                break
            records.append(struct.unpack_from('<H', ctl, j + 6)[0])
            pos += 4
        pairs = dict(zip(keys, records))
        agree = sum(1 for k, v in pairs.items()
                    if k in out and samples.get(v, '').split(' ', 1)[0].split('_', 1)[0] == str(k))
        if len(records) == len(keys) and agree >= 0.9 * sum(1 for k in pairs if k in out):
            by_sample = pairs
            break
    for index, sample in by_sample.items():
        if index not in out and sample in samples:
            out[index] = samples[sample].rsplit('.', 1)[0]
    return out


def stadium_sounds(romfs):
    """{unlockable index: {name, rarity_id}}: every stadium sound of the install, named as theshow.com sells it."""
    key = str(romfs)
    if key in _SOUNDS:
        return _SOUNDS[key]
    import html
    import json
    files = sound_files(romfs)
    by_key = {_sound_key(name): index for index, name in files.items()}
    try:
        site = [i for i in json.loads((SITE / 'unlockable.json').read_text(encoding='utf-8'))
                if i.get('category_id') == SOUND_CATEGORY and i.get('sub_category_id') == SOUND_CATEGORY]
    except (OSError, ValueError, TypeError, AttributeError):
        site = []
    out = {}
    for item in site:
        name = html.unescape(item.get('name') or '').strip()
        index = SOUND_SITE_NAMES.get(name, by_key.get(_sound_key(name)))
        if index in files and index not in out:
            out[index] = dict(name=plain(name), rarity_id=RARITY_IDS.get(item.get('rarity'), 2))
    known = {index: name for name, index in SOUND_SITE_NAMES.items()}
    for index, name in files.items():
        out.setdefault(index, dict(name=known.get(index) or plain(_title(_sound_key_title(name), '')), rarity_id=2))
    _SOUNDS[key] = dict(sorted(out.items()))
    return _SOUNDS[key]


# The commentary's "Unlockable HR ID" (0-99) of each unlockable home run call, by its sample: ('HC', n) is
# PBP_HC_HomeRun_AIO_Unlockable_<n>, ('HR', n) PBP_HRResult_Unlockable_<n>. Read from PXP.CTL's switches on the id:
# the Hit Call fragments hold ids 1-21 (8, 10, 18 and 21, the calls with a female-voice variant, in a nested switch),
# the HR Result fragments 22-56. Hit Call ids are the No Doubt Home Run rows (sub category 10002), the rest the Home
# Run rows (10003); the preview plays a No Doubt call from the Hit Call fragment, a Home Run call from HR Result.
# Left out, because they never played in testing: 1 (HC 1), 17 (HC 47) and 18 (HC 48), which the
# Override table doesn't have, and 21 (HRResult 34).
HR_IDS = {('HC', 2): 2, ('HC', 3): 3, ('HC', 4): 4, ('HC', 5): 5, ('HC', 7): 6, ('HC', 21): 7,
          ('HC', 22): 8, ('HC', 24): 9, ('HC', 25): 10, ('HC', 40): 11, ('HC', 41): 12, ('HC', 43): 13,
          ('HC', 44): 14, ('HC', 45): 15, ('HC', 46): 16, ('HC', 49): 19,
          ('HR', 46): 20, ('HR', 1): 22, ('HR', 2): 23, ('HR', 3): 24, ('HR', 4): 25, ('HR', 5): 28,
          ('HR', 6): 29, ('HR', 8): 31, ('HR', 16): 32, ('HR', 17): 33, ('HR', 18): 34, ('HR', 25): 36,
          ('HR', 30): 40, ('HR', 31): 41, ('HR', 32): 42, ('HR', 35): 43, ('HR', 36): 44, ('HR', 37): 45,
          ('HR', 38): 46, ('HR', 41): 47, ('HR', 43): 48, ('HR', 44): 49, ('HR', 45): 50, ('HR', 47): 51,
          ('HR', 50): 54, ('HR', 52): 56}
LAST_NO_DOUBT_ID = 21
# theshow.com's names, by HR id.
HR_SITE_NAMES = {
    'Adios Pelota!': 46, "And, That Baby's Gone!": 45, 'Bang': 33, "Big Dog's Gotta Eat!": 23,
    'Boom Goes The Dynamite!': 25, 'Booyea!': 24, 'Cannonball Coming!': 54, 'Crushed': 32, 'Free Bowl Of Soup': 51,
    'Go Away!': 48, 'Go Crazy Folks, Go Crazy!': 28, 'Gonna Leave A Mark': 49, 'Good Bye, Home Run!': 44,
    'Holy Toledo!': 40, "I Don't Believe What I Just Saw!": 29, "It's Outta Here!": 43, "It's Time To Get Ill": 56,
    'Just Like The Ex-Girlfriend': 22, 'Let Me Sleep': 50, 'See. You. Later!': 41, 'The Beast': 31, 'Too High': 36,
    'Voted Off': 34, 'You Can Kiss It Goodbye!': 42, "You're A Star": 47}
NO_DOUBT_SITE_NAMES = {
    'Boom Goes The Dynamite!': 13, 'Buh Bye': 16, 'Get up! Get Outta Here!': 12, 'I Got That Going For Me': 15,
    "It's Grand Salami Time!": 19, 'It... Is... GONE!': 6, 'Swung On And Belted!': 14, 'There It Goes... See Ya!': 5,
    'Van Down By The River': 20}
_CALLS = {}


def home_run_calls(romfs):
    """{sub category: {HR id: {name, rarity_id}}}: the commentary's unlockable home run calls whose sample is in the
    install's PXP.KEY, named as theshow.com sells them; calls the site doesn't sell are named from the line said."""
    key = str(romfs)
    if key in _CALLS:
        return _CALLS[key]
    import html
    import json
    import re
    try:
        text = (Path(romfs) / 'NSW' / 'AUDIO' / 'PXP.KEY').read_bytes().decode('cp1252')
    except OSError:
        text = ''
    said = {}
    for line, kind, number in re.findall(
            r'<SAMPLEFILE value="\d+" script="([^"]*)">[^<]*\\PBP_(HRResult|HC_HomeRun_AIO)_Unlockable_(\d+)\.wav<',
            text):
        hr = HR_IDS.get(('HR' if kind == 'HRResult' else 'HC', int(number)))
        if hr is not None:
            said.setdefault(hr, html.unescape(line))
    try:
        site = {(i.get('sub_category_id'), html.unescape(i.get('name') or '').strip()): i
                for i in json.loads((SITE / 'unlockable.json').read_text(encoding='utf-8'))
                if i.get('category_id') == SOUND_CATEGORY}
    except (OSError, ValueError, TypeError, AttributeError):
        site = {}
    out = {HR_RESULT_SUB: {}, HIT_CALL_SUB: {}}
    for sub, names in ((HR_RESULT_SUB, HR_SITE_NAMES), (HIT_CALL_SUB, NO_DOUBT_SITE_NAMES)):
        for name, hr in names.items():
            if hr in said:
                rarity = site.get((sub, name), {}).get('rarity')
                out[sub][hr] = dict(name=plain(name), rarity_id=RARITY_IDS.get(rarity, 2))
    named = set(out[HR_RESULT_SUB]) | set(out[HIT_CALL_SUB])
    for hr, line in said.items():
        if hr not in named:
            words = plain(line).split()
            sub = HIT_CALL_SUB if hr <= LAST_NO_DOUBT_ID else HR_RESULT_SUB
            out[sub][hr] = dict(name=' '.join(words[:6]) + ('...' if len(words) > 6 else ''), rarity_id=2)
    out = {sub: dict(sorted(calls.items())) for sub, calls in out.items()}
    _CALLS[key] = out
    return out


def _sound_key_title(name):
    import re
    return re.sub(r'([a-z])([A-Z])', r'\1 \2', re.sub(r'_v\d.*$|_\d+$', '', name.removeprefix('BS_')))


SPECIAL = {'Bat': lambda f: f.get('slot_type_id') == BAT_SLOT, 'Socks': lambda f: f.get('slot_type_id') == SOCK_SLOT,
           'Icons': lambda f: f.get('sub_category_id') == 10005, 'Banners': lambda f: f.get('sub_category_id') == 10006,
           'Uniforms': lambda f: f.get('sub_category_id') == UNIFORM_SUB,
           'Stadium Sounds': lambda f: (f.get('category_id'), f.get('sub_category_id')) == (SOUND_CATEGORY,) * 2,
           'Home Run Calls': lambda f: f.get('category_id') == SOUND_CATEGORY and f.get('sub_category_id') in (
               HR_RESULT_SUB, HIT_CALL_SUB)}


def card(item, fields):
    """An item's fields as the menus' cards take them."""
    fields = dict(fields, id=item, item_id=item, uuid=f'00000000-0026-4000-8000-{item:012d}', captained=-1,
                  quick_sell_value=0, game_mode='DD', is_live_set=0)
    if fields.get('category_id') == SOUND_CATEGORY:
        fields['texture_name'] = SOUND_PICTURES[fields['sub_category_id']]
    return fields


def full(item, fields):
    return dict(card(item, fields), quantity=1, no_sell=-1, is_new=0)


def listing(romfs, kind, special=None):
    """The cosmetics of one filter_type ('Equipment' or 'Unlockable'), optionally one filter_special."""
    type_id = {'Equipment': 2, 'Unlockable': 7}.get(kind)
    if special in (None, '', 'Default', 'All'):
        test = lambda f: True
    else:
        test = SPECIAL.get(special)
        if test is None:
            return []
    rows = [(item, fields) for item, fields in sorted(catalogue(romfs).items())
            if fields['type_id'] == type_id and test(fields)]
    if special in ('Icons', 'Banners'):
        rows.sort(key=lambda row: row[1]['name'].casefold())
    return [full(item, fields) for item, fields in rows]


# The tabs of My Unlockables and My Equipment, by the names the game's own screens ask for.
TABS = {'Unlockable': ('Icons', 'Banners', 'Uniforms', 'Stadium Sounds', 'Home Run Calls'),
        'Equipment': ('Bat', 'Socks')}


def owned(dd):
    """{item id: (copies, how many of them no-sell)} of the install's items that packs and rewards gave."""
    import dd_economy
    counts = {}
    for key, count in dd.state.get('owned_items', {}).items():
        item = dd_economy.install_item(dd, int(key))
        if count > 0 and item is not None:
            copies, locked = counts.get(item, (0, 0))
            counts[item] = copies + count, locked + dd.state.get('no_sell_items', {}).get(key, 0)
    return counts


def parks(dd):
    """The game's numbers of the parks that packs and rewards gave."""
    import dd_economy
    pictures = {dd_economy.ITEMS[int(key)][3] for key, count in dd.state.get('owned_items', {}).items()
                if count > 0 and int(key) in dd_economy.ITEMS}
    return sorted(PARKS[picture] for picture in pictures & PARKS.keys())


def collection(dd, romfs, params, everything):
    """inventory.view_collection for equipment and unlockables -> the <response>. Without a filter_special (My
    Collection's own entries) the first tab is shown. Unless all of them are unlocked, only what a reward or a pack gave
    is there."""
    from dd import ET, node
    from dd_economy import sale_mark
    tabs = TABS[params['filter_type']]
    tab = params.get('filter_special') or tabs[0]
    rows = listing(romfs, params['filter_type'], tab)
    if not everything:
        have = owned(dd)
        rows = [dict(row, quantity=have[row['id']][0], no_sell=sale_mark(have[row['id']][1]))
                for row in rows if row['id'] in have]
    response = ET.Element('response')
    items = node(response, 'items', count=len(rows), total=len(rows), page=1, pages=1, items_collected=len(rows),
                 items_total=len(rows))
    if not int(params.get('counts_only') or 0):
        for row in rows:
            node(items, 'item', **row)
    filters = node(response, 'dynamic_filters')
    dd.card_filter(filters, 'filter_special', 'filter_special', 'Special', tabs, tab)
    dd.card_filter(filters, 'filter_type', 'filter_type', 'Type', [params['filter_type']], params['filter_type'],
                   read_only=True)
    dd.card_filter(filters, 'filter_series', 'filter_series', 'Series', ['Default'], 'Default', read_only=True)
    return response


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
AUDIO_KEYS = ('category_id', 'description', 'id', 'is_new', 'name', 'rarity_id', 'sub_category_id', 'sub_texture_name',
              'texture_name', 'type_id', 'unlock_id', 'unlock_id2')


def _quote(value):
    from xml.sax.saxutils import quoteattr
    return quoteattr(str(value))


def catalog_lines(romfs):
    lines = []
    for item, fields in sorted(catalogue(romfs).items()):
        if fields['type_id'] == 2:
            keys = CATALOG_KEYS
        elif fields['type_id'] == 7 and fields.get('category_id') == SOUND_CATEGORY:
            keys = AUDIO_KEYS       # the Audio Unlockables screen's rows come from the catalog
        else:
            continue
        row = dict(fields, id=item, is_new=0)
        row.update(name=plain(row['name']), description=plain(row.get('description', '')))
        lines.append('\t\t<item ' + ' '.join(f'{k}={_quote(row[k])}' for k in keys) + '/>')
    return lines


def install_catalog(romfs, log=print):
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
    lines = catalog_lines(romfs)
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
