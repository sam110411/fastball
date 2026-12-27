"""What Diamond Dynasty hands out: cards, items, packs, Stubs and XP, and how a card's name finds the player's card."""

import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import cached_property
from hashlib import blake2s

import dd_economy as economy
from dd_shop_local import LOCAL_EDITION_ITEMS, LOCAL_EDITIONS, WBC_REWARDS

WBC_SERIES = 'World Baseball Classic'
STANDIN_CARDS = {}
NAME_ALIASES = {'kuehns': 'tegankuhns', 'strohnider': 'sawyerstrosnider'}
KNOWN_REWARD_CLUBS = {
    ('troytulowitzki', 'All-Star'): 'COL',
    ('troytulowitzki', 'Standout'): 'COL',
    ('jorgepolanco', 'Spooky'): 'MIN',
    ('andypages', '2026 Finest'): 'LAD',
    ('cristophersanchez', '2026 Finest'): 'PHI',
    ('masonmiller', '2026 Finest'): 'SD',
    ('cadesmith', '2026 Finest'): 'CLE',
    ('michaelwacha', '2026 Finest'): 'KC',
    ('maxfried', '2026 Finest'): 'NYY',
    ('jacoblatz', '2026 Finest'): 'TEX',
    ('dillondingler', '2026 Finest'): 'DET',
}
NATIVE_REWARD_ART = {
    'didigregorius': ('WBC_FA_GREGORIUS_DIDI', 68896, 0),
    'troytulowitzki': ('MS_COL_TULOWITZKI_TROY', 66211, 0),
}
REWARD_SERIES_IDS = {
    'Rookie': 10001, 'Breakout': 10002, 'All-Star': 10004, 'Awards': 10005, 'Postseason': 10006,
    'Signature': 10009, 'Milestone': 10022, 'World Baseball Classic': 10028,
    'Contributor': 10044, 'Jolt': 10046, 'Spotlight': 10047,
    'New Threads': 10050, 'Summer': 10054, '2026 All-Star': 10056, 'The Show Classics': 10061,
    'Mural': 10064, 'Cityscapes': 10065, 'Vintage': 10066, 'Field of Dreams': 10070, 'Spooky': 10071,
}


@dataclass(frozen=True)
class CardSpec:
    name: str
    series: str
    rank: int = 0
    team: str = ''
    variant: bool = False
    recorded_club: str = field(default='', repr=False)
    legacy_name: str = field(default='', repr=False)
    catalogue_uuid: str = field(default='', repr=False)     # or how it begins
    position: str = field(default='', repr=False)

    @cached_property
    def standin(self):
        saved_spec = replace(self, name=self.legacy_name) if self.legacy_name else self
        identifier = local_id('card', repr(saved_spec))
        economy.REWARD_CARDS[identifier] = (
            f'{self.name}', self.series, self.rank or 99, '')
        STANDIN_CARDS[identifier] = self
        return identifier


@dataclass(frozen=True)
class Reward:
    kind: str
    value: int | CardSpec
    no_sell: bool = True


def local_id(namespace, label):
    number = int.from_bytes(blake2s(f'{namespace}|{label}'.encode(), digest_size=4).digest(), 'big')
    return 0x20000000 | (number & 0x0fffffff)


def normalized(name):
    return ''.join(ch for ch in unicodedata.normalize('NFKD', name).casefold() if ch.isalnum())


def card_index(dd):
    if not hasattr(dd, '_dd_program_card_index'):
        index = defaultdict(list)
        for card in dd.cards.values():
            if card.imported:
                index[normalized(card.imported['name'])].append(card)
        dd._dd_program_card_index = index
    return dd._dd_program_card_index


def resolve(dd, spec):
    if dd is None:
        return spec.standin
    candidates = [card for card in card_index(dd).get(normalized(spec.name), ())
                  if normalized(card.imported['series']) == normalized(spec.series)
                  and (not spec.rank or card.rank == spec.rank)
                  and (not spec.team or card.imported['team_short_name'] == spec.team)
                  and card.imported['uuid'].startswith(spec.catalogue_uuid)]
    if spec.series == 'Spooky':
        candidates = [card for card in candidates
                      if ('COLLECTION' in card.imported.get('locations', ())) == spec.variant]
    elif spec.variant and not spec.catalogue_uuid:
        candidates = [card for card in candidates if 'COLLECTION' in card.imported.get('locations', ())]
    if len(candidates) == 1:
        return candidates[0].item
    edition = LOCAL_EDITIONS.get(spec.catalogue_uuid)
    if edition and dd.make_local_edition(edition) is not None:
        return edition.item
    return spec.standin


