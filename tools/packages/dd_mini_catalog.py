"""The game's own Mini Seasons: titles, missions and rewards.

Reward totals per season (cards, packs, Stubs, XP, mission count) are the live game's, as recorded by ShowZone.
A mission marked # SDS has its published name, target and reward. The live game's other missions are not published,
so those rows only spread the season's real rewards over plain stat goals: replace them when the real ones turn up.
"""

from dataclasses import dataclass

import dd_economy as economy
from dd_programs import (DELUXE_OPTIONS, FINEST_PACKS, PREMIER_RANDOM, RANDOM_DELUXE, ULTRA_OPTIONS,
                         VAULT as VAULT_PACK, WBC_SERIES, WBC_UNIFORMS, Reward,
                         card, item, pack, players, product, stubs, wbc_card, xp)
from dd_programs_015 import APRIL_SPOTLIGHT


CLASSIC_GOAL = 26401
SKILLS = ('Rookie', 'Veteran', 'All-Star', 'Hall of Fame', 'Legend', 'G.O.A.T.')
SHOW = pack(economy.SHOW_PACK)
BALLIN = pack(economy.BALLIN)
HEADLINERS = pack(economy.HEADLINERS)
VAULT = pack(VAULT_PACK)
PREMIER = pack(PREMIER_RANDOM)
DELUXE = pack(RANDOM_DELUXE)
(DELUXE_MOONSHOT, _, DELUXE_DEADLINE, DELUXE_ALL_STAR, DELUXE_SUMMER, DELUXE_VINTAGE, DELUXE_MURAL,
 DELUXE_CITYSCAPES, _, _, DELUXE_NEW_THREADS, DELUXE_WBC) = DELUXE_OPTIONS
ULTRA = pack(product('Ultra Pack', 'Contains a random Ultra Pack.', 'PACK_RANDOM_ULTRA', draws=ULTRA_OPTIONS))
ULTRA_DEADLINE = ULTRA_OPTIONS[2]
FINEST_CHOICE = pack(FINEST_PACKS[0])


def bundle(count, texture):
    return pack(product(f'{count} The Show Packs Bundle', f'Contains {count} The Show Packs.', texture,
                        contents=(SHOW,) * count))


BUNDLE_5 = bundle(5, 'BOX_MINISEASONS_BUNDLE_5')
BUNDLE_10 = bundle(10, 'BOX_MINISEASONS_BUNDLE_10')
BUNDLE_20 = bundle(20, 'BOX_MINISEASONS_BUNDLE')
# The live pack costs as much as ten The Show Packs. Its item count is not published.
JUMBO = pack(product('JUMBO The Show Pack', 'Contains 10 The Show Packs.', 'PACK_THESHOW_JUMBO', contents=(SHOW,) * 10))
LIVE_85, LIVE_89 = (pack(product(f'Live Series Diamond {low}+ Pack', f'Contains 1 Live Series {low}+ OVR player.',
                                 f'PACK_LIVE_DIAMOND_{low}', series='Live', band=(low, 99))) for low in (85, 89))


def chase_pack(number, name, series):
    return pack(product(f'Chase Pack {number}',
                        f'Contains 1 Diamond player with a chance to find {series} Series {name}.',
                        f'PACK_CHASE{number}', series='Live', band=(85, 99), chase=card(name, series, 99)))


CHASE_28, CHASE_29 = chase_pack(28, 'Larry Walker', 'Finest'), chase_pack(29, 'Mike Trout', 'Awards')


def tiered(name, description, texture, *tiers):
    """A choice pack whose offer is one tier. Each tier is (one in, rewards), rarest first."""
    return pack(product(name, description, texture, rounds=((1, tiers[-1][1]),), tiers=tiers))


BULLPEN_BASH = tiered(
    'Bullpen Bash Choice Pack 1',
    'Choose 1 Diamond player item from one of two tiers: Rare (90 OVR) and Base (88 OVR).', 'CPACK_BULLPEN_BASH_01',
    (10, (card('Andrew Miller', 'Veteran', 90), card('Blake Treinen', '2nd Half Heroes', 90))),
    (1, (card('Griffin Jax', 'Contributor', 88), card('Jim Johnson', 'All-Star', 88),
         card('Garrett Cleavinger', 'Breakout', 88))))
