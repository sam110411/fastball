"""The game's own Conquest maps: names, pictures, rewards and boards.

Rewards per map (prize cards, hidden packs, completion packs, items, XP, Stubs, repeatable) are the live game's, as
recorded by ShowZone. Twenty boards are the live game's too (dd_conquest_layouts); the rest are drawn here. The live
goal lists are not published: `make_goals` spreads the completion rewards over goals worded like the recorded Field of
Dreams ones. Turkey and Trade Deadline have no published rewards.
"""

from dataclasses import dataclass
from random import Random

from dd_conquest_field import ROW_BASES, MINE
from dd_conquest_layouts import CLUBS, GRID, LAYOUTS
import dd_economy as economy
from dd_mini_catalog import (ALL_STAR_CHOICE, ALL_STAR_NIGHT, BALLIN, BULLPEN_BASH, BUNDLE_5, BUNDLE_20, CHASE_28,
                             CHASE_29, DELUXE, DELUXE_ALL_STAR, DELUXE_CITYSCAPES, DELUXE_DEADLINE, DELUXE_MURAL,
                             DELUXE_SUMMER, DELUXE_VINTAGE, HEADLINERS, JUMBO, LIVE_85, PIPELINE_CHOICE, PREMIER, SHOW,
                             SPOTLIGHT_APRIL, ULTRA, VAULT, chase_pack, tiered)
from dd_programs import DRAFT, FINEST_PACKS, WBC_SERIES, Reward, card, item, pack, product, stubs, xp
from dd_programs_015 import DERBY_CARDS


