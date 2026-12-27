"""The game's own Conquest maps: names, pictures, rewards and boards.

Rewards per map (prize cards, hidden packs, completion packs, items, XP, Stubs, repeatable) are the live game's, as
recorded by ShowZone and showdd.io. Only the Field of Dreams goal list is recorded: `make_goals` spreads the other
maps' completion rewards over goals worded like it.
"""

from dataclasses import dataclass
from itertools import count as counting

from dd_conquest_layouts import CLUBS, GRID, LAYOUTS, MINE
import dd_economy as economy
import dd_programs as programs
from dd_mini_catalog import (
    ALL_STAR_CHOICE, ALL_STAR_NIGHT, BALLIN, BULLPEN_BASH, BUNDLE_5, BUNDLE_10, BUNDLE_20, CHASE_28, CHASE_29, DELUXE,
    DELUXE_ALL_STAR, DELUXE_CITYSCAPES, DELUXE_DEADLINE, DELUXE_MURAL, DELUXE_NEW_THREADS, DELUXE_SUMMER,
    DELUXE_VINTAGE, HEADLINERS, JUMBO, LIVE_85, PIPELINE_CHOICE, PREMIER, SHOW, SPOTLIGHT_APRIL, ULTRA, VAULT,
)
from dd_packs import (
    BY_NAME, DELUXE_CHOICE, DERBY_CHOICE, DRAFT as DRAFT_CHOICE, FINEST_PACKS, PREMIER_CHOICE, PREMIER_OPTIONS,
    RISING_ROOKIES, SPRING_BREAKOUT, ULTRA_OPTIONS, chase_pack, choice,
)
from dd_rewards import Reward, card, item, pack, product, stubs, xp


# SDS's maps and their pictures, newest first after Batter Up. Turkey, Car and Finest have no picture in the Switch
# game files.
MAPS = (
    ('Batter Up 1', 'BATTERUPONE'),
    ('Batter Up 2', 'BATTERUPTWO'),
    ('Batter Up 3', 'BATTERUPTHREE'),
    ('Turkey', ''),
    ('Car', ''),
    ('Finest', ''),
    ('Spooky', 'SPOOKY'),
    ('Bat', 'BAT'),
    ('Ghost', 'GHOST'),
    ('Postseason', 'POSTSEASON'),
    ('Fall', 'FALL'),
    ('Subway', 'SUBWAY'),
    ('Lightning', 'LIGHTNING'),
    ('Shark Map', 'SHARK'),
    ('Pipeline', 'PIPE'),
    ('Field of Dreams', 'CORN'),
    ('Trade Deadline', 'THREADS'),
    ('Hall of Fame', 'HOF'),
    ('2026 MLB Draft', 'DRAFT'),
    ('2026 All-Star Game', 'ASG'),
    ('Dog', 'DOG'),
    ('Summer', 'SUMMER'),
    ('Dad', 'DAD'),
    ('Planet', 'PLANET'),
    ('Lou Gehrig Day', 'LOU'),
    ('Vintage', 'VINTAGE'),
    ('May Flowers', 'FLOWERS'),
    ('Mural', 'MURAL'),
    ('Mom', 'MOM'),
    ('Cityscapes', 'CITY'),
    ('Mexico City Series', 'MEXICO'),
    ('42', '42'),
    ('April Showers', 'APRIL_SHOWERS'),
    ('Egg Map', 'EGG'),
    ('USA West', 'WEST'),
    ('USA Central', 'CENTRAL'),
    ('USA East', 'EAST'),
    ('World Baseball Classic', 'WBC'),
)

CHASE_21, CHASE_26 = chase_pack(21, 'Adrian Beltre', 'Awards'), chase_pack(26, 'Jorge Posada', 'Subway')
ULTRA_CHOICE = pack(product('Ultra Choice Pack', 'Choose 1 Ultra Pack.', 'CPACK_RANDOM_ULTRA',
                            rounds=((1, ULTRA_OPTIONS),)))
PREMIER_PIPELINE = PREMIER_OPTIONS[1]
LIVE_88 = pack(economy.LIVE88)
FINEST_3 = FINEST_PACKS[2]
WBC_GOLD = BY_NAME['World Baseball Classic Gold Player Pack']
JUNE_SPOTLIGHT, JULY_SPOTLIGHT, AUGUST_SPOTLIGHT = (BY_NAME[f'{month} Spotlight Player Pack']
                                                    for month in ('June', 'July', 'August'))