ALL_STAR_CHOICE = tiered(
    '2026 All-Star Choice Pack',
    'Choose 1 Red Diamond player item from one of three tiers: Rare (97 OVR), Mid (96 OVR) and Base (95 OVR).',
    'CPACK_ASG2026',
    (10, players('2026 All-Star', (('Chris Sale', 97), ('James Wood', 97), ('Kevin McGonigle', 97),
                                   ('Adley Rutschman', 97)))),
    (3, players('2026 All-Star', (('Chase Burns', 96), ('Max Muncy', 96), ('Corbin Carroll', 96),
                                  ('Vladimir Guerrero Jr.', 96), ('Louis Varland', 96)))),
    (1, players('2026 All-Star', (('Brandon Marsh', 95), ('Luis Arraez', 95), ('Pete Crow-Armstrong', 95),
                                  ('Drew Rasmussen', 95), ('Riley Greene', 95), ('Max Meyer', 95)))))
ALL_STAR_NIGHT = tiered(
    '2026 All-Star Night Choice Pack',
    'Choose 1 Red Diamond 2026 All-Star player item from one of three rarity tiers.', 'CPACK_ASG2026_REACTIVE',
    (10, players('2026 All-Star', (('Yoshinobu Yamamoto', 98), ('Dylan Cease', 98)))),
    (3, players('2026 All-Star', (('Tristan Peters', 97), ('Jesús Luzardo', 97)))),
    (1, players('2026 All-Star', (('Nick Martinez', 96), ('Iván Herrera', 96)))))
PIPELINE_CHOICE = pack(product(
    'Pipeline No-Sell Choice Pack', 'Choose 3 Pipeline Series player items. Items cannot be sold.', 'CPACK_PIPELINE_CHOOSE3',
    rounds=((3, players('Pipeline', (
        'Seth Hernandez', 'Sebastian Walcott', 'Mike Sirota', 'Ethan Holliday', 'Liam Doyle', 'Josuar Gonzalez',
        'Ethan Salas', 'Ralphy Velazquez', 'Bryce Rainer', 'Michael Arroyo', 'Jhonny Level', 'Gage Wood',
        'Nate George', 'Carlos Lagrange', 'Kayson Cunningham'))),)))
SPOTLIGHT_APRIL = pack(product('April Spotlight Monthly Pack', 'Contains 1 Spotlight Series player item.',
                               'PACK_SPOTLIGHT_APRIL_ANY', draws=players('Spotlight', APRIL_SPOTLIGHT)))
# Nine of the live pack's 18 cards are identified.
SPOTLIGHT_MAY = pack(product('May Spotlight Player Pack', 'Contains 1 Spotlight Series player item.',
                             'PACK_SPOTLIGHT_MAY_ANY', draws=players('Spotlight', (
    ('Pete Alonso', 95), ('Cade Smith', 95), ('Byron Buxton', 95), ('Davis Martin', 94), ('Daylen Lile', 94),
    ('Colton Cowser', 94), ('Kyle Harrison', 94), ('Aaron Ashby', 94), ('Christian Walker', 93)))))
BANNER = item('Mini Seasons Championship Banner', sub_category_id=10006,
              texture_name_sm='PROFILEBANNER_MINISEASON_WINNER_SM')


@dataclass(frozen=True)
class Goal:
    id: int
    name: str
    description: str
    stat: str
    target: int
    rewards: tuple[Reward, ...]
    repeat: str
    selector: tuple | None
    scale: int


@dataclass(frozen=True)
class Season:
    id: int
    name: str
    description: str
    clubs: tuple[int, ...]
    goals: tuple[Goal, ...]
    qualifiers: int = 4

    @property
    def challenge_id(self):
        return CLASSIC_GOAL if self.id == 1 else self.id

    @property
    def theme_id(self):
        return 0 if self.id == 1 else self.id