# SDS's maps and their pictures, newest first after Batter Up. None: a map whose name isn't known, so it isn't listed.
# Turkey and Finest have no picture in the Switch game files.
MAPS = (
    ('Batter Up 1', 'BATTERUPONE'),
    ('Batter Up 2', 'BATTERUPTWO'),
    ('Batter Up 3', 'BATTERUPTHREE'),
    ('Turkey', ''),
    None,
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
LIVE_88 = pack(economy.LIVE88)
FINEST_3 = pack(FINEST_PACKS[2])
DRAFT_CHOICE = pack(DRAFT)
WBC_GOLD = pack(product('World Baseball Classic Gold Player Pack', 'Contains 1 Gold World Baseball Classic player.',
                        'PACK_WBC_GOLD', series=WBC_SERIES, band=(80, 84)))
SPRING_BREAKOUT = pack(product(
    'Spring Breakout Two-Player Choice Pack', 'Choose 2 of 12 Diamond Spring Breakout player items.',
    'CPACK_SPRINGBREAKOUT', rounds=((2, tuple(card(name, 'Spring Breakout', 88) for name in (
        'Charlie Condon', 'Jesús Made', 'JJ Wetherholt', 'Kade Anderson', 'Lazaro Montes', 'Max Clark',
        'Michael Arroyo', 'Rainiel Rodriguez', 'Jamie Arnold', 'Eli Willits', 'Ryan Sloan', 'Franklin Arias'))),)))
DERBY = [card(name, '2026 Home Run Derby', rank) for name, rank, _ in DERBY_CARDS]
DERBY_CHOICE = tiered('2026 Home Run Derby Choice Pack', 'Choose 1 Red Diamond 2026 Home Run Derby player item.',
                      'CPACK_HRD2026', (10, tuple(DERBY[:2])), (3, tuple(DERBY[2:4])), (1, tuple(DERBY[4:])))
# Three of the live pack's cards are identified.
RISING_ROOKIES = pack(product('Rising Rookies Choice Pack', 'Choose 1 Red Diamond player item.', 'CPACK_RISING_ROOKIES',
                              rounds=((1, (card('Trey Yesavage', 'Cityscapes', 96),
                                           card('JJ Wetherholt', 'Cityscapes', 96),
                                           card('Samuel Basallo', 'Mural', 96))),)))


def spotlight(month, stem, low, high):
    """The live packs hold 16 cards of their month. The card list has no months, so this goes by the rating."""
    return pack(product(f'{month} Spotlight Player Pack', 'Contains 1 Spotlight Series player item.',
                        f'PACK_SPOTLIGHT_{stem}_ANY', series='Spotlight', band=(low, high)))


JUNE_SPOTLIGHT = spotlight('June', 'JUNE', 95, 96)
JULY_SPOTLIGHT = spotlight('July', 'JULY', 97, 98)
AUGUST_SPOTLIGHT = spotlight('August', 'AUG', 99, 99)


def icon(name, stem):
    return item(name, sub_category_id=10005, texture_name_lg=f'ICON_{stem}_LG')


def banner(name, stem):
    return item(name, sub_category_id=10006, texture_name_sm=f'PROFILEBANNER_{stem}_SM')


def bat(name, stem):
    return item(f'{name} Bat Skin', 2, f'BATSKIN_{stem}', title=name, slot_type_id=0)


def socks(name, stem):
    return item(f'{name} Socks', 2, f'SOCK_STANCE_{stem}', title=name, slot_type_id=14)


def choice(name, description, texture, options):
    return pack(product(name, description, texture, rounds=((1, tuple(options)),)))


# What the live maps hide besides packs. The pictures name these; which items each offers is not recorded.
EXTRAS = {
    'USA East': choice(
        'Legends Icon Pack', 'Choose 1 Legend Icon.', 'CPACK_UNLOCKABLES_LEGENDS',
        (icon(f'{name} Legend Icon', f'LEGEND_{stem}') for name, stem in (
            ('Hank Aaron', 'AARON'), ('Roberto Clemente', 'CLEMENTE'), ('Ken Griffey Jr.', 'GRIFFEY'),
            ('Derek Jeter', 'JETER'), ('Randy Johnson', 'JOHNSON'), ('Pedro Martinez', 'MARTINEZ'),
            ('Willie Mays', 'MAYS'), ('Cal Ripken Jr.', 'RIPKEN'), ('Jackie Robinson', 'ROBINSON')))),
    'USA Central': choice(
        'Legend Bat Skin Choice Pack', 'Choose 1 Legend Bat Skin.', 'BOX_BATSKIN_LEGENDS',
        (bat(f'LS {name}', f'LS{name.upper().replace(" ", "").replace(".", "")}') for name in (
            'Hank Aaron', 'Roberto Clemente', 'Ken Griffey Jr.', 'Derek Jeter', 'Willie Mays', 'Jackie Robinson',
            'Babe Ruth', 'Lou Gehrig', 'Mickey Mantle', 'Stan Musial', 'Ernie Banks', 'Honus Wagner'))),
    'USA West': choice(
        'Classic Stadium Choice Pack', 'Choose 1 Classic Stadium.', 'CPACK_STADIUM_CLASSIC',
        (item(name if name.endswith('Stadium') else f'{name} Stadium', 1, f'STADIUM_{stem}', title=name)
         for name, stem in (
             ('Crosley Field', 'CROSLEY_FIELD'), ('Forbes Field', 'FORBES_FIELD'),
             ('Griffith Stadium', 'GRIFFITH_STADIUM'), ('Polo Grounds', 'POLO_GROUNDS'),
             ('Shea Stadium', 'SHEA_STADIUM'), ('Shibe Park', 'SHIBE_PARK'), ("Sportsman's Park", 'SPORTSMANS_PARK')))),
    'World Baseball Classic': bat('World Baseball Classic', 'WBC_WBC'),
    'May Flowers': item('Orioles City Connect 2023 Uniform', texture='UNI_BAL-CC1H', title='Orioles City Connect 2023',
                        sub_category_id=10007, sub_texture_name='UNI_BAL-CC1H'),
}
HIDDEN = {'S': SHOW, 'B': BALLIN, 'H': HEADLINERS, 'D': DELUXE, '5': BUNDLE_5}


@dataclass(frozen=True)
class Prizes:
    packs: tuple = ()               # (pack, count) for the map's goals
    hidden: tuple = ()              # (pack, count), one to a territory, for a map without a layout
    cards: tuple = ()
    items: tuple = ()
    xp: int = 0
    stubs: int = 0
    repeatable: bool = False


PRIZES = {
    'Finest': Prizes(
        repeatable=True, xp=5000,
        hidden=((BUNDLE_5, 2), (DELUXE, 2), (BALLIN, 1), (HEADLINERS, 1)),
        packs=((HEADLINERS, 2), (BALLIN, 1), (DELUXE, 1), (PREMIER, 1), (VAULT, 1), (CHASE_29, 1), (FINEST_3, 1))),
    'Spooky': Prizes(
        repeatable=True, xp=5000,
        cards=(card('Willie Mays', 'Spooky', 99),),
        hidden=((BALLIN, 3), (HEADLINERS, 3), (DELUXE, 1)),
        packs=((HEADLINERS, 2), (BALLIN, 1), (DELUXE, 1), (PREMIER, 2), (CHASE_29, 1)),
        items=(icon("Jack-O'-Lantern Icon", 'JACKOLANTERN'), bat('Wolf Howl', 'WOLFATTACK'),
               icon('Zombie Icon', 'ZOMBIE'), banner('Ghoulish Goats Banner', 'GHOUL_GOAT'),
               icon('Horrified Cupcake Icon', 'CUPCAKE'))),
    'Bat': Prizes(
        repeatable=True, xp=5000,
        hidden=((BALLIN, 2), (BUNDLE_5, 2), (DELUXE, 1)),
        packs=((HEADLINERS, 1), (BALLIN, 1), (DELUXE, 3), (PREMIER, 1), (VAULT, 1), (CHASE_29, 1))),
    'Ghost': Prizes(
        repeatable=True,
        hidden=((DELUXE, 2), (HEADLINERS, 3), (BALLIN, 6)),
        packs=((HEADLINERS, 1), (BALLIN, 1), (BUNDLE_5, 1), (DELUXE, 1), (PREMIER, 2), (VAULT, 1), (CHASE_28, 1))),
    'Postseason': Prizes(
        repeatable=True, xp=5000,
        hidden=((DELUXE, 4), (HEADLINERS, 3), (BALLIN, 5)),
        packs=((HEADLINERS, 1), (BALLIN, 1), (BUNDLE_5, 1), (JUMBO, 1), (DELUXE, 1), (PREMIER, 2), (VAULT, 2)),
        items=(bat('Postseason', 'POSTSEASON'),)),
    'Fall': Prizes(
        repeatable=True, xp=5000,
        hidden=((BUNDLE_5, 1), (SHOW, 2), (DELUXE, 1)),
        packs=((VAULT, 2), (DELUXE, 1), (JUMBO, 1), (HEADLINERS, 1), (PREMIER, 1), (ULTRA, 1), (CHASE_26, 1))),
    'Subway': Prizes(
        xp=5000,
        packs=((HEADLINERS, 1), (BALLIN, 1), (DELUXE, 1), (PREMIER, 1), (ALL_STAR_CHOICE, 1), (LIVE_85, 1),
               (VAULT, 1))),
    'Lightning': Prizes(
        xp=5000,
        packs=((HEADLINERS, 1), (BALLIN, 1), (DELUXE, 1), (PREMIER, 1), (JUNE_SPOTLIGHT, 1), (JULY_SPOTLIGHT, 1),
               (AUGUST_SPOTLIGHT, 1), (VAULT, 1))),
    'Shark Map': Prizes(
        repeatable=True, xp=5000,
        hidden=((BUNDLE_5, 4),),
        packs=((VAULT, 1), (SHOW, 1), (DELUXE, 1), (ALL_STAR_CHOICE, 1), (DERBY_CHOICE, 1), (LIVE_88, 1),
               (CHASE_21, 1), (ULTRA, 1), (PREMIER, 1)),
        items=(icon('Shark Icon', 'ANIMALS_SHARK'), banner('Sharky The Conqueror Banner', 'SHARKY_CONQUER'),
               bat('Shark Tooth', 'SHARKTOOTH'))),
    'Pipeline': Prizes(
        repeatable=True, xp=5000,
        packs=((HEADLINERS, 2), (BALLIN, 1), (BUNDLE_5, 1), (DELUXE, 2), (PREMIER, 1), (PIPELINE_CHOICE, 1))),
    'Hall of Fame': Prizes(
        xp=5000,
        packs=((HEADLINERS, 1), (SHOW, 1), (DELUXE, 3), (RISING_ROOKIES, 1), (ALL_STAR_NIGHT, 1))),
    '2026 MLB Draft': Prizes(
        repeatable=True, xp=5000,
        packs=((HEADLINERS, 1), (SHOW, 1), (BALLIN, 2), (DELUXE, 1), (DELUXE_ALL_STAR, 1), (DRAFT_CHOICE, 1))),
    '2026 All-Star Game': Prizes(
        repeatable=True, xp=5000,
        packs=((BALLIN, 1), (HEADLINERS, 1), (BUNDLE_5, 2), (DELUXE, 3), (PREMIER, 1), (DELUXE_ALL_STAR, 1))),
    'Dog': Prizes(
        repeatable=True, xp=5000,
        cards=(card('Greg Maddux', 'All-Star', 96),),
        hidden=((SHOW, 6), (BALLIN, 2), (DELUXE, 2)),
        packs=((PREMIER, 1), (DELUXE, 2), (BALLIN, 1), (BUNDLE_5, 1), (HEADLINERS, 2))),
    'Summer': Prizes(
        repeatable=True, xp=4000,
        cards=(card('Zach Neto', 'Summer', 95),),
        hidden=((SHOW, 7), (BALLIN, 1), (HEADLINERS, 2), (DELUXE, 2)),
        packs=((LIVE_85, 1), (PREMIER, 1), (DELUXE_SUMMER, 1), (DELUXE, 2), (HEADLINERS, 3), (SHOW, 2))),
    'Dad': Prizes(
        repeatable=True, xp=4000,
        cards=(card('Bo Bichette', 'Milestone', 95),),
        hidden=((SHOW, 9), (BALLIN, 3), (HEADLINERS, 2), (DELUXE, 1)),
        packs=((DELUXE, 2), (BALLIN, 1), (HEADLINERS, 1), (SHOW, 1)),
        items=(bat("Father's Day", 'FATHERSDAY'),
               socks("Father's Day", 'FATHERSDAY'))),
    'Planet': Prizes(
        repeatable=True, xp=4000,
        cards=(card('Jasson Dominguez', 'Topps Now', 94),),
        packs=((HEADLINERS, 1), (SHOW, 2), (DELUXE, 2), (SPRING_BREAKOUT, 1), (BALLIN, 3))),
    'Lou Gehrig Day': Prizes(
        xp=4000,
        packs=((JUMBO, 2), (DELUXE, 1), (HEADLINERS, 2), (SHOW, 2))),
    'Vintage': Prizes(
        repeatable=True, xp=4000,
        cards=(card('Nolan Arenado', 'Vintage', 93),),
        packs=((SHOW, 3), (BALLIN, 1), (DELUXE, 2), (DELUXE_VINTAGE, 1))),
    'May Flowers': Prizes(
        repeatable=True,
        cards=(card('Jim Rice', 'All-Star', 93),),
        packs=((BUNDLE_20, 1),)),
    'Mural': Prizes(
        xp=4000,
        cards=(card('Ralph Kiner', 'Mural', 92),),
        packs=((DELUXE_MURAL, 1), (SHOW, 2), (HEADLINERS, 4))),
    'Mom': Prizes(
        repeatable=True, xp=4000,
        cards=(card('Javier Baez', 'Topps Now', 92),),
        packs=((SHOW, 3), (BALLIN, 1), (HEADLINERS, 1), (SPOTLIGHT_APRIL, 1)),
        items=(banner("Mother's Day Banner", 'MOTHERSDAY'), bat("Mother's Day", 'MOTHERSDAY'),
               socks("Mother's Day", 'MOTHERSDAY'))),
    'Cityscapes': Prizes(
        repeatable=True, xp=4000,
        cards=(card('Richie Sexson', 'Cityscapes', 90),),
        packs=((SHOW, 2), (BALLIN, 2), (HEADLINERS, 2), (DELUXE_CITYSCAPES, 1), (DELUXE, 1))),
    'Mexico City Series': Prizes(
        repeatable=True, xp=4000,
        cards=(card('Ramón Laureano', 'Mexico City', 91), card('Zac Gallen', 'Mexico City', 91)),
        packs=((SHOW, 2), (HEADLINERS, 1), (BALLIN, 1), (DELUXE, 1)),
        items=(icon('Mexico City Series - San Diego Padres Icon', 'SD_MEXICO'),
               icon('Mexico City Series - Arizona Diamondbacks Icon', 'AZ_MEXICO'),
               banner('Mexico City Series 2026 Banner', 'MEXICO'))),
    '42': Prizes(
        xp=4500,
        cards=(card('Drake Baldwin', 'Awards', 88), card('Leroy Matlock', 'The Negro Leagues', 88),
               card('Michael Fulmer', 'Awards', 88), card('Turkey Stearnes', 'The Negro Leagues', 90)),
        packs=((SHOW, 2),),
        items=(banner('Los Angeles Dodgers Nike City Connect Banner', 'LAD_CITYCONNECT2'),)),
    'April Showers': Prizes(
        repeatable=True, xp=4500,
        cards=(card('Ryan Weathers', 'Topps Now', 90),),
        packs=((SHOW, 3), (BALLIN, 1), (BULLPEN_BASH, 1))),
    'Egg Map': Prizes(
        repeatable=True, xp=4500,
        packs=((SHOW, 3), (HEADLINERS, 2), (DELUXE, 1)),
        items=(item('Yellow Egg', texture='VOUCHER_EGG_YELLOW'), item('Blue Egg', texture='VOUCHER_EGG_BLUE'))),
    'USA East': Prizes(
        repeatable=True, xp=5000,
        cards=(card('Joe Mack', 'Spring Breakout', 88), card('George Lombard Jr.', 'Spring Breakout', 88)),
        packs=((SHOW, 12), (SPRING_BREAKOUT, 1))),
    'USA Central': Prizes(
        repeatable=True, xp=5000,
        cards=(card('Liam Doyle', 'Spring Breakout', 88), card('Bryce Rainer', 'Spring Breakout', 88)),
        packs=((SHOW, 12), (SPRING_BREAKOUT, 1))),
    'USA West': Prizes(
        repeatable=True, xp=5000,
        cards=(card('Zyhir Hope', 'Spring Breakout', 88), card('Colt Emerson', 'Spring Breakout', 88)),
        packs=((SHOW, 12), (SPRING_BREAKOUT, 1))),
    'World Baseball Classic': Prizes(
        repeatable=True, xp=4500,
        cards=(card('Tarik Skubal', 'World Baseball Classic', 86),
               card('Alejandro Kirk', 'World Baseball Classic', 87),
               card('Seiya Suzuki', 'World Baseball Classic', 88)),
        packs=((SHOW, 7), (WBC_GOLD, 2))),
    'Batter Up 3': Prizes(
        repeatable=True, xp=300, stubs=300),
    'Batter Up 2': Prizes(
        repeatable=True, xp=200, stubs=200),
    'Batter Up 1': Prizes(
        repeatable=True, xp=150, stubs=75),
    # Not published.
    'Turkey': Prizes(
        repeatable=True, xp=5000, packs=((HEADLINERS, 2), (BALLIN, 1), (DELUXE, 1), (PREMIER, 1), (VAULT, 1))),
    'Trade Deadline': Prizes(
        repeatable=True, xp=5000, packs=((HEADLINERS, 1), (BALLIN, 1), (DELUXE, 1),
                                              (DELUXE_DEADLINE, 1), (PREMIER, 1))),
}


@dataclass(frozen=True)
class Goal:
    key: str
    target: int
    description: str
    rewards: tuple[Reward, ...]


@dataclass(frozen=True)
class Board:
    id: int
    name: str
    coords: dict
    strongholds: dict
    start: int
    owned: tuple                    # further tiles the user starts with, one fan each
    fans: int
    goals: tuple[Goal, ...]
    hidden: dict
    repeatable: bool


NUMBERS = ('', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven',
           'twelve')


def make_goals(name, prizes, territories, owned, clubs, fans):
    steps = [('enemy', count, f"Capture {NUMBERS[count]} enemy Stronghold{'s' if count > 1 else ''}.")
             for count in range(1, clubs)]
    steps += [('territories', count, f'Capture {count} territories.')
              for count in (owned + (territories - owned) * part // 5 for part in (2, 1, 3, 4))]
    steps += [('fans', fans + extra, f'Own {fans + extra}m fans.') for extra in (10, 20, 30)]
    prize = [((reward,) * count) for reward, count in prizes.packs]
    if prizes.stubs:
        prize.append((stubs(prizes.stubs),))
    # The prize cards wait at the strongholds; everything else that is left is for the last two goals.
    every = ('enemy', clubs, 'Capture all enemy Strongholds on the map!',
             prizes.cards or (prize.pop() if prize else ()))
    final = ('territories', territories, f"Capture all territories and complete the {name.removesuffix(' Map')} Map!",
             (*prizes.items, *((xp(prizes.xp),) if prizes.xp else ())) or (prize.pop() if prize else ()))
    while len(prize) > len(steps):
        prize[-2:] = [prize[-2] + prize[-1]]
    order = {'territories': 0, 'fans': 1, 'enemy': 2}
    chosen = sorted(steps[:len(prize)], key=lambda step: (order[step[0]], step[1]))
    return tuple(Goal(*step, rewards) for step, rewards in zip(chosen, prize)) + tuple(
        Goal(*step) for step in (every, final) if step[3])


CELLS = {tile: cell for cell, tile in GRID.items()}


def draw_board(index):
    """A made-up board for a map whose real one isn't known: (coords, strongholds, start)."""
    # The fixed canvas contains staggered rows. Vary the origin, height,
    # width and taper while keeping neighboring rows connected.
    offset = index % 4
    height = 4 + (index // 4) % 5
    left = 3 + index % 7
    width = 8 + (index * 5) % 9
    coords = {}
    for row in range(offset, offset + height):
        step = row - offset
        growth = (step * (1 + index % 3)) % 4
        begin = left + (step + index) % 3 - 1
        span = width + growth - int(step in (0, height - 1))
        coords.update((ROW_BASES[row] + col, (row, col)) for col in range(begin, begin + span))

    centre = offset + height // 2, left + width // 2
    start = min(coords, key=lambda tile: sum(abs(a - b) for a, b in zip(coords[tile], centre)))
    strongholds = {start: MINE}
    clubs = 2 + index % 7
    for slot in range(clubs):
        def spacing(tile):
            row, col = coords[tile]
            return min((row - coords[held][0]) ** 2 + (col - coords[held][1]) ** 2 for held in strongholds)

        tile = max((tile for tile in coords if tile not in strongholds), key=spacing)
        strongholds[tile] = (index * 7 + slot * 11) % 30

    return {tile: CELLS[tile] for tile in coords}, strongholds, start


def read_board(name):
    """(coords, strongholds, start, owned, hidden) of a map the live game's board is known for."""
    layout = LAYOUTS[name]
    clubs, prizes = iter(layout.clubs.split()), iter(layout.hidden)
    coords, strongholds, owned, hidden = {}, {}, [], {}
    for row, line in enumerate(layout.rows, layout.first):
        for col, mark in enumerate(line):
            if mark == '.':
                continue
            tile = GRID[row, col]
            coords[tile] = row, col
            if mark == '@':
                start, strongholds[tile] = tile, MINE
            elif mark == '+':
                owned.append(tile)
            if mark in 'SX':
                strongholds[tile] = CLUBS.index(next(clubs))
            if mark in '?X':
                prize = next(prizes)
                hidden[tile] = EXTRAS[name] if prize == '*' else HIDDEN[prize]
    return coords, strongholds, start, tuple(owned), hidden


def make_board(index, name):
    prizes = PRIZES[name]
    if name in LAYOUTS:
        coords, strongholds, start, owned, hidden = read_board(name)
        fans = LAYOUTS[name].fans or 17
    else:
        coords, strongholds, start = draw_board(index)
        owned, fans = (), 13 + index % 12
        packs = [reward for reward, count in prizes.hidden for _ in range(count)]
        hidden = dict(zip(Random(index).sample(sorted(coords.keys() - strongholds.keys()), len(packs)), packs))
    goals = make_goals(name, prizes, len(coords), 1 + len(owned), len(strongholds) - 1, fans)
    return Board(33000 + index * 10, name, coords, strongholds, start, owned, fans, goals, hidden, prizes.repeatable)


BOARDS = {board.id: board for board in (make_board(index, entry[0]) for index, entry in enumerate(MAPS) if entry)}
COVERS = {33000 + index * 10: f'CONQUEST_{entry[1]}' for index, entry in enumerate(MAPS) if entry and entry[1]}