JUNE_DROP_4 = BY_NAME['June Spotlight Monthly Pack']


def icon(name, stem):
    return item(name, sub_category_id=10005, texture_name_lg=f'ICON_{stem}_LG')


def banner(name, stem):
    return item(name, sub_category_id=10006, texture_name_sm=f'PROFILEBANNER_{stem}_SM')


def bat(name, stem):
    return item(f'{name} Bat Skin', 2, f'BATSKIN_{stem}', title=name, slot_type_id=0)


def socks(name, stem):
    return item(f'{name} Socks', 2, f'SOCK_STANCE_{stem}', title=name, slot_type_id=14)


CLASSIC_STADIUMS = tuple(
    item(name if name.endswith('Stadium') else f'{name} Stadium', 1, f'STADIUM_{stem}', title=name) for name, stem in (
        ('Crosley Field', 'CROSLEY_FIELD'), ('Forbes Field', 'FORBES_FIELD'), ('Griffith Stadium', 'GRIFFITH_STADIUM'),
        ('Polo Grounds', 'POLO_GROUNDS'), ('Shea Stadium', 'SHEA_STADIUM'), ('Shibe Park', 'SHIBE_PARK'),
        ("Sportsman's Park", 'SPORTSMANS_PARK'), ('Hubert H. Humphrey Metrodome', 'HUBERT_H_HUMPHREY'),
        ('Old Atlanta', 'OLD_ATLANTA'), ('Old Miami', 'OLD_MIAMI'), ('Old Texas', 'OLD_TEXAS'),
        ('Yankee Stadium', 'YANKEE_STADIUM_OLD')))


# What the live maps hide besides packs, in the order of the board's * marks. The pictures name these; which items the
# three choice packs offer is not recorded.
EXTRAS = {
    'USA East': (choice(
        'Legends Icon Pack', 'Choose 1 Legend Icon.',
        (icon(f'{name} Legend Icon', f'LEGEND_{stem}') for name, stem in (
            ('Hank Aaron', 'AARON'), ('Roberto Clemente', 'CLEMENTE'), ('Ken Griffey Jr.', 'GRIFFEY'),
            ('Derek Jeter', 'JETER'), ('Randy Johnson', 'JOHNSON'), ('Pedro Martinez', 'MARTINEZ'),
            ('Willie Mays', 'MAYS'), ('Cal Ripken Jr.', 'RIPKEN'), ('Jackie Robinson', 'ROBINSON'))),
        'CPACK_UNLOCKABLES_LEGENDS'),),
    'USA Central': (choice(
        'Legend Bat Skin Choice Pack', 'Choose 1 Legend Bat Skin.',
        (bat(f'LS {name}', f'LS{name.upper().replace(" ", "").replace(".", "")}') for name in (
            'Hank Aaron', 'Roberto Clemente', 'Ken Griffey Jr.', 'Derek Jeter', 'Willie Mays', 'Jackie Robinson',
            'Babe Ruth', 'Lou Gehrig', 'Mickey Mantle', 'Stan Musial', 'Duke Snider', 'Brooks Robinson',
            'Honus Wagner')),
        'BOX_BATSKIN_LEGENDS'),),
    'USA West': (choice('Classic Stadium Choice Pack', 'Choose 1 Classic Stadium.', CLASSIC_STADIUMS[:7],
                        'CPACK_STADIUM_CLASSIC'),),
    'World Baseball Classic': (bat('World Baseball Classic', 'WBC_WBC'),),
    'May Flowers': (item('Orioles City Connect 2023 Uniform', texture='UNI_BAL-CC1H', title='Orioles City Connect 2023',
                         sub_category_id=10007, sub_texture_name='UNI_BAL-CC1H'),),
    'Spooky': (icon("Jack-O'-Lantern Icon", 'JACKOLANTERN'), bat('Wolf Howl', 'WOLFATTACK'),
               icon('Zombie Icon', 'ZOMBIE'), banner('Ghoulish Goats Banner', 'GHOUL_GOAT'),
               icon('Horrified Cupcake Icon', 'CUPCAKE')),
    'Postseason': (bat('Postseason', 'POSTSEASON'),),
    'Lightning': (JUNE_DROP_4,),
    'Shark Map': (icon('Shark Icon', 'ANIMALS_SHARK'), bat('Shark Tooth', 'SHARKTOOTH'),
                  banner('Sharky The Conqueror Banner', 'SHARKY_CONQUER')),
    'Mexico City Series': (icon('Mexico City Series - San Diego Padres Icon', 'SD_MEXICO'),
                           icon('Mexico City Series - Arizona Diamondbacks Icon', 'AZ_MEXICO'),
                           banner('Mexico City Series 2026 Banner', 'MEXICO')),
    '42': (banner('Los Angeles Dodgers Nike City Connect Banner', 'LAD_CITYCONNECT2'),),
}
HIDDEN = {'S': (SHOW,), 'B': (BALLIN,), 'H': (HEADLINERS,), 'D': (DELUXE,), '5': (BUNDLE_5,), 'C': (DELUXE_CHOICE,),
          'V': (BALLIN,) * 5, 'P': (PREMIER,)}