def tally(name, stat, target, detail, *rewards, repeat='once', selector=None, scale=None):
    if scale is None:
        scale = 3 if stat in ('pxp', 'pitching_outs') else 1
    return name, detail, stat, target, rewards, repeat, selector, scale


def wins(target, *rewards, skill=None, **options):
    return stat('Wins', 'wins', target, *rewards, skill=skill, **options)


UNITS = {'pxp': 'Parallel XP', 'pitching_outs': 'innings pitched', 'extra_base_hits': 'extra-base hits',
         'home_runs': 'home runs', 'total_bases': 'total bases'}


def stat(name, key, target, *rewards, repeat='once', using=None, skill=None):
    """`using` is (label, selector). `skill` is the lowest difficulty that counts."""
    label, selector = using or ('', None)
    unit = UNITS.get(key, key)
    if key == 'on_base':
        detail = f'Get on base {target} times'
    elif key == 'wins':
        detail = f'Win {target} games'
    else:
        detail = f'Tally {target:,} {unit[:-1] if target == 1 else unit}'
    detail += (f' with {label}' if label else '') + (f' on {skill} difficulty or higher' if skill else '') + '.'
    title = name + (f' w/ {label}' if label else '') + (f' ({skill}+)' if skill else '')
    return tally(title, f'{key}:{skill}' if skill else key, target, detail, *rewards, repeat=repeat, selector=selector)


def hits(target, *rewards, **options):
    return stat('Hits', 'hits', target, *rewards, **options)


def homers(target, *rewards, **options):
    return stat('Home Runs', 'home_runs', target, *rewards, **options)


def bases(target, *rewards, **options):
    return stat('Total Bases', 'total_bases', target, *rewards, **options)


def extra_bases(target, *rewards, **options):
    return stat('Extra-Base Hits', 'extra_base_hits', target, *rewards, **options)


def strikeouts(target, *rewards, **options):
    return stat('Strikeouts', 'strikeouts', target, *rewards, **options)


def innings(target, *rewards, **options):
    return stat('Innings Pitched', 'pitching_outs', target, *rewards, **options)


def runs(target, *rewards, **options):
    return stat('Runs', 'runs', target, *rewards, **options)


def pxp(target, *rewards, **options):
    return stat('PXP', 'pxp', target, *rewards, **options)


def series(name, *names):
    return f'{name} Series', ('series_any', names or (name,))


def prize(name, series_name, rank):
    """A prize card and the `using` value for missions played with it."""
    reward = card(name, series_name, rank)
    return reward, (f'{series_name} {name}', ('exact', (reward.value,)))


RELIEVERS = ('RP/CP', ('positions', ('RP', 'CP')))
CYCLE = dict(repeat='cycle')


def season(identifier, name, clubs, goals, *, stub_prizes=(500, 500, 750), xp_prizes, crown=BUNDLE_10, banner=False):
    """Three one-time milestones carry the season's Stubs and XP. `crown` is paid for every championship."""
    milestones = tuple(
        tally(title, key, 1, detail, xp(experience), stubs(amount), *extra)
        for (title, key, detail), experience, amount, extra in zip((
            ('Make the Postseason', 'qualify', 'Finish the regular season in the top four.'),
            ('Reach the Championship', 'final', 'Win your semifinal series.'),
            ('Win the Championship', 'champion', 'Win the championship series.')),
            xp_prizes, stub_prizes, ((), (), (BANNER,) if banner else ()), strict=True))
    crown = tally('Championship Glory', 'champion', 1, 'Win the championship this season.', crown, repeat='season')
    # Numbered apart from the earlier local goals, so a saved season never credits an old goal to a new one.
    first = (34000 if identifier == 1 else identifier) + 25
    return Season(identifier, name, f'Play a season against CPU teams in the {name} Mini Seasons challenge.', clubs,
                  tuple(Goal(first + ix, *entry) for ix, entry in enumerate((*goals, crown, *milestones))))


XP_30, XP_20, XP_15 = (5000, 10000, 15000), (4000, 6000, 10000), (3000, 5000, 7000)

