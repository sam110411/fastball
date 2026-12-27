"""SDS's programs (dd_programs_catalog.py): reading them, what the menus get of them, and what a game, a Moment, a
collection, a Showdown or a map counts for."""

import re
from collections import defaultdict
from dataclasses import dataclass
from functools import cache

import dd_economy as economy
import dd_growth
import dd_moments
from dd_packs import BY_NAME
from dd_programs_catalog import TEXT
from dd_progression import CURRENCY_AFFINITY, CURRENCY_STARS, TRACK_CURRENCY, current, mutable_inventory
from dd_rewards import (
    PACK_RULES, WBC_SERIES, card, grant, item, local_id, normalized, resolve, reward_face, stubs, xp,
)
from dd_shop_local import WBC_REWARDS, uniform_fields

THEMED, PLAYER, SPOTLIGHT, LEGACY, MULTIPLAYER = 10002, 10005, 10019, 10020, 10012
GROUPS = {'Themed': THEMED, 'Player': PLAYER, 'Spotlight': SPOTLIGHT, 'My Legacy': LEGACY, 'Multiplayer': MULTIPLAYER}
MP_MODES = ('1 vs 1 Ranked', 'Ranked Co-op', 'Battle Royale', 'Events', 'Weekend Classic')
SOLO_MODES = ('Play vs CPU', 'Mini Seasons', 'Conquest', 'Diamond Quest')
ANY_MODE = MP_MODES + SOLO_MODES
MODES = {'': ANY_MODE, 'multiplayer': MP_MODES, 'solo': SOLO_MODES,
         'Ranked': ('1 vs 1 Ranked', 'Ranked Co-op', 'Weekend Classic')}
ROUTES = {'program.get_filter', 'program.team_progress', 'program.squad_impact'}
EXTREME = 'Hall of Fame'            # the difficulty of what SDS calls EXTREME
STAT_LABELS = {'hits': 'Hits', 'runs': 'Runs', 'home_runs': 'HR', 'innings': 'IP', 'strikeouts': 'Ks',
               'pxp': 'PXP', 'wins': 'Wins', 'total_bases': 'TB', 'extra_base_hits': 'XBH', 'triples': '3B',
               'stolen_bases': 'SB', 'on_base': 'Times On Base', 'saves': 'Saves', 'errors': 'Errors',
               'caught_stealing': 'CS', 'hits_allowed': 'Hits', 'plate_appearances': 'PA', 'moment': 'Moments',
               'collection': 'Collected', 'showdown': 'Games', 'conquest': 'Goals', 'exchange': 'Exchanged'}
LINKS = ('collection', 'showdown', 'conquest', 'exchange')
NUMBERS = {}        # {(kind, which): number} of the collections, Showdowns and maps, from their own modules


@dataclass(frozen=True)
class Scene:
    """A Moment: who plays whom, how it starts and what it asks for."""
    actor: object               # the card that the user plays as; None: a whole team
    club: str                   # the user's team, '' for the card's own
    rivals: tuple               # the other one, or whose best cards it is made of
    all_time: bool
    difficulty: str
    length: tuple               # ('outs', 3)
    inning: int
    outs: int
    goals: tuple                # (('IP', 1), ('K', 2))
    limits: tuple               # what loses it


@dataclass(frozen=True)
class Task:
    key: str                    # in the saves
    name: str
    target: int
    points: int
    group: str                  # '' for what the page doesn't show
    stat: str                   # what counts, or 'moment', or one of LINKS
    description: str = ''
    modes: tuple = ANY_MODE
    repeatable: bool = False
    selector: tuple = ()        # whose stats count (who)
    link: object = ''           # which collection, Showdown or map: its name, or cards and items
    scene: Scene | None = None
    difficulty: str = ''        # the lowest that counts
    reward: object = None

    @property
    def scale(self):
        return 3 if self.stat in ('innings', 'pxp') else 1


@dataclass(frozen=True)
class Program:
    id: int
    name: str
    levels: tuple
    tasks: tuple
    group: int = THEMED
    subtitle: str = ''
    club: int | None = None
    group_descriptions: tuple = ()
    color: str = ''
    picture: str = ''           # of its Moments

    @property
    def short(self):
        return self.name.removesuffix(' Program')

    @property
    def maximum(self):
        return self.levels[-1][0]


