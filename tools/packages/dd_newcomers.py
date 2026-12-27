"""Roster players for the cards whose people the game's roster doesn't have.

theshow.com lists cards of about 230 people that the roster on the disc lacks: retired players that came with an update,
World Baseball Classic players, the 2026 draft. Each plays as a roster player of the same job, hands and build does.

The title knows most of them by SDS's roster numbers, so with his own number a man brings what it has of him: his name
in the announcers' list, the scan of his face with his build and skin colour, his batting stance or pitching motion. A
man without one gets the number of his surname, which the announcers have for created players, or a free one. Whose
face was never scanned has a built one (a created player's card showed that this works), that of a roster player who
comes from the same place.
"""

import mmap
import re
import struct
from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import blake2s
from pathlib import Path
from statistics import median

from core import log

NUMBERS = range(28000, 32000)           # nobody's: SDS's end below 26,000, and created players' cards use 32,001 and up
BUILT_FACE, WOMAN, LEGEND = 4, 0x200, 0x40000   # in D_PLYR_FLAGS; built: made from the sliders, not scanned
NEGRO_LEAGUES = 'The Negro Leagues'
SCANNED = 'CHARACTERS/MASTERFILES/PLAYERTUNE.BIN', 76, 72               # build and skin colour of the scanned people
STANCES, MOTIONS = 'ANIMATION/BTTRSTRM.BBS', 'ANIMATION/PITCHERSTREAM.BBS'