CLASSIC = season(1, 'Classic Mode', (1, 2, 3, 4, 5, 6, 0), (
    hits(100, SHOW, SHOW, **CYCLE),  # SDS target
    strikeouts(65, SHOW, SHOW, **CYCLE),  # SDS target
    hits(45, BALLIN),  # SDS
    extra_bases(25, BUNDLE_10),  # SDS
    homers(10, *[SHOW] * 3),  # SDS target
    hits(60, SHOW, SHOW),
    homers(25, *[SHOW] * 3),
    strikeouts(30, BALLIN),
    bases(120, SHOW, SHOW),
    runs(15, SHOW),
    runs(60, *[SHOW] * 3),
    innings(60, BALLIN),
    stat('Stolen Bases', 'stolen_bases', 5, BALLIN),
    pxp(22000, *[SHOW] * 5),
    wins(10, BALLIN),
), stub_prizes=(1000, 1000, 1500), xp_prizes=XP_20, crown=BUNDLE_20)

FINEST = series('2026 Finest')
SPOOKY = series('Spooky')
POSTSEASON = series('Postseason', 'Postseason', '2026 Postseason')
MOONSHOT = series('Moonshot')
PIPELINE = series('Pipeline')
HALL = series('Hall of Fame')
ALL_STARS = series('2026 All-Star')
SUMMER = series('Summer')
VINTAGE = series('Vintage')
MURAL = series('Mural')
CITYSCAPES = series('Cityscapes')
NEW_THREADS = series('New Threads')
WBC = 'WBC Series', ('series', WBC_SERIES)

BUCHHOLZ, WITH_BUCHHOLZ = prize('Clay Buchholz', 'Spooky', 99)
ROBERTS, WITH_ROBERTS = prize('Brian Roberts', 'Spooky', 99)
SHEFFIELD, WITH_SHEFFIELD = prize('Gary Sheffield', 'Spooky', 99)
MAUER, WITH_MAUER = prize('Joe Mauer', 'Awards', 96)
FERNANDEZ, WITH_FERNANDEZ = prize('Tony Fernandez', 'Summer', 94)
RODON, WITH_RODON = prize('Carlos Rodón', 'Summer', 94)
NAPOLI, WITH_NAPOLI = prize('Mike Napoli', 'Summer', 94)
STRAHM, WITH_STRAHM = prize('Matt Strahm', 'Vintage', 92)
IBANEZ, WITH_IBANEZ = prize('Raul Ibanez', 'Vintage', 92)
GARVER, WITH_GARVER = prize('Mitch Garver', 'Vintage', 93)
SUTTER, WITH_SUTTER = prize('Bruce Sutter', 'Mural', 91)
RIPKEN, WITH_RIPKEN = prize('Cal Ripken Jr.', 'Mural', 91)
SPRINGER, WITH_SPRINGER = prize('George Springer', 'Mural', 92)
FRANCO, WITH_FRANCO = prize('John Franco', 'Cityscapes', 90)
KINSLER, WITH_KINSLER = prize('Ian Kinsler', 'Cityscapes', 90)
EDMONDS, WITH_EDMONDS = prize('Jim Edmonds', 'Cityscapes', 90)
MARTINEZ, WITH_MARTINEZ = prize('Edgar Martinez', 'Cityscapes', 91)
HELSLEY, WITH_HELSLEY = prize('Ryan Helsley', 'New Threads', 87)
NIMMO, WITH_NIMMO = prize('Brandon Nimmo', 'New Threads', 89)