@dataclass(frozen=True)
class Prizes:
    goals: tuple = ()               # (reward, count), each paid once by a goal of its own, the lesser ones first
    again: tuple = ()               # (reward, count) for finishing a repeatable map, paid on every run
    xp: int = 0
    repeatable: bool = True


FATHERS_DAY = socks("Father's Day", 'FATHERSDAY'), bat("Father's Day", 'FATHERSDAY')
MOTHERS_DAY = (socks("Mother's Day", 'MOTHERSDAY'), bat("Mother's Day", 'MOTHERSDAY'),
               banner("Mother's Day Banner", 'MOTHERSDAY'))
EGGS = item('Yellow Egg', texture='VOUCHER_EGG_YELLOW'), item('Blue Egg', texture='VOUCHER_EGG_BLUE')


def each(*rewards):
    return tuple((reward, 1) for reward in rewards)


PRIZES = {
    'Turkey': Prizes(xp=5000, goals=(
        (HEADLINERS, 1), (BALLIN, 10), *each(DELUXE_CHOICE, PREMIER, PREMIER_CHOICE, ULTRA, VAULT, CHASE_29))),
    'Car': Prizes(xp=5000, goals=(
        (HEADLINERS, 2), (BALLIN, 6), (BUNDLE_10, 5), *each(DELUXE_CHOICE, PREMIER_CHOICE, ULTRA_CHOICE))),
    'Finest': Prizes(xp=5000, goals=(
        (HEADLINERS, 2), *each(BALLIN, DELUXE_CHOICE, PREMIER, VAULT, CHASE_29, FINEST_3))),
    'Spooky': Prizes(xp=5000, again=each(HEADLINERS), goals=(
        *each(HEADLINERS, BALLIN, DELUXE_CHOICE), (PREMIER_CHOICE, 2),
        *each(CHASE_29, card('Willie Mays', 'Spooky', 99)))),
    'Bat': Prizes(xp=5000, goals=(
        *each(HEADLINERS, BALLIN, DELUXE), (DELUXE_CHOICE, 2), *each(PREMIER_CHOICE, VAULT, CHASE_29))),
    # Its record doesn't tell choice packs from random ones, nor give the XP: these follow the maps around it.
    'Ghost': Prizes(xp=5000, goals=(
        *each(HEADLINERS, BALLIN, BUNDLE_5, DELUXE_CHOICE), (PREMIER_CHOICE, 2), *each(VAULT, CHASE_28))),
    'Postseason': Prizes(xp=5000, goals=(
        *each(HEADLINERS, BALLIN, BUNDLE_5, JUMBO, DELUXE_CHOICE), (PREMIER_CHOICE, 2), (VAULT, 2))),
    'Fall': Prizes(xp=5000, goals=(
        *each(HEADLINERS, JUMBO, DELUXE_CHOICE, PREMIER_CHOICE, ULTRA), (VAULT, 2), (CHASE_26, 1))),
    'Subway': Prizes(xp=5000, repeatable=False, goals=each(
        HEADLINERS, BALLIN, DELUXE_CHOICE, PREMIER, ALL_STAR_CHOICE, LIVE_85, VAULT)),
    'Lightning': Prizes(xp=5000, repeatable=False, goals=each(
        HEADLINERS, BALLIN, DELUXE_CHOICE, PREMIER, JUNE_SPOTLIGHT, JULY_SPOTLIGHT, AUGUST_SPOTLIGHT, VAULT)),
    'Shark Map': Prizes(xp=5000, goals=each(
        SHOW, DELUXE_CHOICE, PREMIER_PIPELINE, ALL_STAR_CHOICE, DERBY_CHOICE, LIVE_88, ULTRA_CHOICE, VAULT, CHASE_21)),
    'Pipeline': Prizes(xp=5000, goals=(
        (HEADLINERS, 2), *each(BALLIN, BUNDLE_5), (DELUXE, 2), *each(PREMIER, PIPELINE_CHOICE))),
    'Trade Deadline': Prizes(xp=5000, goals=(
        *each(HEADLINERS, BALLIN), (BUNDLE_5, 2), (DELUXE_CHOICE, 1), (DELUXE_DEADLINE, 2), (DELUXE_NEW_THREADS, 2))),
    'Hall of Fame': Prizes(xp=5000, repeatable=False, goals=(
        *each(HEADLINERS, SHOW, DELUXE), (DELUXE_CHOICE, 2), *each(RISING_ROOKIES, ALL_STAR_NIGHT))),
    '2026 MLB Draft': Prizes(xp=5000, again=each(DRAFT_CHOICE), goals=(
        *each(HEADLINERS, SHOW), (BALLIN, 2), *each(DELUXE_CHOICE, DELUXE_ALL_STAR))),
    '2026 All-Star Game': Prizes(xp=5000, goals=(
        *each(HEADLINERS, BALLIN), (BUNDLE_5, 2), (DELUXE, 2), *each(DELUXE_CHOICE, PREMIER, DELUXE_ALL_STAR))),
    'Dog': Prizes(xp=5000, goals=(
        (HEADLINERS, 2),
        *each(BALLIN, BUNDLE_5, DELUXE, DELUXE_CHOICE, PREMIER, card('Greg Maddux', 'All-Star', 96)))),
    'Summer': Prizes(xp=4000, goals=(
        (HEADLINERS, 3), (SHOW, 2), (DELUXE, 2),
        *each(DELUXE_SUMMER, PREMIER, LIVE_85, card('Zach Neto', 'Summer', 95)))),
    'Dad': Prizes(xp=4000, goals=each(
        HEADLINERS, BALLIN, SHOW, DELUXE, DELUXE_CHOICE, *FATHERS_DAY, card('Bo Bichette', 'Milestone', 95))),
    'Planet': Prizes(xp=4000, goals=(
        (HEADLINERS, 1), (BALLIN, 3), (SHOW, 2),
        *each(DELUXE, DELUXE_CHOICE, SPRING_BREAKOUT, card('Jasson Dominguez', 'Topps Now', 94)))),
    'Lou Gehrig Day': Prizes(xp=4000, repeatable=False, goals=(
        (HEADLINERS, 2), (SHOW, 2), (JUMBO, 2), (DELUXE, 1))),
    'Vintage': Prizes(xp=4000, goals=(
        (SHOW, 3), *each(BALLIN, DELUXE, DELUXE_CHOICE, DELUXE_VINTAGE, card('Nolan Arenado', 'Vintage', 93)))),
    'May Flowers': Prizes(xp=4000, again=each(BUNDLE_20), goals=(
        (HEADLINERS, 2), (BALLIN, 1), (SHOW, 2), *each(DELUXE_CHOICE, card('Jim Rice', 'All-Star', 93)))),
    'Mural': Prizes(xp=4000, repeatable=False, goals=(
        (HEADLINERS, 4), (SHOW, 2), *each(DELUXE_MURAL, card('Ralph Kiner', 'Mural', 92)))),
    'Mom': Prizes(xp=4000, goals=(
        (SHOW, 3), *each(HEADLINERS, BALLIN, SPOTLIGHT_APRIL, *MOTHERS_DAY, card('Javier Baez', 'Topps Now', 92)))),
    'Cityscapes': Prizes(xp=4000, goals=(
        (HEADLINERS, 2), (BALLIN, 2), (SHOW, 2),
        *each(DELUXE, DELUXE_CITYSCAPES, card('Richie Sexson', 'Cityscapes', 90)))),
    'Mexico City Series': Prizes(xp=4000, goals=(
        *each(HEADLINERS, BALLIN), (SHOW, 2),
        *each(DELUXE, card('Ramón Laureano', 'Mexico City', 91), card('Zac Gallen', 'Mexico City', 91)))),
    '42': Prizes(xp=4500, repeatable=False, goals=(
        (SHOW, 2),
        *each(card('Drake Baldwin', 'Awards', 88), card('Leroy Matlock', 'The Negro Leagues', 88),
              card('Michael Fulmer', 'Awards', 88), card('Turkey Stearnes', 'The Negro Leagues', 90)))),
    'April Showers': Prizes(xp=4500, goals=(
        (SHOW, 3), *each(BALLIN, BULLPEN_BASH, card('Ryan Weathers', 'Topps Now', 90)))),
    'Egg Map': Prizes(xp=4500, goals=((SHOW, 3), (HEADLINERS, 2), *each(stubs(500), DELUXE, *EGGS))),
    'USA East': Prizes(xp=5000, goals=(
        (SHOW, 12), *each(SPRING_BREAKOUT, card('Joe Mack', 'Spring Breakout', 88),
                          card('George Lombard Jr.', 'Spring Breakout', 88)))),
    'USA Central': Prizes(xp=5000, goals=(
        (SHOW, 12), *each(SPRING_BREAKOUT, card('Liam Doyle', 'Spring Breakout', 88),
                          card('Bryce Rainer', 'Spring Breakout', 88)))),
    'USA West': Prizes(xp=5000, goals=(
        (SHOW, 12), *each(SPRING_BREAKOUT, card('Zyhir Hope', 'Spring Breakout', 88),
                          card('Colt Emerson', 'Spring Breakout', 88)))),
    'World Baseball Classic': Prizes(xp=4500, again=((WBC_GOLD, 2),), goals=(
        (SHOW, 7), *each(card('Tarik Skubal', 'World Baseball Classic', 86),
                         card('Alejandro Kirk', 'World Baseball Classic', 87),
                         card('Seiya Suzuki', 'World Baseball Classic', 88)))),
    'Batter Up 3': Prizes(again=each(stubs(300), xp(300))),
    'Batter Up 2': Prizes(again=each(stubs(200), xp(200))),
    'Batter Up 1': Prizes(again=each(stubs(75), xp(150))),
}