# ---- reading the catalog ---------------------------------------------------------------------------------------------
# Items whose picture isn't called after them: the picture, and the name that the item's saved number comes from.
PICTURES = {
    'Goose On The Loose': ('GOOSE', 'Goose on the Loose Bat'),
    'Happy Halloween!': ('HAPPYHALLOWEEN', 'Happy Halloween Bat'),
    'MLB at Field of Dreams': ('FIELDOFDREAMS', ''), 'Topps®': ('TOPPS', ''), 'Valiant BWITT7': ('EAGLEBW7', ''),
    'Coach "Springs" Into Action Icon': ('COACH_BUNNY', ''), 'Swing Bunny Bunny Swing Icon': ('BATTING_BUNNY', ''),
    'Golden Egg Icon': ('GOLDEN_EGG', ''), 'MLB All-Star Game Icon': ('ALLSTARGAME', ''),
    'MLB All-Star Game Banner': ('ALLSTARGAME', ''), 'Postseason™ 26 Icon': ('POSTSEASON', ''),
    'Postseason™ 26 Banner': ('POSTSEASON', ''), 'World Series Trophy Icon': ('WORLDSERIES', ''),
    'Spider Web Banner': ('SPIDER', ''), 'The Lot Banner': ('SANDLOT', ''),
    'Happy Baseball Icon': ('BASEBALLEMOJI_HAPPY', ''), 'Coach Celebrates Icon': ('COACH_CELEBRATORY', ''),
    '1,500 Hits (Gold)': ('MILESTONE_GOLD_HITS', ''), '300 Home Runs (Silver)': ('MILESTONE_SILVER_HR', ''),
    '600 Ks (Silver)': ('MILESTONE_SILVER_STRIKEOUTS', ''),
    '250,000 Parallel XP (Silver)': ('MILESTONE_SILVER_PXP', ''),
    'Philadelphia Phillies Field of Dreams': ('PHI-FOD', ''), 'Minnesota Twins Field of Dreams': ('MIN-FOD', ''),
    'American League All-Star Futures Game': ('FUTURES-AL', ''),
    'National League All-Star Futures Game': ('FUTURES-NL', ''),
    'Tokyo Dome': ('TOKYO_DOME', ''), 'Field of Dreams': ('FIELD_OF_DREAMS', ''),
    'Estadio Hiram Bithorn': ('ESTADIO_HIRAM_BITHORN', ''),
}
UNIFORM_NUMBERS = {         # team and kit, as in MLBUNIS.JSON
    'Philadelphia Phillies Field of Dreams': (18, 1661), 'Minnesota Twins Field of Dreams': (9, 1652),
    'Moonshot': (221, 790), 'American League All-Star Futures Game': (129, 530),
    'National League All-Star Futures Game': (130, 533),
}
KINDS = ('Bat', 'Icon', 'Banner', 'Sound', 'Stadium', 'Uniform', 'Voucher')
EXTRA_TYPES = {'stubs': 1, 'xp': 0}
PLAYERS = ('card', 'catalogue')     # the rewards that are a player's card
MOST_STARS = 1000            # a longer path counts points
RECEIPTS = 20               # games kept to not count one twice
PITCHING_STATS = ('innings', 'strikeouts', 'wins', 'saves', 'hits_allowed')
LINE_NAMES = {'errors': 'errors', 'caught_stealing': 'caught_stealing', 'hits_allowed': 'pitching_hits'}
OPENS = {'conquest': 'challenge_id', 'showdown': 'raid_id', 'exchange': 'mission_id'}
LEGACY_ICONS = (('hits', 1500, '1,500 Hits (Gold)'), ('home_runs', 300, '300 Home Runs (Silver)'),
                ('strikeouts', 600, '600 Ks (Silver)'), ('pxp', 250000, '250,000 Parallel XP (Silver)'))
# Older saves: the numbers that programs had, and what the Starter's missions were called.
OLD_NUMBERS = {26101: 10770, 26102: 10776, 26103: 10766, 26104: 10762, 26105: 10744, 26106: 10747, 26107: 10561,
               26108: 10772, 26109: 10775, 26110: 10773, 26111: 10708, 26112: 10679, 26113: 10694, 26114: 10693,
               **{26500 + club: 10562 + club for club in range(30)},
               **{26530 + club: 10603 + club for club in range(30)}}
OLD_STARTER = {
    'moment-aaronjudgecoverandcaptain': 'moment_judge', 'moment-ohtanidoesitall': 'moment_ohtani',
    'moment-pujolsmashes': 'moment_pujols', 'moment-kingfelixhasreturned': 'moment_felix',
    'moment-tuloin26': 'moment_tulo', 'innings-5': 'pitching_outs', 'exchange-exchangecommonliveseriesplayers':
    'common_exchange', 'collection-collectcommonplayers': 'common_collection', 'collection-collectbatskins':
    'bat_skin_collection', 'collection-collectunlockables': 'unlockable_collection', 'showdown-startershowdown':
    'starter_showdown'}


def rows(text):
    line = ''
    for part in text.split('\n'):
        if part.startswith('    '):
            line += ' ' + part.strip()
        else:
            if line:
                yield line
            line = part


def printed(text):
    return text.replace(' // ', '\n')


def thing(kind, name):
    """An icon, bat and so on, by SDS's name."""
    short = name.removesuffix(' Icon').removesuffix(' Banner')
    picture, saved = PICTURES.get(name, (normalized(short).upper(), ''))
    if kind == 'Bat':
        picture = picture.replace('WBC', 'WBC_', 1).replace('UNITEDSTATESOFAMERICA', 'USA')
        return item(name, 2, f'BATSKIN_{picture}', legacy_name=saved or f'{name} Bat', slot_type_id=0)
    if kind == 'Icon':
        return item(name, sub_category_id=10005, texture_name_lg=f'ICON_{picture}_LG')
    if kind == 'Banner':
        return item(name, sub_category_id=10006, texture_name_sm=f'PROFILEBANNER_{picture}_SM')
    if kind == 'Sound':
        return item(name, texture='UNLOCKABLE_STADIUMSOUNDS', sub_category_id=10001)
    if kind == 'Stadium':
        return item(name, 1, f'STADIUM_{picture}')
    if kind == 'Uniform':
        art, numbers = f'UNI_{picture}', UNIFORM_NUMBERS[name]
        return item(name, texture=art, legacy_name=f'{name} Uniform', **uniform_fields(art, *numbers))
    return item(name, texture=f'VOUCHER_EGG_{name.split()[0].upper()}', sub_category_id=10007)


def card_named(text):
    """'Shohei Ohtani (Topps Now 94)', with the first letters of the card's number where two are alike."""
    name, series, rank, number = re.fullmatch(r'(.+) \((.+) (\d+)(?: #(\w+))?\)', text).groups('')
    known = next((row for row in WBC_REWARDS.values() if series == WBC_SERIES and row['ovr'] == int(rank)
                  and normalized(row['name']) == normalized(name)), None)
    if known:
        return card(name, series, int(rank), position=known['display_position'], catalogue_uuid=known['uuid'])
    return card(name, series, int(rank), catalogue_uuid=number)