WBC_GOALS = (
    tally('Win One Game', 'wins', 1, 'Win one game this season.', pack(WBC_UNIFORMS), repeat='season'),
    tally('Advance to Tournament Quarterfinals', 'quarterfinal', 1, 'Complete the regular season.',
          wbc_card('Cal Raleigh', 85), xp(3000), stubs(250)),
    tally('Advance to Tournament Semifinals', 'semifinal', 1, 'Win your quarterfinal series.',
          wbc_card('Bobby Witt Jr.', 85), xp(3000), stubs(250)),
    tally('Advance to Tournament Championship', 'final', 1, 'Win your semifinal series.',
          wbc_card('Hyun-Jin Ryu', 86), xp(4000), stubs(250)),
    tally('Championship Glory', 'champion', 1, 'Win the championship this season.', BUNDLE_20, repeat='season'),
    tally('World Baseball Classic Champions!', 'champion', 1, 'Win the tournament championship.',
          wbc_card('Alex Bregman', 88), xp(5000), stubs(250)),
    hits(20, DELUXE_WBC, using=WBC),
    strikeouts(10, *[SHOW] * 5, using=WBC),
    pxp(2500, DELUXE_WBC, using=WBC),
    runs(56, BALLIN),
    hits(71, BALLIN),
    innings(3, *[SHOW] * 4, using=WBC),
    extra_bases(15, BALLIN),
    homers(10, *[SHOW] * 5),
)
WORLD_BASEBALL_CLASSIC = Season(
    34800, 'World Baseball Classic', 'Play a season for tournament seeding, then win three best-of-three series.',
    (0, 4, 8, 12, 16, 21, 26), tuple(Goal(34825 + i, *entry) for i, entry in enumerate(WBC_GOALS)), qualifiers=8)