@dataclass(frozen=True)
class Goal:
    key: str
    target: int
    description: str
    rewards: tuple[Reward, ...]
    again: bool = False             # paid on every run of a repeatable map


RECORDED = {'Field of Dreams': tuple(Goal(*goal) for goal in (
    ('territories', 75, 'Capture 75 territories.', (HEADLINERS,)),
    ('fans', 70, 'Own 70m fans.', (BALLIN,)),
    ('enemy', 2, 'Capture two enemy Strongholds.', (SHOW,) * 5),
    ('enemy', 4, 'Capture four enemy Strongholds.', (DELUXE,)),
    ('enemy', 6, 'Capture six enemy Strongholds.', (DELUXE,)),
    ('enemy', 8, 'Capture eight enemy Strongholds.', (DELUXE_CHOICE,)),
    ('enemy', 10, 'Capture 10 enemy Strongholds.', (PREMIER,)),
    ('strongholds', 13, 'Capture all enemy Strongholds on the map to earn five Ballin is a Habit Packs!',
     (BALLIN,) * 5),
    ('territories', 186, 'Capture all territories and complete the Field of Dreams Map!', (PREMIER_CHOICE, xp(5000))),
))}


@dataclass(frozen=True)
class Board:
    id: int
    name: str
    description: str
    coords: dict
    strongholds: dict
    start: int
    opening: dict                   # tile: (owner, fans) of every territory that isn't open at the start
    goals: tuple[Goal, ...]
    hidden: dict
    repeatable: bool