def rewards(text):
    found = []
    for part in text.split(' + '):
        count, name = re.fullmatch(r'(?:(\d+)x )?(.+)', part).groups()
        kind, colon, label = name.partition(': ')
        if amount := re.fullmatch(r'(\d+) (XP|Stubs)', name):
            found.append((xp if amount[2] == 'XP' else stubs)(int(amount[1])))
        elif colon and kind in KINDS:
            found.append(thing(kind, label))
        else:
            found += [BY_NAME.get(name) or card_named(name)] * int(count or 1)
    return tuple(found)


def scene(text, versus, play):
    kind, rivals, club, difficulty = re.fullmatch(
        r'(vs|all-time) (.+?)(?: for (.+?))?(?:, (Rookie|All-Star|Hall of Fame|Legend))?', versus).groups('')
    start, _, goals = play.partition(': ')
    length, inning, outs = re.fullmatch(r'(.+?)(?:, inning (\d+))?(?:, (\d+) outs)?', start).groups()
    count, unit = {'game': (1, 'game'), '1 PA': (1, 'plate_appearances')}.get(length) or length.split()
    wins, limits = ([(stat, int(number)) for stat, number in (goal.split() for goal in side.split(', ') if goal)]
                    for side in (*goals.split(' / '), '')[:2])
    return Scene(card_named(text).value if text else None, club, tuple(rivals.split('/')), kind == 'all-time',
                 difficulty, (unit, int(count)), int(inning or 0), int(outs or 0), tuple(wins), tuple(limits))


def who(text, own=()):
    """'series Captain, Jolt & role H' as conditions, all of which a card has to meet. `own`: the program's cards."""
    found = []
    for part in filter(None, text.split(' & ')):
        kind, _, value = part.partition(' ')
        if kind == 'this':
            found.append(('card', own))
        elif kind == 'card':
            found.append(('card', (card_named(value).value,)))
        elif kind == 'pack':
            options = PACK_RULES[BY_NAME[value].value].rounds[0][1]
            found.append(('card', tuple(option.value for option in options)))
        else:
            assert kind in CONDITIONS, part
            found.append((kind, tuple(value.split(', '))))
    return tuple(found)


def read(text):
    """One program's rows."""
    head, *lines = [(row[0], [field.strip() for field in row[2:].split('|')]) for row in text]
    number, name, group, subtitle, color, picture = head[1]
    levels = tuple((int(points), rewards(text)) for mark, (points, text, *_) in lines if mark == '>')
    own = tuple(reward.value for _, given in levels for reward in given if reward.kind == 'card')
    tasks, groups, keys = [], {}, defaultdict(int)

    def key(text):
        keys[text] += 1
        return text if keys[text] == 1 else f'{text}-{keys[text]}'

    for mark, fields in lines:
        section = next(reversed(groups), '')
        if mark == '-':
            groups[fields[0]] = printed(fields[1])
        elif mark == '*':
            points, title, actor, versus, play, *more = fields
            extreme = 'EXTREME' in f'{name} {section} {title}'
            made = scene(actor, versus, play)
            tasks.append(Task(
                key(f'moment-{normalized(title)}'), title, 1, int(points), section, 'moment',
                printed(''.join(more)), ('Moments',), scene=made,
                difficulty=made.difficulty or (EXTREME if extreme else 'Veteran')))
        elif mark in '+!':
            points, title, count, *more = fields if mark == '+' else (0, '', *fields)
            stat, target, where, level = re.fullmatch(r'(\w+) (\d+)(?: in (.+?))?(?: on (.+))?', count).groups('')
            hidden = mark == '!'
            text = '' if hidden else printed(more[1])
            tasks.append(Task(
                key(f'{"hidden-" * hidden}{stat}-{target}'), title, int(target), int(points), '' if hidden else section,
                stat, text, MODES.get(where) or (where,), 'REPEATABLE' in f'{title} {text} {section}'.upper(),
                () if hidden else who(more[0], own), difficulty=level, reward=rewards(more[0])[0] if hidden else None))
        elif mark == '@':
            points, title, count, link, text = fields
            stat, target = count.split()
            tasks.append(Task(key(f'{stat}-{normalized(title)}'), title, int(target), int(points), section, stat,
                              printed(text), (stat.title() + 's' * (stat == 'collection'),), link=link))
    return Program(int(number), name, levels, tuple(tasks), GROUPS[group], subtitle,
                   group_descriptions=tuple(groups.items()), color=color, picture=picture and f'MOM_{picture}_BKG')


def read_all():
    block = []
    for row in rows(TEXT):
        if row[0] == '=' and block:
            yield read(block)
            block = []
        block.append(row)
    yield read(block)


# ---- whose stats count -----------------------------------------------------------------------------------------------
def series_of(card):
    return (card.imported or {}).get('series', 'Live')


def place(card):
    """His first position: SP, RP, CP, C, 1B, …"""
    return card.imported['display_position'] if card.imported else card.fields()['display_position']


def plays(card, role):
    return {'P': card.position == 0, 'H': card.position > 0}.get(role, place(card) == role)


@cache
def club_numbers(names):
    from dd_affinity import CLUB_IDS
    return frozenset(CLUB_IDS[name] for name in names)


def is_legend(dd, card):
    """Whether he has retired: nobody has a Live card under his name, and this one is of an earlier season."""
    kept = dd.__dict__.setdefault('_dd_live_names', {})
    if kept.get('cards') is not dd.cards:
        kept.update(cards=dd.cards, names={normalized(name_of(card)) for card in dd.cards.values()
                                           if series_of(card) == 'Live'})
    return (series_of(card) != 'Live' and (card.imported.get('series_year') or 2026) < 2025
            and normalized(name_of(card)) not in kept['names'])


def name_of(card):
    return card.imported['name'] if card.imported else f'{card.first} {card.last}'