def standin_fields(dd, spec):
    from dd import PITCH_POSITIONS, POSITIONS, RATINGS
    from dd_affinity import CLUBS, CLUB_IDS, club_fields
    key = normalized(spec.name)
    key = NAME_ALIASES.get(key, key)
    cards = card_index(dd).get(key, ())
    roster = dd.reward_roster.get(key, ())
    records = dd.reward_catalogue.get(key, ())
    exact = next((row for row in records if spec.catalogue_uuid and row['uuid'].startswith(spec.catalogue_uuid)), None)
    if exact is None:
        exact = next((row for row in records if row['series'] == spec.series
                      and (not spec.rank or row['ovr'] == spec.rank)), None)
    if exact is None:
        exact = WBC_REWARDS.get(spec.catalogue_uuid)
    club = spec.team or spec.recorded_club or KNOWN_REWARD_CLUBS.get((key, spec.series))
    if not club and exact and exact['team_short_name'] != 'FA':
        club = exact['team_short_name']
    team = CLUB_IDS.get(club)
    if team is None:
        team = next((c.team for c in cards if c.team < 30),
                    next((CLUB_IDS[row['team_short_name']] for row in records
                          if CLUB_IDS.get(row['team_short_name'], 511) < 30),
                         next((c.team for c in roster if c.team < 30), 511)))
    donors = sorted((*cards, *roster), key=lambda c: (
        c.team != team, (c.imported or {}).get('series') != spec.series,
        c.art is None or c.art[2] != 0, abs(c.rank - (spec.rank or 99)), c.item))
    display = None
    if spec.series == WBC_SERIES and dd.mounted_reward_art:
        art_club = exact['team_short_name'] if exact else club or 'FA'
        display = dd.mounted_reward_art.binding(spec.name, spec.series, art_club, exact=True)
    if display is None:
        display = next((dd.reward_art[row['uuid']] for row in ((exact,) if exact else ()) + tuple(records)
                        if row['uuid'] in dd.reward_art), None)
    art = (next((c.art for c in donors if c.art is not None), NATIVE_REWARD_ART.get(key))
           if display is None else (display.handle, display.id or spec.standin, display.border_style))
    first, _, last = spec.name.partition(' ')
    club = CLUBS[team].abbreviation if team < 30 else 'FA'
    fields = dict(club_fields(team), first_name=first, last_name=last, team_short_name=club,
                  original_rank=spec.rank or 99, new_rank=spec.rank or 99)
    same_series = next((row for row in records if row['series'] == spec.series), None)
    identity = exact or same_series or next(iter(records), None)
    if identity:
        fields.update(name=spec.name, display_position=identity['display_position'],
                      display_secondary_positions=', '.join(identity.get('secondary_positions', ())))
    elif donors:
        fields.update(name=spec.name, display_position=donors[0].fields()['display_position'])
    if spec.position:
        fields.update(name=spec.name, display_position=spec.position)
    if series := exact or same_series:
        fields.update(series_id=series['series_id'], series_year=series.get('series_year') or 2026,
                      series_texture_name=series.get('series_texture_name') or '')
    elif spec.series in REWARD_SERIES_IDS:
        fields['series_id'] = REWARD_SERIES_IDS[spec.series]
    if exact:
        if spec.catalogue_uuid in WBC_REWARDS:
            fields['uuid'] = exact['uuid']
        fields.update({name: exact[name] for name in RATINGS if name in exact})
        if str(exact.get('jersey_number', '')).isdecimal():
            fields['jersey_number'] = exact['jersey_number']
        for hand in ('bat_hand', 'throw_hand'):
            if exact.get(hand) in ('R', 'L', 'S'):
                fields[hand] = exact[hand]
    if position := fields.get('display_position'):
        fields.update(position=0 if position in PITCH_POSITIONS else POSITIONS.index(position),
                      role=PITCH_POSITIONS.index(position) if position in PITCH_POSITIONS else -1)
    if art is not None:
        fields.update(zip(('actionshot_handle', 'actionshot_id', 'border_style'), art))
    if display is None and (art is None or (art[2] == 0 and spec.series != WBC_SERIES)):
        fields.update(dd.reward_art_fields(spec.name, spec.series, club, spec.standin))
    return fields


def card(name, series, rank=0, team='', variant=False, *, recorded_club='', legacy_name='', catalogue_uuid='',
         position=''):
    spec = CardSpec(name, series, rank, team, variant, recorded_club, legacy_name, catalogue_uuid, position)
    # Saved cosmetic substitutes remain resolvable after a catalogue refresh.
    spec.standin
    return Reward('card', spec)


def item(name, kind=7, texture='', *, legacy_name='', title='', **presentation):
    identifier = local_id('item', legacy_name or name)
    economy.ITEMS[identifier] = (title or name, kind, 4, texture, 0, 'DD')
    if presentation:
        economy.ITEM_PRESENTATION[identifier] = presentation
    return Reward('item', identifier)