NUMBERS = 'one two three four five six seven eight nine'.split()
STEPS = len(RECORDED['Field of Dreams']) - 2


def wording(key, count):
    if key == 'fans':
        return f'Own {count}m fans.'
    if key == 'territories':
        return f'Capture {count} territories.'
    return f"Capture {NUMBERS[count - 1] if count < 10 else count} enemy Stronghold{'s' if count > 1 else ''}."


def make_goals(title, prizes, territories, clubs, fans):
    """Goals set out like the recorded ones: some territories, some fans, every so many Strongholds, then all of them.
    The game's goal panel shows one reward to a goal."""
    many = 5 * round(territories * (.08 if clubs else .15))
    everything = (('strongholds', clubs + 1, 'Capture all enemy Strongholds on the map!') if clubs else
                  ('territories', many, wording('territories', many)),
                  ('territories', territories, f'Capture all territories and complete the {title}!'))
    again = [Goal(*goal, (reward,) * count, again=True)
             for goal, (reward, count) in zip(everything[-len(prizes.again):], prizes.again)]
    if not prizes.goals:
        return tuple(again)
    *stacks, last = [(reward,) * count for reward, count in prizes.goals]
    # Where there are fewer rewards than steps, the longest stack is dealt out over several.
    longest = max(stacks, key=len)
    parts = min(len(longest), max(1, STEPS - len(stacks) + 1))
    at = stacks.index(longest)
    stacks[at:at + 1] = [longest[part::parts] for part in range(parts)]
    battles = min(len(stacks) - 2, clubs - 1)
    more = len(stacks) - 2 - battles
    crowd = 5 * max(round(territories * .075), (fans + 14) // 5)
    steps = [('territories', many), ('fans', crowd),
             *(('enemy', round(part * clubs / (battles + 1))) for part in range(1, battles + 1)),
             *(('territories', 5 * round((many + (territories - many) * part / (more + 1)) / 5))
               for part in range(1, more + 1))]
    return (*(Goal(*step, wording(*step), rewards) for step, rewards in zip(steps, stacks)),
            Goal(*everything[0], last), Goal(*everything[1], (xp(prizes.xp),)), *again)


def read_board(name):
    """(coords, strongholds, start, opening, hidden) of a map."""
    layout = LAYOUTS[name]
    clubs, prizes, extras = iter(layout.clubs.split()), iter(layout.hidden), iter(EXTRAS.get(name, ()))
    coords, strongholds, opening, hidden = {}, {}, {}, {}
    for row, line in enumerate(layout.rows, layout.first):
        for col, mark in enumerate(line):
            if mark == '.':
                continue
            tile = GRID[row, col]
            coords[tile] = row, col
            if mark == '@':
                start, strongholds[tile] = tile, MINE
            elif mark in '+23456789':
                opening[tile] = MINE, int(mark.replace('+', '1'))
            elif mark in 'SXc':
                opening[tile] = club, _ = CLUBS.index(next(clubs)), 1 if mark == 'c' else 2 + tile % 5
                if mark != 'c':
                    strongholds[tile] = club
            if mark in '?X':
                prize = next(prizes)
                hidden[tile] = (next(extras),) if prize == '*' else HIDDEN[prize]
    opening[start] = MINE, (layout.fans or 17) - sum(fans for owner, fans in opening.values() if owner == MINE)
    return coords, strongholds, start, opening, hidden


def make_board(identifier, name):
    coords, strongholds, start, opening, hidden = read_board(name)
    prizes, title = PRIZES.get(name), f"{name.removesuffix(' Map')} Map"
    goals = RECORDED.get(name) or make_goals(title, prizes, len(coords), len(strongholds) - 1,
                                             sum(fans for owner, fans in opening.values() if owner == MINE))
    # Worded like the recorded Field of Dreams text, which names an Exclusive Player Item too.
    lead = 'Exclusive Player Item, ' if prizes is None or prizes.goals and prizes.goals[-1][0].kind == 'card' else ''
    return Board(identifier, name, f'Conquer the {title} to earn {lead}Packs, Stubs, and more!', coords, strongholds,
                 start, opening, goals, hidden, prizes is not None and prizes.repeatable)


# Field of Dreams keeps the number that its program links to.
numbers = counting(33000, 10)
IDS = {name: 26310 if name == 'Field of Dreams' else next(numbers) for name, _ in MAPS}
programs.NUMBERS.update({('conquest', name): number for name, number in IDS.items()})
BOARDS = {identifier: make_board(identifier, name) for name, identifier in IDS.items()}
COVERS = {IDS[name]: f'CONQUEST_{art}' for name, art in MAPS if art}