def captain_takes(dd, card, name):
    captain = next(rule for (key, _), rule in dd_growth.SPECIAL_CAPTAINS.items() if key == dd_growth.plain(name))
    return captain.eligible(dd_growth.record_of(dd, card))


CONDITIONS = {
    'series': lambda dd, card, names: series_of(card) in names,
    'club': lambda dd, card, names: card.team in club_numbers(names),
    'league': lambda dd, card, names: card.team in (range(15) if names == ('AL',) else range(15, 30)),
    'role': lambda dd, card, roles: any(plays(card, role) for role in roles[0].split()),
    'hand': lambda dd, card, hands: card.position > 0 and dd_growth.record_of(dd, card)['bat_hand'] in hands,
    'name': lambda dd, card, names: normalized(name_of(card)) in map(normalized, names),
    'born': lambda dd, card, places: dd_growth.record_of(dd, card)['born'] in places,
    'before': lambda dd, card, years: (dd_growth.record_of(dd, card)['series_year'] or 9999) < int(years[0]),
    'jersey': lambda dd, card, numbers: str((card.imported or card.fields()).get('jersey_number', '')) in numbers,
    'rank': lambda dd, card, span: int(span[0].split('-')[0]) <= card.rank <= int(span[0].split('-')[1]),
    'legend': lambda dd, card, answer: is_legend(dd, card) == (answer == ('yes',)),
    'edition': lambda dd, card, edition: (normalized(name_of(card)) == normalized(edition[0])
                                          and series_of(card) == edition[1]
                                          and str(card.rank) in edition[2].split('/')),
    'captain': lambda dd, card, names: captain_takes(dd, card, names[0]),
    'either': lambda dd, card, choice: place(card) == choice[0] or card.team in club_numbers(choice[1:]),
    'card': lambda dd, card, specs: any(card.item == resolve(dd, spec) for spec in specs),
}


def matches(dd, card, selector):
    return all(CONDITIONS[kind](dd, card, values) for kind, values in selector)


PROGRAMS = {program.id: program for program in read_all()}
STARTER, FOREVER = 10556, 10772


# ---- what the menus get ----------------------------------------------------------------------------------------------
def done(task, units):
    total = units.get(task.key, 0) // task.scale
    return total % task.target if task.repeatable else min(total, task.target)


def shown(program):
    return [task for task in program.tasks if task.group]


def moment_id(program, task):
    """A Moment's own number, from its program's and its place in it."""
    return program.id * 100 + [other.key for other in program.tasks if other.scene].index(task.key) + 1


def goal_mode(scene):
    """What the title counts it by: a pitcher's Moment, a batter's, or a game to win."""
    goals = dict(scene.goals)
    return 'game' if 'WIN' in goals else 'pitching' if 'IP' in goals else 'batting'


def length(task):
    if not task.scene:
        return ''
    unit, count = task.scene.length
    return {'plate_appearances': '1 PA', 'game': '1 Game'}.get(unit) or f'{count} {unit.title()}'


def inside(reward):
    """What a pack names: the options of a choice pack, or the list that it takes its items from."""
    rule = PACK_RULES.get(reward.value) if reward.kind == 'pack' else None
    named = [option for _, options in rule.rounds for option in options] or [*rule.draws, *rule.contents] if rule else []
    return list(dict.fromkeys(named))


def tier_row(dd, node, parent, level, threshold, items, extras, points, claimed, featured):
    primary = items[0] if items else None
    visible = node(parent, 'reward', level=level, tickets_required=threshold, cur_val=points,
                   no_sell=economy.sale_mark(primary is not None and primary.no_sell),
                   is_claimed=int(claimed), status_index=int(claimed), is_featured=int(featured),
                   stage_level_9irt____=level, reward_status_aafaaa9agx_5=threshold,
                   label_index=1 if primary else 2,
                   display_index=3 if primary and extras else 1 if primary else 2)
    if primary:
        face = reward_face(dd, node, visible, primary, quantity=items.count(primary), preview=True)
        for field in ('id', 'type_id', 'name'):
            visible.set(field, face.get(field))
        if primary.kind == 'pack':
            visible.set('texture_name', face.get('texture_name'))
    else:
        name = 'XP' if not extras or extras[0].kind == 'xp' else 'Stubs'
        visible.attrib.update(id='0', type_id='-1', name=name)
        node(visible, 'item', id=0, item_id=0, type_id=-1, name=name, quantity=0)
    group = node(visible, 'extras')
    for reward in extras:
        node(group, 'extra', amount=reward.value, type_index=EXTRA_TYPES[reward.kind],
             label='XP' if reward.kind == 'xp' else 'Stubs')
    if not extras:
        node(group, 'extra', amount=0, type_index=0, label='XP' if not primary else '')


def reward_path(dd, node, row, levels, points, claimed):
    """A program's rewards, level by level. The players, the packs that name their players and what the last level pays
    are featured: framed on the path, and each once on a page of their own, which also opens a pack (main+0xb79cf0,
    0xb79870)."""
    path, shelf, listed = node(row, 'rewards'), node(row, 'featured_rewards'), set()
    row.set('bonus_details', ' ')               # the line above that page: without it, it reads 0
    for level, (threshold, rewards) in enumerate(levels, 1):
        items = [reward for reward in rewards if reward.kind not in EXTRA_TYPES]
        extras = [reward for reward in rewards if reward.kind in EXTRA_TYPES]
        earned = threshold in claimed
        featured = bool(items) and (level == len(levels) or any(
            reward.kind in PLAYERS for reward in (items[0], *inside(items[0]))))
        tier_row(dd, node, path, level, threshold, items, extras, points, earned, featured)
        if featured and items[0] not in listed:
            listed.add(items[0])
            face = reward_face(dd, node, node(shelf, 'featured_reward', has_earned=int(earned)), items[0])
            named = node(face, 'exclusive_rewards')
            for reward in inside(items[0]):
                reward_face(dd, node, named, reward, tag='exclusive_reward')