def listed(romfs, file, size=40, place=32):
    """The roster numbers in one of the title's lists: at `place` in each row of `size` bytes. A .BBS file starts with
    the count and the place of its rows."""
    try:
        data = (Path(romfs) / 'PS4' / file).read_bytes()
        count, start = struct.unpack_from('<I4xI', data) if file.endswith('.BBS') else (len(data) // size, 0)
        rows = struct.iter_unpack(f'<{place}xH{size - place - 2}x', data[start:start + count * size])
        return {number for number, in rows}
    except (OSError, TypeError, struct.error):
        return set()


def announced(romfs):
    """({person: numbers}, {surname: numbers}, Legends) of the names that the announcers can say (the list PlayerID in
    PXP.KEY), the likeliest number first. It has the surname first, and after the first name an L for a Legend or the
    year of an older version."""
    import dd
    people, surnames, legends = defaultdict(list), defaultdict(list), set()
    try:
        with (open(Path(romfs) / 'NSW' / 'AUDIO' / 'PXP.KEY', 'rb') as file,
              mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as text):
            start = text.find(b' name="PlayerID">')
            rows = text[start:text.find(b'</PARAMETERLIST>', start)] if start >= 0 else b''
    except (OSError, ValueError, TypeError):        # ValueError: an empty file
        rows = b''
    for number, name in re.findall(rb'<PARAMETER value="(\d+)">([^<]*)<', rows):
        last, _, first = name.decode('cp1252', 'ignore').partition(' ')
        plain = re.sub(r'(?<=[a-z])(L|\d{4})$', '', first)
        rank = {'L': 0, '': 1}.get(first[len(plain):], 2), -int(number)
        (people if first else surnames)[dd.name_key(plain + last)].append((rank, int(number)))
        if first != plain:
            legends.add(dd.name_key(plain + last))
    return *({name: [number for _, number in sorted(found)] for name, found in group.items()}
             for group in (people, surnames)), legends


def split_name(name, surnames):
    """(first name, surname): "Smokey Joe", "Williams", as the announcers know the surname."""
    import dd
    words = name.split()
    cut = next((index for index in range(1, len(words))
                if dd.name_without_initials_or_suffix(' '.join(words[index:])) in surnames), 1)
    return ' '.join(words[:cut]), ' '.join(words[cut:])


def roster_numbers(names, taken, known=({}, {})):
    """{person: roster number} for `names` ({person: surname}), the same on every start as long as nobody new gets
    one that was in use. `known`: announced()."""
    numbers, taken = {}, set(taken)
    for person in sorted(names):
        own = (*known[0].get(person, ()), *known[1].get(names[person], ()))
        first = int.from_bytes(blake2s(person.encode(), digest_size=4).digest(), 'big') % len(NUMBERS)
        number = next(number for number in (*own, *NUMBERS[first:], *NUMBERS[:first]) if number not in taken)
        numbers[person] = number
        taken.add(number)
    return numbers


def scans(romfs):
    """number, first and last name -> whether the title has the scan of this man's face. The folder of a head goes by
    the number (ASSETNAMES.CSV), or else by the name (main+0xded4e0). Arms and neck fit it only if the list that the
    title takes their colour from has the number (main+0x17619dc)."""
    import dd
    fitting = listed(romfs, *SCANNED)
    try:
        table = (Path(romfs) / 'PS4' / 'CHARACTERS' / 'ASSETNAMES.CSV').read_text(encoding='cp1252', errors='ignore')
    except (OSError, TypeError):
        table = ''
    folders = {int(number): name for number, name in re.findall(r'^\s*(\d+)\s*,\s*([^,\s]+)', table, re.M)}

    def known(number, first, last):
        folder = folders.get(number, f'{dd.name_key(last)}_{dd.name_key(first)}').upper()
        return number in fitting and all((Path(romfs) / place / 'CHARACTERS' / 'HEADS' / folder / file).is_file()
                                         for place, file in (('AND', f'{folder}_HEAD.MOD'),
                                                             ('NSW', f'{folder}-COLOR.TEX')))
    return known


def measures(record):
    """(height in inches, weight in pounds) as the site writes them."""
    height = re.fullmatch(r"(\d+)'(\d+)\"", str(record.get('height')))
    weight = str(record.get('weight') or '').partition(' ')[0]
    return 12 * int(height[1]) + int(height[2]) if height else 73, int(weight) if weight.isdecimal() else 205


def flags(card):
    return struct.unpack_from('<I', card.profile, 201)[0]


def skin(card):
    """The skin colour's place on the picker, from 0 (light) to 255 (dark)."""
    return card.looks[17]


def lookalike(record, number, donors, wanted):
    """The roster player to build him from: same job and hands, from the same place, of the same build. `wanted`: the
    birthplace's number and the usual skin colour there. Several people can come out at the same one, so it takes any
    of the four closest."""
    import dd
    height, weight = measures(record)
    pitcher = record['display_position'] in dd.PITCH_POSITIONS

    def kind(card):
        hands = card.hands()
        return ((card.position == 0) != pitcher, hands['throw_hand'] != record.get('throw_hand'),
                not pitcher and hands['bat_hand'] != record.get('bat_hand'), abs(skin(card) - wanted[1]) // 40,
                card.birthplace != wanted[0])

    def build(card):
        body, = struct.unpack_from('<Q', card.profile)
        return 5 * abs((body >> 9 & 127) - height) + abs((body & 511) - weight), card.player_id

    best = min(map(kind, donors))
    close = sorted((card for card in donors if kind(card) == best), key=build)[:4]
    return close[number % len(close)]


def newcomer(record, number, team, donor, name, legend=False, moves=((), ())):
    """The donor with the card's name, number, team, body and hands. `name`: split_name(); `moves`: the numbers of those
    who have their own batting stance, and their own pitching motion."""
    import dd
    height, weight = measures(record)
    hands = [max(0, 'RLS'.find(record.get(hand) or 'R')) for hand in ('bat_hand', 'throw_hand')]
    place = record['display_position']
    position = 0 if place in dd.PITCH_POSITIONS else dd.POSITIONS.index(place)
    texts = [text.encode('latin-1', 'ignore')[:15] for text in (name[0], name[1] or name[0])]
    profile = bytearray(donor.profile)
    body, = struct.unpack_from('<Q', profile)
    uniform, = struct.unpack_from('<Q', profile, 16)
    club, = struct.unpack_from('<I', profile, 28)
    age = record['age'] if type(record.get('age')) is int else body >> 16 & 127
    struct.pack_into('<Q', profile, 0, body >> 25 << 25 | hands[0] << 23 | (age & 127) << 16 | (height & 127) << 9
                     | weight & 511)
    jersey = str(record.get('jersey_number'))
    if jersey.isdecimal():
        struct.pack_into('<Q', profile, 16, uniform >> 14 << 14 | (int(jersey) & 127) * 129)     # now and originally
    struct.pack_into('<IH', profile, 28, hands[1] << 30 | club & 0x3ffffe00 | team & 511, number)
    profile[38:70] = b''.join(text.ljust(16, b'\0') for text in texts)
    profile[88] = position
    for offset, own in zip((140, 144), moves):
        if number in own:
            struct.pack_into('<H', profile, offset, number)
    struct.pack_into('<I', profile, 201, flags(donor) & 7 | LEGEND * legend)
    dd.ACCESSORIES.setdefault(number, dd.ACCESSORIES.get(donor.player_id, dd.DEFAULT_ACCESSORIES))
    return replace(donor, player_id=number, team=team, first=texts[0].decode('latin-1'),
                   last=texts[1].decode('latin-1'), position=position, profile=bytes(profile))


def cards(records, imported, players, clubs, romfs=None):
    """{item: card} for the site's `records` that `imported` has nobody for. `players`: the whole roster."""
    import dd
    built = [card for card in players if flags(card) & (BUILT_FACE | WOMAN) == BUILT_FACE]
    if not records or not built:
        return {}
    real = [card for card in players if not flags(card) & (BUILT_FACE | WOMAN)]
    league = {dd.name_key(record['name']) for record in records if record['series'] == NEGRO_LEAGUES}
    places, skins = defaultdict(Counter), defaultdict(list)     # by where the known ones were born, or by their series
    for card in {card.player_id: card for card in imported.values()}.values():
        places[card.imported.get('born')][card.birthplace] += 1
        for group in (card.imported.get('born'), card.imported['series']):
            skins[group].append(skin(card))
    (people, surnames, legends), scanned = announced(romfs), scans(romfs)
    names = {dd.name_key(record['name']): split_name(record['name'], surnames) for record in records}
    own = {person: sorted(people.get(person, ()), key=lambda number, name=name: not scanned(number, *name))
           for person, name in names.items()}       # of a man's versions one that has his face
    numbers = roster_numbers({person: dd.name_without_initials_or_suffix(last) for person, (_, last) in names.items()},
                             (card.player_id for card in players), (own, surnames))
    moves = listed(romfs, STANCES), listed(romfs, MOTIONS)
    faces = {person for person, name in names.items() if scanned(numbers[person], *name)}
    log(f"diamond dynasty: {len(names)} people with cards aren't on the roster: {len(faces)} have their own face, "
        f'{len((moves[0] | moves[1]).intersection(numbers.values()))} with their own stance or motion')
    found = {}
    for record in records:
        person = dd.name_key(record['name'])
        name, number = names[person], numbers[person]
        abbreviation = record['team_short_name']
        team = clubs.get(dd.TEAM_ALIASES.get(abbreviation, abbreviation), 511)
        born = record.get('born')
        place = places[born].most_common(1)[0][0] if places[born] else -1
        usual = median(skins[NEGRO_LEAGUES if person in league else born] or [40])
        donors = real if person in faces else built
        donor = lookalike(record, number, donors, (place, usual))
        native = newcomer(record, number, team, donor, name, person in legends, moves)
        card = replace(native, attributes=dd.imported_attributes(native, record), imported=record)
        if card.item not in imported:
            found[card.item] = card
    return found