SEASONS = {entry.id: entry for entry in (
    CLASSIC,
    season(34050, '2026 Finest', (6, 9, 10, 12, 13, 15, 17), (
        pxp(10000, DELUXE, using=FINEST, **CYCLE),
        pxp(5000, FINEST_CHOICE, using=FINEST),
        pxp(22000, ULTRA),
        hits(60, HEADLINERS, HEADLINERS),
        hits(100, VAULT, **CYCLE),
        homers(10, *[BALLIN] * 3),
        homers(25, PREMIER),
        extra_bases(25, VAULT),
        bases(120, HEADLINERS, HEADLINERS),
        strikeouts(30, *[BALLIN] * 3),
        strikeouts(65, DELUXE, **CYCLE),
        strikeouts(35, VAULT, using=FINEST),
        runs(60, *[HEADLINERS] * 3),
        innings(60, VAULT, JUMBO, *[BALLIN] * 3),
        wins(10, ULTRA, DELUXE, skill='All-Star'),
    ), xp_prizes=XP_20),
    season(34100, 'Spooky', (4, 6, 20, 22, 23, 25, 27), (
        pxp(1313, BUCHHOLZ),  # SDS
        strikeouts(10, ROBERTS, using=WITH_BUCHHOLZ),
        hits(7, SHEFFIELD, using=WITH_ROBERTS),
        bases(20, JUMBO, JUMBO, using=WITH_SHEFFIELD),
        pxp(22000, card('Carlos Santana', 'Spooky', 99)),
        pxp(10000, ULTRA, using=SPOOKY, **CYCLE),
        strikeouts(35, PREMIER, using=SPOOKY),
        hits(60, *[HEADLINERS] * 3),
        hits(100, VAULT, **CYCLE),
        homers(10, *[BALLIN] * 4),
        homers(25, PREMIER),
        extra_bases(25, *[BALLIN] * 5),
        strikeouts(30, *[BALLIN] * 5),
        strikeouts(65, VAULT, **CYCLE),
        runs(60, VAULT, JUMBO, JUMBO),
        innings(60, VAULT, VAULT),
        wins(10, ULTRA, DELUXE, DELUXE, skill='All-Star'),
        wins(10, ULTRA, CHASE_29, JUMBO, skill='Hall of Fame'),
    ), xp_prizes=XP_30),
    season(34150, 'Postseason', (1, 7, 11, 14, 18, 22, 28), (
        pxp(10000, DELUXE, using=POSTSEASON, **CYCLE),
        pxp(22000, ULTRA),
        strikeouts(35, PREMIER, using=POSTSEASON),
        hits(60, HEADLINERS, HEADLINERS),
        hits(100, VAULT, **CYCLE),
        homers(10, *[BALLIN] * 4),
        homers(25, PREMIER),
        extra_bases(25, *[BALLIN] * 4),
        strikeouts(30, *[BALLIN] * 4),
        strikeouts(65, VAULT, **CYCLE),
        runs(60, JUMBO),
        innings(60, VAULT, JUMBO),
        wins(10, DELUXE, CHASE_28, skill='All-Star'),
    ), xp_prizes=XP_30),
    season(34200, 'Moonshot', (2, 3, 7, 15, 19, 21, 24), (
        pxp(10000, DELUXE_MOONSHOT, using=MOONSHOT, **CYCLE),
        homers(20, DELUXE_MOONSHOT, using=MOONSHOT),
        pxp(22000, ULTRA),
        homers(1, SHOW),
        homers(10, *[BALLIN] * 3),
        homers(25, PREMIER),
        homers(40, ULTRA),
        hits(45, BALLIN, BALLIN),
        hits(60, HEADLINERS),
        hits(100, VAULT, **CYCLE),
        extra_bases(25, *[BALLIN] * 3),
        bases(120, HEADLINERS),
        strikeouts(30, *[BALLIN] * 4),
        strikeouts(65, DELUXE, **CYCLE),
        runs(60, BUNDLE_5),
        innings(60, JUMBO),
        wins(10, PREMIER, LIVE_89, skill='All-Star'),
    ), xp_prizes=XP_30),
    season(34250, 'Pipeline', (5, 8, 11, 16, 18, 22, 28), (
        pxp(9000, ULTRA, using=PIPELINE, **CYCLE),  # SDS target
        pxp(20000, ULTRA),  # SDS
        hits(75, ALL_STAR_NIGHT),  # SDS target
        hits(100, DELUXE),  # SDS
        pxp(5000, PIPELINE_CHOICE, using=PIPELINE),
        hits(45, SHOW),
        homers(10, BALLIN),
        homers(25, PREMIER),
        extra_bases(25, BALLIN),
        bases(120, DELUXE),
        strikeouts(30, BALLIN),
        strikeouts(65, DELUXE, **CYCLE),
        strikeouts(35, DELUXE, using=PIPELINE),
        runs(60, BUNDLE_5),
        innings(60, BUNDLE_5),
        wins(5, xp(2500)),
        wins(10, PREMIER, skill='All-Star'),
    ), xp_prizes=(5000, 10000, 12500), banner=True),
    season(34300, 'Trade Deadline', (0, 4, 9, 14, 19, 24, 29), (
        pxp(10000, DELUXE_DEADLINE, using=NEW_THREADS, **CYCLE),
        pxp(22000, ULTRA_DEADLINE),
        hits(45, SHOW),
        hits(100, DELUXE, **CYCLE),
        homers(10, BALLIN),
        homers(25, DELUXE_DEADLINE),
        extra_bases(25, BALLIN),
        strikeouts(65, DELUXE, **CYCLE),
        strikeouts(12, BULLPEN_BASH, using=RELIEVERS),
        runs(60, JUMBO),
        innings(60, LIVE_85),
        wins(5, xp(2500)),
        wins(10, ULTRA, skill='All-Star'),
    ), xp_prizes=(5000, 10000, 12500)),
    season(34350, 'Hall of Fame', (1, 6, 12, 14, 20, 25, 27), (
        pxp(10000, ULTRA, using=HALL, **CYCLE),
        pxp(22000, ULTRA),
        hits(45, *[SHOW] * 3),
        hits(60, HEADLINERS),
        hits(100, DELUXE, **CYCLE),
        homers(10, *[BALLIN] * 3),
        homers(25, PREMIER),
        extra_bases(25, *[SHOW] * 4),
        bases(120, HEADLINERS),
        strikeouts(30, *[SHOW] * 4),
        strikeouts(65, DELUXE, **CYCLE),
        runs(60, DELUXE, DELUXE),
        innings(60, DELUXE),
        wins(10, ULTRA, BUNDLE_10, skill='Hall of Fame'),
    ), xp_prizes=XP_15, banner=True),
    season(34400, '2026 All-Star Game', (2, 5, 10, 15, 16, 23, 26), (
        pxp(10000, DELUXE_ALL_STAR, using=ALL_STARS, **CYCLE),
        pxp(22000, ALL_STAR_CHOICE),
        strikeouts(35, DELUXE_ALL_STAR, using=ALL_STARS),
        hits(45, *[SHOW] * 3),
        hits(60, *[BALLIN] * 3),
        hits(100, BUNDLE_5, **CYCLE),
        homers(10, *[SHOW] * 4),
        homers(25, PREMIER),
        extra_bases(25, BALLIN),
        bases(120, BUNDLE_5),
        strikeouts(30, BALLIN, BALLIN),
        strikeouts(65, BUNDLE_5, **CYCLE),
        runs(60, BALLIN),
        innings(60, JUMBO),
        wins(10, PREMIER, skill='All-Star'),
    ), xp_prizes=XP_30, banner=True),
    season(34450, 'Gauntlet', (3, 8, 13, 18, 21, 24, 29), (
        pxp(20000, MAUER),  # SDS
        bases(28, PREMIER, using=WITH_MAUER),  # SDS
        bases(40, BUNDLE_5, using=WITH_MAUER, skill='Hall of Fame'),  # SDS target
        homers(30, PREMIER),  # SDS
        strikeouts(65, PREMIER),
        bases(120, SPOTLIGHT_APRIL, skill='Hall of Fame'),
        bases(60, SPOTLIGHT_MAY, skill='Legend'),
        wins(5, SHOW, SHOW, skill='Veteran'),
        wins(5, BALLIN, BALLIN, skill='All-Star'),
        wins(10, SHOW, SHOW, skill='All-Star'),
        wins(5, HEADLINERS, skill='Hall of Fame'),
        wins(10, HEADLINERS, skill='Hall of Fame'),
        wins(5, BUNDLE_5, skill='Legend'),
        hits(45, BALLIN, BALLIN, skill='All-Star'),
        hits(60, HEADLINERS),
        homers(10, HEADLINERS, skill='All-Star'),
        extra_bases(25, HEADLINERS),
        strikeouts(30, BALLIN, BALLIN, skill='All-Star'),
        runs(60, JUMBO),
        innings(60, BULLPEN_BASH),
    ), xp_prizes=XP_15),
    season(34500, 'Summer', (0, 6, 11, 17, 20, 22, 25), (
        hits(10, FERNANDEZ),  # SDS
        bases(8, RODON, using=WITH_FERNANDEZ),  # SDS
        strikeouts(10, NAPOLI, using=WITH_RODON),  # SDS
        pxp(20000, card('Jeromy Burnitz', 'Summer', 95)),  # SDS
        homers(4, PREMIER, using=WITH_NAPOLI),
        pxp(10000, DELUXE_SUMMER, using=SUMMER, **CYCLE),
        hits(45, SHOW, SHOW),
        hits(60, HEADLINERS),
        hits(100, DELUXE, **CYCLE),
        homers(10, BALLIN),
        homers(25, PREMIER),
        extra_bases(25, HEADLINERS),
        bases(120, PREMIER),
        strikeouts(30, SHOW, SHOW),
        strikeouts(65, DELUXE, **CYCLE),
        runs(60, HEADLINERS, DELUXE),
        innings(60, JUMBO),
        wins(10, BUNDLE_5, BALLIN, BALLIN, skill='All-Star'),
    ), xp_prizes=XP_15, banner=True),
    season(34550, 'Vintage', (1, 4, 7, 13, 16, 19, 28), (
        strikeouts(10, STRAHM, using=RELIEVERS),  # SDS
        stat('Saves', 'saves', 2, IBANEZ, using=WITH_STRAHM),  # SDS
        stat('On Base', 'on_base', 6, card('Ryan McMahon', 'Vintage', 92), using=WITH_IBANEZ),  # SDS
        pxp(22000, GARVER),  # SDS
        bases(32, PREMIER, using=WITH_GARVER),
        pxp(10000, DELUXE_VINTAGE, using=VINTAGE, **CYCLE),
        hits(20, SHOW),
        hits(45, *[SHOW] * 3),
        hits(60, HEADLINERS),
        hits(100, DELUXE, **CYCLE),
        homers(10, HEADLINERS),
        extra_bases(25, HEADLINERS),
        bases(120, DELUXE),
        strikeouts(30, *[SHOW] * 3),
        strikeouts(65, DELUXE, **CYCLE),
        runs(60, *[BALLIN] * 4),
        wins(10, BALLIN),
    ), xp_prizes=XP_15, banner=True),
    season(34600, 'Mural', (2, 8, 12, 15, 18, 23, 27), (
        innings(5, SUTTER, using=RELIEVERS),  # SDS
        strikeouts(15, RIPKEN, using=WITH_SUTTER),  # SDS
        hits(7, card('Wyatt Langford', 'Mural', 91), using=WITH_RIPKEN),  # SDS
        pxp(22000, SPRINGER),  # SDS
        pxp(7500, DELUXE),  # SDS
        pxp(10000, DELUXE_MURAL, using=MURAL, **CYCLE),  # SDS
        runs(60, *[SHOW] * 3),  # SDS
        bases(32, PREMIER, using=WITH_SPRINGER),
        hits(45, *[BALLIN] * 4),
        hits(60, HEADLINERS, HEADLINERS),
        hits(100, *[SHOW] * 3, **CYCLE),
        homers(10, *[SHOW] * 3),
        extra_bases(25, HEADLINERS),
        bases(120, HEADLINERS, HEADLINERS),
        strikeouts(30, *[BALLIN] * 4),
        strikeouts(65, DELUXE, **CYCLE),
        innings(60, *[SHOW] * 3),
        wins(10, BUNDLE_10),
    ), xp_prizes=XP_15),
    season(34650, 'Cityscapes', (0, 3, 5, 10, 14, 21, 26), (
        strikeouts(12, FRANCO, using=RELIEVERS),  # SDS
        stat('Saves', 'saves', 2, KINSLER, using=WITH_FRANCO),  # SDS
        extra_bases(4, EDMONDS, using=WITH_KINSLER),  # SDS
        bases(20, BALLIN, using=WITH_EDMONDS),  # SDS
        pxp(22000, MARTINEZ),  # SDS
        bases(32, PREMIER, using=WITH_MARTINEZ),  # SDS
        pxp(10000, DELUXE_CITYSCAPES, using=CITYSCAPES, **CYCLE),  # SDS
        strikeouts(65, DELUXE),  # SDS
        hits(60, HEADLINERS),  # SDS
        hits(100, DELUXE, **CYCLE),
        homers(10, BALLIN, BALLIN),
        homers(25, PREMIER),
        extra_bases(25, *[SHOW] * 4),
        strikeouts(30, HEADLINERS),
        runs(60, *[SHOW] * 3),
    ), xp_prizes=XP_15),
    season(34700, 'New Threads', (1, 5, 9, 12, 17, 24, 28), (
        runs(15, HELSLEY),  # SDS
        strikeouts(9, card('Luis Robert Jr.', 'New Threads', 88), using=WITH_HELSLEY),  # SDS
        wins(11, NIMMO, skill='All-Star'),  # SDS
        homers(5, DELUXE_NEW_THREADS, using=WITH_NIMMO),  # SDS target
        pxp(10000, DELUXE_NEW_THREADS, using=NEW_THREADS, **CYCLE),
        pxp(22000, SHOW, SHOW),
        hits(45, BALLIN),
        hits(60, SHOW),
        hits(100, SHOW, SHOW, **CYCLE),
        homers(10, BALLIN, BALLIN),
        extra_bases(25, BALLIN, BALLIN),
        bases(120, SHOW),
        strikeouts(30, BALLIN),
        strikeouts(65, SHOW, **CYCLE),
        innings(60, BALLIN),
    ), stub_prizes=(500, 750, 1000), xp_prizes=(5000, 8000, 12000), crown=BUNDLE_5),
    WORLD_BASEBALL_CLASSIC,
)}

CHALLENGES = {entry.challenge_id: entry for entry in SEASONS.values()}