def task_row(dd, node, parent, program, task, units, *, tag='goal'):
    kind = {'moment': 1, 'collection': 3, 'exchange': 4, 'showdown': 5, 'conquest': 6}.get(task.stat, 2)
    progress = done(task, units)
    number = NUMBERS.get((task.stat, task.link), 0)
    row = node(parent, tag, id=moment_id(program, task) if task.scene else local_id('task', f'{program.id}:{task.key}'),
               type=kind, type_tab=0, name=task.name, description=task.description or task.name,
               tickets=task.points, mode_name=', '.join(task.modes), progress_current=progress,
               progress_max=task.target, is_complete=int(progress == task.target),
               repeatable=int(task.repeatable), stat=STAT_LABELS.get(task.stat, task.stat),
               difficulty=task.difficulty if task.scene else '', length=length(task),
               collection_id=number if task.stat == 'collection' else 0, mission_criteria_id=0, preview_count=0)
    node(row, 'items')
    if number and task.stat in OPENS:
        row.set(OPENS[task.stat], str(number))
    if task.scene:
        goals, mode = node(row, 'criteria'), goal_mode(task.scene)
        for key, target in task.scene.goals:
            node(goals, 'criterion', field=key, target=target, mode=mode)
        for key, target in task.scene.limits:
            node(goals, 'criterion', field=key, target=target, mode=mode, negative=1)
        row.set('moment_id', row.get('id'))
        row.set('is_available', '1')
    where = node(row, 'where_to_play')
    for mode in task.modes:
        node(where, 'mode', name=mode)