def uniform(name, art, club, kit):
    return item(name, texture=art, **economy.local_shop.uniform_fields(art, club, kit))


def pack(product):
    return Reward('pack', product)


def xp(amount):
    return Reward('xp', amount)


def stubs(amount):
    return Reward('stubs', amount)


SHOW = pack(economy.SHOW_PACK)
BALLIN = pack(economy.BALLIN)


@dataclass(frozen=True)
class PackRule:
    description: str
    rounds: tuple = ()
    draws: tuple = ()
    band: tuple = ()
    series: str = ''
    club: int | None = None         # whose cards; with `rounds`, whose uniforms
    count: int = 1
    rare_rounds: tuple = ()
    random_offer: int = 0
    contents: tuple = ()
    chase: Reward | None = None     # the featured card of a Chase Pack, one in 25
    tiers: tuple = ()               # (one in, options), rarest first; the last one is certain


PACK_RULES = {}


def product(name, description, texture='PACK_THESHOW', *, title='', **kwargs):
    """`title` is the displayed name of a pack whose saved number came from an earlier name."""
    identifier = local_id('pack', name)
    rule = PACK_RULES[identifier] = PackRule(description, **kwargs)
    economy.PACKS[identifier] = economy.Pack(title or name, texture, choice_sizes=tuple(len(r[1]) for r in rule.rounds))
    return identifier


def players(series, entries):
    return tuple(card(entry, series) if isinstance(entry, str) else card(entry[0], series, *entry[1:])
                 for entry in entries)


def offered_rounds(dd, rule):
    """A choice pack's rounds. One for a club's uniforms offers those that the install has."""
    uniforms = [] if rule.club is None else economy.dd_cosmetics.wardrobe(dd.romfs, rule.club)
    return tuple((picks, tuple(Reward('item', item) for item in uniforms) or options) for picks, options in rule.rounds)


def blank_pack(dd, node, parent, product_id, *, tag='item', count=1, no_sell=True, preview=False):
    definition = {'product': product_id, 'no_sell': no_sell}
    row = economy.pack_row(node, parent, product_id, definition, count)
    row.tag = tag
    rule = PACK_RULES.get(product_id)
    if rule:
        row.set('description', rule.description)
        if preview:
            exclusives = row.find('item_exclusives')
            for option in (*rule.draws, *rule.contents,
                           *(option for _, options in offered_rounds(dd, rule) for option in options)):
                reward_face(dd, node, exclusives, option, tag='item_exclusive', preview=option.kind == 'pack')
    return row


def reward_face(dd, node, parent, reward, *, tag='item', quantity=1, preview=False):
    if reward.kind == 'pack':
        return blank_pack(dd, node, parent, reward.value, tag=tag, count=quantity,
                          no_sell=reward.no_sell, preview=preview)
    identifier = resolve(dd, reward.value) if reward.kind == 'card' else reward.value
    face = economy.profile_item(node, parent, economy.item_fields(dd, identifier), quantity, reward.no_sell)
    face.set(economy.ITEM_LABEL_FIELD, face.get('name'))
    face.tag = tag
    node(face, 'item_exclusives')
    return face


def name_source(state, source, *identifiers):
    if source:
        state['sources'] = {**state.get('sources', {}), **dict.fromkeys(map(str, identifiers), source)}


def grant(dd, state, reward, count=1, *, no_sell=None, source=''):
    """Hand out a reward. `source`: what paid it, for the page after a game (dd_progression.post_game)."""
    if no_sell is None:
        no_sell = reward.no_sell
    if reward.kind == 'pack':
        first = int(economy.give_packs(state, reward.value, count, no_sell=no_sell))
        name_source(state, source, *range(first, first + count))
        return first, count
    if reward.kind == 'stubs':
        state['program_stubs'] = state.get('program_stubs', 0) + reward.value
    elif reward.kind == 'xp':
        from dd_progression import advance
        advance(state, reward.value)
    else:
        identifier = resolve(dd, reward.value) if reward.kind == 'card' else reward.value
        if dd is not None and identifier in LOCAL_EDITION_ITEMS and identifier not in dd.cards:
            # Add only granted editions to this account. Previews must not expand pack pools.
            local = dd.make_local_edition(LOCAL_EDITION_ITEMS[identifier])
            if local is None:
                raise economy.DDRequestError('Missing roster identity for this local reward.')
            dd.cards = dd.cards | {identifier: local}
            dd.__dict__.pop('_dd_program_card_index', None)
        quantity = economy.give_item(state, identifier, no_sell=no_sell)
        name_source(state, source, identifier)
        return identifier, quantity + int(dd is not None and identifier in dd.base_owned(state))
    return 0, 0