def tile_counts(program, units):
    """The five icons of a program's tile, each hidden without missions of its kind and ticked when all are done
    ([DATA_PROG.programs.program[n].num_moments] and so on)."""
    kinds = {'moment': 'moments', 'showdown': 'showdowns', 'conquest': 'conquests', 'pxp': 'pxp'}
    counts = {f'num_{kind}{suffix}': 0 for kind in (*kinds.values(), 'missions') for suffix in ('', '_complete')}
    for task in shown(program):
        if task.stat in ('collection', 'exchange'):
            continue
        kind = kinds.get(task.stat, 'missions')
        counts[f'num_{kind}'] += 1
        counts[f'num_{kind}_complete'] += int(units.get(task.key, 0) // task.scale >= task.target)
    return counts


def tile_reward(dd, node, parent, tag, rewards):
    """A program tile's next or last reward. The menus stash the node itself as a card (CARD<n>, main+0xb0a0e4)."""
    items = [reward for reward in rewards if reward.kind not in ('xp', 'stubs')]
    extra = next((reward for reward in rewards if reward.kind in ('xp', 'stubs')), None)
    if items:
        row = reward_face(dd, node, parent, items[0], tag=tag, quantity=items.count(items[0]))
    else:
        row = node(parent, tag, id=0, item_id=0, type_id=-1, name='')
    row.attrib.update(display_type='3' if items and extra else '1' if items else '2', is_featured='0',
                      extras_type=str(EXTRA_TYPES[extra.kind] if extra else 0),
                      extras_amount=str(extra.value if extra else 0))


def tile_progress(dd, node, row, levels, value):
    """What a program's tile shows of its reward path."""
    maximum = levels[-1][0]
    reached = min(sum(value >= threshold for threshold, _ in levels), len(levels) - 1)
    row.attrib.update(num_levels=str(len(levels)), num_tickets=str(maximum),
                      num_tickets_earned=str(min(value, maximum)),
                      tickets_to_next_reward=str(max(0, levels[reached][0] - value)))
    tile_reward(dd, node, row, 'next_reward', levels[reached][1])
    tile_reward(dd, node, row, 'final_reward', levels[-1][1])


# The newer Programs pages (prog_ProgramDetails, prog_ProgramMissions) list the missions by kind, in the order of their
# own captions: Daily, Moments, Stat, Conquest, Collections, Showdown, PXP, Card Series and Exchange Missions.
MISSION_KINDS = {'moment': 1, 'conquest': 3, 'collection': 4, 'showdown': 5, 'pxp': 6, 'exchange': 8}
SHOWN_CARDS = 10
ANY_PLAYER = 10


@dataclass(frozen=True)
class MissionRow:
    kind: int
    name: str
    description: str
    done: int
    target: int
    points: int
    selector: tuple = ()
    length: str = ''
    difficulty: str = ''
    actor: object = None
    criteria: tuple = ()


def eligible_cards(dd, selector):
    """The cards a mission counts, the best first (kept: the card list doesn't change while the game runs)."""
    kept = dd.__dict__.setdefault('_dd_eligible', {})
    if kept.get('cards') is not dd.cards:
        kept.clear()
        kept['cards'] = dd.cards
    if selector not in kept:
        found = []
        if selector and selector[0][0] == 'card':
            named = dict.fromkeys(resolve(dd, spec) for spec in selector[0][1])
            found = [dd.cards[item] for item in named if item in dd.cards]
        elif selector:
            found = [card for card in dd.cards.values() if matches(dd, card, selector)]
        kept[selector] = sorted(found, key=lambda card: (-card.rank, card.last, card.item))
    return kept[selector]


def mission_rows(dd, program):
    from dd_moments_catalog import actor
    units = saved_program(dd.state or {}, program).get('units', {})
    for task in shown(program):
        kind = MISSION_KINDS.get(task.stat) or (7 if task.selector and task.selector[0][0] == 'series' else 2)
        player, criteria = None, ()
        if task.scene:
            player, mode = actor(dd, task.scene), goal_mode(task.scene)
            criteria = *dd_moments.goal_texts(mode, task.scene.goals), *dd_moments.goal_texts(mode, task.scene.limits)
        yield MissionRow(kind, task.name, task.description or task.name, done(task, units), task.target, task.points,
                         task.selector, length(task), task.difficulty if task.scene else '', player, criteria)


def mission_types(dd, node, parent, rows, *, detail=-1):
    """`detail` is the kind whose missions also name the players who count (program.mission_details)."""
    rows = list(rows)
    owned = dd.playable(dd.state) if dd.has_team else set()
    squad = list(dict.fromkeys(dd_growth.squad_items(dd.active_squad()))) if dd.has_team else []

    def card(holder, tag, face, **extra):
        return node(holder, tag, **dd.grown(face).fields(), card_owned=int(face.item in owned), **extra)

    holder = node(parent, 'mission_types')
    for kind in sorted({row.kind for row in rows}):
        mine = [row for row in rows if row.kind == kind]
        finished = [row for row in mine if row.done >= row.target]
        faces = [] if kind == 1 else list({face.item: face for row in mine
                                           for face in eligible_cards(dd, row.selector)}.values())
        entry = node(holder, 'mission_type', type=kind, num_missions=len(mine), missions_complete=len(finished),
                     earned_tickets=sum(row.points for row in finished), num_eligible=len(faces))
        faces.sort(key=lambda face: (face.item not in owned, -face.rank))
        shown = faces[:SHOWN_CARDS]
        display = node(node(entry, 'display_sets'), 'display_set',
                       more_cards_string=f'+{len(faces) - len(shown)} more' if len(faces) > len(shown) else '')
        cards = node(display, 'display_cards')
        for face in shown:
            card(cards, 'display_card', face)
        for row in mine if kind == 1 else ():
            # One card a Moment, in the missions' order; an empty place where no player is named.
            place = (card(cards, 'display_card', row.actor) if row.actor else
                     node(cards, 'display_card', id=0, card_owned=0))
            node(node(place, 'moments'), 'moment', difficulty=row.difficulty)
        missions = node(entry, 'missions')
        for row in mine:
            complete = int(row.done >= row.target)
            line = node(missions, 'mission', name=row.name, description=row.description, reward=row.points,
                        num_complete=row.done, num_needed=row.target, length_string=row.length, is_complete=complete,
                        progress_complete=100 * row.done // max(1, row.target), position=ANY_PLAYER, pitcher_role=-1)
            criteria = node(line, 'criterias')
            for text in row.criteria:
                node(criteria, 'criteria', name=row.name, description=text, reward=row.points, is_complete=complete)
            if kind != detail:
                continue
            counted = ({face.item for face in eligible_cards(dd, row.selector)} if row.selector else
                       {row.actor.item} if row.actor else set(squad))
            lineup = node(line, 'lineup_players')
            for own in squad:
                if own in counted:
                    card(lineup, 'lineup_player', dd.cards[own])
            others = node(line, 'eligible_players')
            for face in sorted((face for face in eligible_cards(dd, row.selector) if face.item not in squad),
                               key=lambda face: (face.item not in owned, -face.rank))[:SHOWN_CARDS]:
                card(others, 'eligible_player', face)


def show_impact(dd, node, lineups):
    """View Squad on a program's page: the programs that the cards in each part of the squad still help with."""
    from dd_affinity import PROGRAMS as affinity
    squad, wanted = dd.active_squad(), {}
    for program in (*PROGRAMS.values(), *affinity):
        units = saved_program(dd.state, program).get('units', {})
        wanted[program.name] = {task.selector for task in shown(program)
                                if task.selector and not task.scene and done(task, units) < task.target}
    for group in ('lineup', 'bench', 'starters', 'relief'):
        cards = [dd.cards[item] for item in dd_growth.squad_items(squad, (group,))]
        rows = node(lineups.find(group), 'impacted_programs')
        for name, selectors in wanted.items():
            if any(matches(dd, card, selector) for selector in selectors for card in cards):
                node(rows, 'impacted_program', name=name)


def emit_program(dd, node, parent, program, *, detail=False):
    import dd_wheel
    saved = saved_program(dd.state or {}, program)
    value = saved.get('points', 0)
    maximum = program.maximum
    visible = min(value, maximum)
    reached = sum(visible >= threshold for threshold, _ in program.levels)
    upcoming = min(reached, len(program.levels) - 1)
    final = next((reward for reward in program.levels[-1][1] if reward.kind in ('card', 'pack', 'item')), None)
    fields = economy.item_fields(dd, resolve(dd, final.value)) if final and final.kind == 'card' else {}
    tile = f'ANN_WIDEHALF_{program.color}' if program.color else ''
    points_display = maximum > MOST_STARS
    row = node(parent, 'program', id=program.id, name=program.name if detail else program.short,
               name_short=program.short,
               program_group_id=program.group, subtitle=program.subtitle, description=program.subtitle,
               team_id=program.club if program.club is not None else -1,
               featured_label_rtay_8i_=program.subtitle, texture_name=tile,
               actionshot_id=fields.get('actionshot_id', 0), tickets_earned=visible, ticket_earned=visible,
               max_program_tickets=maximum, total_program_tickets=maximum, max_tickets=maximum,
               total_tickets=maximum, xp_earned=value, xp_earned_apao34n_=f'{visible:,}',
               num_rewards_redeemed=reached, current_level=max(reached, 1),
               next_level=upcoming + 1, xp_to_next_level=program.levels[upcoming][0] - visible,
               percent_complete=100 * visible // maximum, is_complete=int(visible == maximum), current_stage=0,
               program_type='POINTS' if points_display else 'STARS', ui_type=2 if points_display else 1,
               mission_repeatable=int(any(task.repeatable for task in program.tasks)),
               **tile_counts(program, saved.get('units', {})),
               **{TRACK_CURRENCY: CURRENCY_AFFINITY if program.club is not None else CURRENCY_STARS})
    featured = node(row, 'featured_items')
    if final:
        reward_face(dd, node, featured, final, tag='featured_item')
    tile_progress(dd, node, row, program.levels, value)
    dd_wheel.show(dd, node, row, program.id, value - maximum, saved.get('bonus', 0))
    if detail:
        rows = list(mission_rows(dd, program))
        row.attrib.update(num_missions=str(len(rows)), flavor_title=program.name, flavor_body=program.subtitle,
                          num_missions_complete=str(sum(mission.done >= mission.target for mission in rows)),
                          has_flavor_text=str(int(bool(program.subtitle))))
        mission_types(dd, node, row, rows)
        stage = node(node(row, 'stages'), 'stage', stage=0, is_unlocked=1)
        groups = defaultdict(list)
        for task in shown(program):
            groups[task.group].append(task)
        units = saved.get('units', {})
        descriptions = dict(program.group_descriptions)
        for group, tasks in groups.items():
            container = node(stage, 'goals', id=local_id('group', f'{program.id}:{group}'),
                             name=group, description=descriptions.get(group) or group, type=2,
                             is_group=1, type_tab=0, mode_name=', '.join(tasks[0].modes), is_complete=0)
            for task in tasks:
                task_row(dd, node, container, program, task, units)
        reward_path(dd, node, row, program.levels, visible, saved.get('tiers', ()))
    return row


def filter_reply(node, response):
    filters = node(response, 'filters')
    tabs = node(filters, 'program_groups')
    for category, name in ((THEMED, 'Themed'), (PLAYER, 'Player'), (SPOTLIGHT, 'Spotlight'), (LEGACY, 'My Legacy')):
        node(tabs, 'program_group', id=category, name=name, program_group_id=category)
    node(response, 'filter', id=THEMED, name='Themed')


def program_reply(dd, node, response, route, params, *, extra_programs=()):
    content = {**PROGRAMS, **{program.id: program for program in extra_programs}}
    if route == 'program.find_active' and str(params.get('program_group_name', '')).casefold() == 'multiplayer':
        emit_program(dd, node, response, PROGRAMS[FOREVER])
        return True
    if route == 'program.get_filter':
        filter_reply(node, response)
        return True
    if route == 'program.squad_impact':         # the title reads nothing of this answer, but asks for the squad next
        dd.programs_asked = True
        return True
    requested = int(params.get('program_id', 0) or 0)
    if requested:
        program = content.get(requested)
        if program is None:
            return False
        if route in ('program.view', 'program.overview'):
            emit_program(dd, node, response, program, detail=True)
        elif route in ('program.mission_details', 'mission.view_client'):
            units = saved_program(dd.state or {}, program).get('units', {})
            if route == 'program.mission_details':
                mission_types(dd, node, response, mission_rows(dd, program),
                              detail=int(params.get('mission_type') or -1))
            parent = node(response, 'missions', id=program.id)
            for task in shown(program):
                task_row(dd, node, parent, program, task, units, tag='mission')
        else:
            return False
        return True
    return False


def progress_row(node, parent, identifier, name, value, maximum, goals):
    """One program for program.all_progress. The post game compares the reply with the one from before the game and
    reads only this of it (main+0x8e3070): the points, and the goals of a stage, all in one list."""
    row = node(parent, 'program', id=identifier, name=name, tickets_earned=min(value, maximum),
               total_program_tickets=maximum)
    listed = node(node(node(row, 'stages'), 'stage', stage=0, is_unlocked=1), 'goals')
    for number, title, done, target in goals:
        node(listed, 'goal', id=number, name=title, progress_current=done, progress_max=target)


def program_progress(dd, node, parent, program):
    saved = saved_program(dd.state or {}, program)
    progress_row(node, parent, program.id, program.name, saved.get('points', 0), program.maximum,
                 [(moment_id(program, task) if task.scene else local_id('task', f'{program.id}:{task.key}'), task.name,
                   done(task, saved.get('units', {})), task.target) for task in shown(program)])


def list_programs(dd, node, response, route, params, xp_path):
    """`xp_path` writes the XP Reward Path, which dd_progression.py has."""
    if route == 'program.all_progress':
        from dd_affinity import PROGRAMS as affinity
        for program in (*PROGRAMS.values(), *affinity):
            program_progress(dd, node, response, program)
        xp_path(response)
        return True
    requested_group = params.get('program_group_id', params.get('filter_id', params.get('program_category', 0)))
    group = GROUP_ALIASES.get(str(requested_group).casefold())
    if group is None:
        group = int(requested_group) if str(requested_group).isdigit() else 0
    entries = [program for program in PROGRAMS.values() if group in (0, program.group)]
    first = entries[0] if entries else None
    node(response, 'active_program', id=first.id if first else 0, name_short=first.name if first else '')
    parent = node(response, 'programs', display_mode=0, has_new_programs=int(bool(entries)))
    for program in entries:
        emit_program(dd, node, parent, program)
    if group in (0, 10000):
        xp_path(parent)
    return True


GROUP_ALIASES = {'themed': THEMED, 'player': PLAYER, 'spotlight': SPOTLIGHT, 'my legacy': LEGACY,
                 'multiplayer': MULTIPLAYER, 'assorted programs': THEMED}


# ---- progress --------------------------------------------------------------------------------------------------------
def saved_program(state, program):
    saved = state.get('dd_programs', {}).get(str(program.id), {})
    if saved and program.club is not None and not saved.get('affinity_v2'):
        from dd_affinity import upgrade_progress
        return upgrade_progress(program, saved)
    return saved


def credit(dd, state, program, increments, game=''):
    """Count what a game, a Moment, a collection and so on was worth, {task key: units}, in the same save. The same
    `game` counts once."""
    counted = {key: count for key, count in increments.items() if count > 0}
    saved = saved_program(state, program)
    if not counted or game and game in saved.get('receipts', ()):
        return
    mutable_inventory(state)
    points, units, claimed = saved.get('points', 0), dict(saved.get('units', {})), set(saved.get('tiers', ()))
    for task in program.tasks:
        if task.stat == 'moment' and not task.scene:            # so many of the program's Moments
            counted[task.key] = sum(count for key, count in counted.items() if key.startswith('moment-')
                                    and not saved.get('units', {}).get(key))
        count = counted.get(task.key, 0)
        if not count:
            continue
        before, target = units.get(task.key, 0), task.target * task.scale
        units[task.key] = after = before + count if task.repeatable else min(target, before + count)
        crossed = after // target - before // target
        points += crossed * task.points
        if task.reward and crossed:
            grant(dd, state, task.reward, source=program.name)
    for threshold, given in program.levels:
        if threshold <= points and threshold not in claimed:
            for reward in given:
                grant(dd, state, reward, source=program.name)
            claimed.add(threshold)
    kept = dict(points=points, tiers=sorted(claimed), units=units, bonus=saved.get('bonus', 0),
                receipts=[*saved.get('receipts', ()), *[game] * bool(game)][-RECEIPTS:])
    if program.club is not None:
        kept['affinity_v2'] = True
    state['dd_programs'] = {**state.get('dd_programs', {}), str(program.id): kept}


def reach(dd, state, kind, which, count=1):
    """Credit every mission that asks for this collection, Showdown, map or exchange."""
    for program in PROGRAMS.values():
        credit(dd, state, program, {task.key: count for task in program.tasks
                                    if task.stat == kind and task.link == which})


def units_of(line, stat):
    """What a card did in a game, out of its line in the report (ol_report.py): innings in outs, Parallel XP in
    thirds."""
    if stat == 'pxp':
        return 3 * line.get('pxp', 0)
    if stat == 'extra_base_hits':
        return line.get('doubles', 0) + line.get('triples', 0) + line.get('home_runs', 0)
    if stat == 'on_base':
        return line.get('hits', 0) + line.get('walks', 0)
    if stat in LINE_NAMES:
        return line.get('stats', {}).get(LINE_NAMES[stat], 0)
    return line.get('pitching_outs' if stat == 'innings' else stat, 0)


def record_game(dd, state, report, side, mode, *, extra_programs=(), allowed_items=()):
    """Count a finished game for every program. Nobody plays online here, so what SDS asks for in its multiplayer modes
    counts in the others."""
    from dd_quest import ROOKIE_SKILL, reported_skills
    other = 'away' if side == 'home' else 'home'
    totals, stats = report['totals'], report.get('progress_stats', {})
    team = dict(stats.get(side, {}), hits=totals[side]['hits'], runs=totals[side]['runs'],
                wins=int(totals[side]['runs'] > totals[other]['runs']),
                strikeouts=stats.get(other, {}).get('batter_strikeouts', 0))
    team['innings'] = team.pop('pitching_outs', 0)
    lines = [(dd.cards[int(item)], line) for item, line in report.get('card_stats', {}).get(side, {}).items()
             if int(item) in allowed_items and int(item) in dd.cards] if dd else []
    skills = reported_skills(report, ROOKIE_SKILL)          # hitting, pitching
    for program in (*PROGRAMS.values(), *extra_programs):
        known, increments = saved_program(state, program).get('units', {}), {}
        for task in program.tasks:
            if (task.stat in LINKS or task.stat == 'moment' or mode not in task.modes and task.modes[-1] in SOLO_MODES
                    or not task.repeatable and known.get(task.key, 0) >= task.target * task.scale):
                continue
            if task.difficulty and (skills[task.stat in PITCHING_STATS] - ROOKIE_SKILL
                                    < dd_growth.SKILL_NAMES.index(task.difficulty)):
                continue
            if not task.selector and task.stat in team:
                increments[task.key] = team[task.stat]
                continue
            # Only who did something has to be looked up.
            increments[task.key] = sum(units for card, line in lines if (units := units_of(line, task.stat))
                                       and matches(dd, card, task.selector))
        credit(dd, state, program, increments, report['game_uuid'])
    legacy_icons(dd, state)


def legacy_icons(dd, state):
    """The icons of My Legacy that programs ask for, for what the player has done in all his games."""
    totals = dict(current(state).get('stats', {}))
    totals['pxp'] = sum(row.get('xp', 0) for row in state.get('card_growth', {}).values())
    kept = state.get('legacy_icons', ())
    for stat, count, name in LEGACY_ICONS:
        if totals.get(stat, 0) >= count and name not in kept:
            grant(dd, mutable_inventory(state), thing('Icon', name), source='My Legacy')
            kept = state['legacy_icons'] = [*kept, name]


def adopt(state):
    """Once for a save from before SDS's programs had SDS's numbers. What is missing for a finished step is paid with
    the next points."""
    kept = state.get('dd_programs', {})
    if not any(int(number) in OLD_NUMBERS for number in kept) and 'stars' not in state.get('progression', {}):
        return
    moved = {str(OLD_NUMBERS.get(int(number), number)): saved for number, saved in kept.items()}
    old = state.get('progression', {})
    if 'stars' in old:
        stats = old.get('stats', {})
        moved[str(STARTER)] = dict(
            points=old['stars'], tiers=[step for step, _ in PROGRAMS[STARTER].levels if step <= old['stars']],
            units={task.key: min(stats[key], task.target * task.scale) for task in PROGRAMS[STARTER].tasks
                   for key in (OLD_STARTER.get(task.key, task.stat),) if stats.get(key)}, receipts=[])
        state['progression'] = {key: value for key, value in old.items() if key != 'stars'}
    state['dd_programs'] = moved
