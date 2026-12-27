"""Diamond Dynasty's collections: what belongs to each, how many it takes and what every step pays.

The player puts cards and items in, which can't be sold after that, and a step pays as soon as enough of them are in.
The Live Series is a tree: five teams finish their division, three divisions their league, both leagues the MLB
collection. Names, numbers and rewards are SDS's; LOCAL marks collections with a part that couldn't be read anywhere and
is ours.
"""

import re
from copy import deepcopy
from dataclasses import dataclass

import dd_affinity as affinity
import dd_cosmetics as cosmetics
import dd_economy as economy
import dd_packs
import dd_programs as programs
import dd_progression as progression
import dd_rewards
from dd_conquest_catalog import CLASSIC_STADIUMS

LIVE_GROUP = 10010              # the Collect tab opens the Live Series page for this number, the plain page for others
STARTER_GROUP, STARTER_INFIELD = 27014, 26101
SERIES_GROUP, INNING_GROUP, SPOTLIGHT_GROUP = 27002, 27019, 27020
MONTHS = tuple(reversed(dd_packs.SPOTLIGHT))        # the newest first
LOCAL = 'local (membership or reward details unread)'
PAGE_SIZE = 40                  # the collection's own page asks for 100
VARIANT_NAMES = ('Randy Johnson', 'Jorge Polanco', 'Carlos Santana', 'Sammy Sosa', 'Willie Mays', 'Bo Bichette',
                 'Kerry Wood', 'Clay Buchholz', 'Gary Sheffield', 'Mark McGwire', 'J.R. Richard', 'Andrew Miller',
                 'Brian Roberts')
VARIANT_VOUCHERS = tuple(
    dd_rewards.item(f'Spooky {name} Variant Voucher', texture=f'VOUCHER_SPOOKY_{name.split()[-1].upper()}',
                  sub_category_id=10007) for name in VARIANT_NAMES)
LIVE91 = dd_rewards.product('91+ Live Series Pack', 'Contains 1 player.', texture='PACK_LIVE_DIAMOND_91',
                          series='Live', band=(91, 94))
CALL_SUBS = (cosmetics.HR_RESULT_SUB, cosmetics.HIT_CALL_SUB)


@dataclass(frozen=True)
class Collection:
    """`members`: rewards (cards, items), or a rule for find_members. `parts`: the collections that finish this one."""
    id: int
    group: int
    name: str
    members: tuple
    tiers: tuple                # (cards needed, rewards), rising
    art: str = ''
    provenance: str = 'recorded'
    parts: tuple = ()
    link: str = ''              # what the programs' missions call it, if not by its name


GROUPS = (                      # number, name, description, picture
    (27001, '2026 Finest Elly De La Cruz', 'Collect series vouchers to earn 2026 Finest Elly De La Cruz!',
     'COLLECT_SERIES_DELACRUZ_BKG'),
    (SERIES_GROUP, 'Legends and Flashbacks', 'Collect players from all series for new rewards.',
     'COLLECT_SERIES_MOONSHOT_BKG'),
    (27004, 'Spooky Variants', 'Collect variant vouchers and base players to earn variants.',
     'COLLECT_SPOOKY_VARIANTS_BKG'),
    (27005, '2026 Postseason Predictions', 'Collect 2026 postseason prediction vouchers here!',
     'COLLECT_POSTSEASON_PREDICTION_BKG'),
    (27007, 'MLBx Ben Zobrist', 'Collect series vouchers to earn MLBx Ben Zobrist!', 'COLLECT_SERIES_ZOBRIST_BKG'),
    (27009, 'Hall of Fame Carlos Beltran', 'Collect series vouchers to earn Hall of Fame Carlos Beltran!',
     'COLLECT_SERIES_BELTRAN_BKG'),
    (27010, 'Awards Victor Martinez', 'Collect series vouchers to earn Awards Victor Martinez!',
     'COLLECT_SERIES_MARTINEZ_BKG'),
    (27011, 'Milestone Miguel Cabrera', 'Collect series vouchers to earn Milestone Miguel Cabrera!',
     'COLLECT_SERIES_CABRERA_BKG'),
    (INNING_GROUP, '9th Inning Boss Collection', 'Collect the bosses of the 9th Inning XP Reward Path.',
     'COLLECT_INNING_09_BKG'),
    *((SPOTLIGHT_GROUP + index, f'{month} Spotlight', f'Collect {month} Spotlight players to earn {month} Lightning!',
       f'COLLECT_SPOTLIGHT_{month.upper()}_BKG') for index, month in enumerate(MONTHS)),
    (LIVE_GROUP, 'Live Series', 'Collect cards from all 30 teams.', 'COLLECT_LIVESERIES'),
    (27013, '2026 All-Star Week Predictions', '', 'COLLECT_HRD_ASG_PREDICTION_BKG'),
    (STARTER_GROUP, 'Starter', 'Complete small collections for rewards.', 'COLLECT_STARTER'),
    (27015, 'Uniforms', 'Collect uniforms from 100+ years of baseball history.', 'COLLECT_UNIFORMS'),
    (27016, 'Unlockables & Equipment', '', 'COLLECT_UNLOCKABLES_EQUIPMENT'),
    (27017, 'All-Time Teams EXTREME', 'Collect All-Time Teams Extreme variants.', ''),
    (27018, '2026 MLB All-Star Weekend', 'Collect rewards from 2026 MLB All-Star Weekend content.',
     'COLLECT_SERIES_ASG_BKG'),
)

# ---- Legends and Flashbacks: one collection per card series ----------------------------------------------------------
# Name, the cards' series, picture, cards needed, then what the steps pay: vouchers, written as the cards needed and the
# initials of the players whose collections take the voucher (P is The Show Pack), or cards.
SERIES = (
    ('Spooky', '', 'SPOOKY', 12, '12E'),
    ('2026 Finest', '', 'FINEST26', 55, '55E'),
    ('2026 Topps Update Series Baseball', '', 'TOPPSUPDATE', 12, '12E'),
    ('2026 Postseason', '', '2026_POSTSEASON', 49, (
        (27, 'Munetaka Murakami', 99), (32, 'Jake Bauers', 99), (38, 'Freddy Peralta', 99),
        (49, 'William Contreras', 99))),
    ('Moonshot', '', 'MOONSHOT', 36, ((23, 'Craig Biggio', 99), (36, 'Mickey Mantle', 99))),
    ('Field of Dreams', '', 'FOD', 10, '8Z 10E'),
    ('Pipeline', '', 'PIPELINE', 40, (
        (20, 'Kade Anderson', 99), (30, 'Josue De Paula', 99), (40, 'Jesús Made', 99))),
    ('New Threads Trade Deadline', 'New Threads', 'NEWTHREADS_TRADE_DEADLINE', 25, (
        (10, 'Luis Arraez', 99), (18, 'José Soriano', 99), (25, 'Adley Rutschman', 99))),
    ('2026 Home Run Derby', '', 'HRD26', 8, '7B 8EZ'),
    ('2026 Draft', '', 'DRAFT26', 32, '29B 31Z 32E'),
    ('Finest', '', 'FINEST', 9, '2B 4Z 9E'),
    ('Hall of Fame', '', 'HALLOFFAME', 9, '1B 6Z 9E'),
    ('2026 All-Star', '', 'ASG26', 60, (
        (15, 'Mason Miller', 97), (25, 'Cam Schlittler', 98), (35, 'Bobby Witt Jr.', 98), (43, 'Yordan Alvarez', 99),
        (60, 'Cody Bellinger', 99))),
    ('Summer', '', 'SUMMER', 29, ((13, 'Rob Dibble', 96), (21, 'Ted Williams', 97), (29, 'Tarik Skubal', 98))),
    ('Prime', '', 'PRIME', 5, '2M 3B 5EZ'),
    ('Signature', '', 'SIGNATURE', 7, '1M 2B 5Z 7E'),
    ('Vintage', '', 'VINTAGE', 27, (
        (12, 'Joc Pederson', 94), (20, 'Ubaldo Jiménez', 95), (27, 'Ketel Marte', 96))),
    ('Mural', '', 'MURAL', 29, (
        (13, 'Vladimir Guerrero', 93), (21, 'Roy Halladay', 94), (29, 'José Ramírez', 95))),
    ('Cityscapes', '', 'CITYSCAPES', 30, (
        (12, 'Clay Buchholz', 92), (24, 'Jimmy Rollins', 93), (30, 'Mickey Mantle', 93))),
    ('Mexico City Series', 'Mexico City', 'MEXICO', 4, '4C'),
    ('Spotlight', '', 'SPOTLIGHT', 180, '12C 70M 102B 158Z 180E'),
    ("St. Patrick's Day", '', 'STPATRICKSDAY', 8, '8BMC'),
    ('Egg Hunt', '', 'EGGHUNT', 18, '15C 17M 18ZB'),
    ('Milestone', '', 'MILESTONE', 44, '2C 9M 17B 35Z 44E'),
    ('Awards', '', 'AWARDS', 67, '18C 32M 40B 52Z 67E'),
    ('Topps Now', '', 'TOPPSNOW', 131, '10P 24C 63M 87B 124Z 131E'),
    ('Cornerstone', '', 'CORNERSTONE', 9, '2C 4M 5B 7Z 9E'),
    ('Standout', '', 'STANDOUT', 11, '3C 8M 9B 10Z 11E'),
    ('Veteran', '', 'VETERAN', 12, '5P 11C 12BM'),
    ('Last Ride', '', 'LASTRIDE', 2, '1C 2BM'),
    ('Postseason', '', 'POSTSEASON', 14, '3P 9C 12M 13B 14EZ'),
    ('2nd Half Heroes', '', '2NDHALF', 21, '8P 15C 18M 19B 20Z 21E'),
    ('Contributor', '', 'CONTRIBUTOR', 20, '10P 18C 19ZBM 20E'),
    ('All-Star', '', 'ALLSTAR', 50, '15P 39C 45M 47B 49Z 50E'),
    ('Breakout', '', 'BREAKOUT', 20, '8P 17C 18M 19B 20EZ'),
    ('Rookie', '', 'ROOKIE', 8, '3P 6C 7M 8B'),
    ('The Negro Leagues', '', 'NEGROLEAGUES', 42, '27C 31M 32B 33Z 42E'),
    ('Jolt', '', 'JOLT', 60, '30C 40M 50B 55Z 60E'),
    ('Jackie Robinson Day', 'The Negro Leagues', 'JRD', 42, (
        (24, 'Satchel Paige', 91, 'The Negro Leagues'), (35, 'Carlos Beltran', 92, 'Awards'),
        (42, 'Jackie Robinson', 94, 'Milestone'))),
    ('New Threads', '', 'NEWTHREADS', 23, (
        (8, 'Justin Verlander', 90), (17, 'Kyle Tucker', 91), (23, 'Bo Bichette', 91))),
    ('Spring Breakout', '', 'SPRINGBREAKOUT', 16, ((16, 'Konnor Griffin', 90),)),
    ('World Baseball Classic', '', 'WBC', 142, (
        (10,), (20, 'Adam Ottavino', 87), (30, 'William Contreras', 88), (50, 'Cristopher Sánchez', 89),
        (70, 'Ozzie Albies', 89), (90, 'Vinnie Pasquantino', 90), (100, 'Pete Crow-Armstrong', 90),
        (110, 'Fernando Tatis Jr.', 92), (142, 'Maikel Garcia', 94))),
)
NEW_THREADS = {'New Threads': (0, 91), 'New Threads Trade Deadline': (92, 99)}       # one series, released twice
OWNERS = {                      # initials: the players' names on a voucher
    'C': 'Miguel Cabrera', 'M': 'Victor Martinez', 'B': 'Carlos Beltran', 'Z': 'Ben Zobrist', 'E': 'Elly De La Cruz',
    'BMC': 'Beltran & Martinez & Cabrera', 'ZBM': 'Zobrist & Beltran & Martinez', 'ZB': 'Zobrist & Beltran',
    'BM': 'Beltran & Martinez', 'EZ': 'Elly De La Cruz and Ben Zobrist',
}
# Vouchers that had another name before, which their saved numbers come from, and one that SDS calls otherwise.
OLD_VOUCHER_NAMES = {'2026 Finest': 'Finest 2026 Voucher',
                     '2026 Topps Update Series Baseball': 'Elly De La Cruz 2026 Topps Update Voucher'}
STEMS = {'C': 'CABRERA', 'M': 'MARTINEZ', 'B': 'BELTRAN', 'Z': 'ZOBRIST', 'E': 'DELACRUZ'}
VOUCHER_ART = {'HALLOFFAME': 'HOF', 'HRD26': 'HRD', 'DRAFT26': 'MLBDRAFT', 'NEGROLEAGUES': 'NLB'}
SHARED_ART = {('BMC', 'STPATRICKSDAY'): 'BELTRAN_MARTINEZ_CABRERA', ('ZB', 'EGGHUNT'): 'BELTRAN',
              ('E', 'CONTRIBUTOR'): 'ZOBRIST', ('EZ', 'BREAKOUT'): 'ZOBRIST', ('EZ', 'POSTSEASON'): 'ZOBRIST'}
VOUCHERS = []                   # (initials, voucher), in the order of SERIES


# Jackie Robinson Day also takes these Rookies of the Year. The site shows 48 cards of it; there may be more.
ROOKIES = tuple(dd_rewards.card(name, 'Awards', rank) for name, rank in (
    ('Jacob deGrom', 91), ('Gunnar Henderson', 91), ('Scott Rolen', 90), ('Kris Bryant', 90), ('Corbin Carroll', 90),
    ('Michael Harris II', 90), ('David Justice', 90), ('Jonathan India', 89), ('Ryan Howard', 89),
    ('Drake Baldwin', 88), ('Luis Gil', 88), ('Dontrelle Willis', 88)))


def voucher(owners, series, art):
    label = f'{OWNERS[owners]} {series.removesuffix(" Series")} Series Voucher'
    saved = OLD_VOUCHER_NAMES.get(series, label)
    if (owners, series) == ('Z', 'Jolt'):
        label = '4th Legends and Flashback Jolt Series Voucher'
    stem = SHARED_ART.get((owners, art)) or STEMS[owners[0]]
    made = dd_rewards.item(label, texture=f'VOUCHER_{stem}_{VOUCHER_ART.get(art, art)}', legacy_name=saved,
                           sub_category_id=10007)
    VOUCHERS.append((owners, made))
    return made


def series_collection(index, name, series, art, needed, steps):
    if isinstance(steps, str):
        tiers = tuple((int(count), (dd_rewards.SHOW if owners == 'P' else voucher(owners, name, art),))
                      for count, owners in re.findall(r'(\d+)([A-Z]+)', steps))
    else:
        tiers = tuple((step[0], (dd_rewards.card(step[1], step[3] if len(step) > 3 else series or name, step[2])
                                 if len(step) > 1 else dd_packs.DELUXE_OPTIONS[-1],)) for step in steps)
    assert tiers[-1][0] == needed
    return Collection(27500 + index, SERIES_GROUP, name,
                      ('series', series or name, NEW_THREADS.get(name), ROOKIES if art == 'JRD' else ()), tiers,
                      f'COLLECT_{art}')


SERIES_COLLECTIONS = tuple(series_collection(index, *row) for index, row in enumerate(SERIES))

# The five players those lead to. Each one takes the vouchers with his initial and the last cards of some series; the
# later ones take the earlier ones' cards too.
LAST_CARDS = [next(entry for entry in SERIES_COLLECTIONS if entry.name == name).tiers[-1][1][0] for name in (
    'World Baseball Classic', 'New Threads', 'Spring Breakout', 'Cityscapes', 'Mural', 'Vintage',
    '2026 All-Star', 'Summer', 'Pipeline', 'Moonshot', 'New Threads Trade Deadline', '2026 Postseason')]


def featured(identifier, group, owner, name, art, cards, tiers):
    members = tuple(made for owners, made in VOUCHERS if owner in owners) + tuple(LAST_CARDS[:cards])
    return Collection(identifier, group, name, members, tiers, f'COLLECT_{art}')


FEATURED = (
    featured(27406, 27011, 'C', 'Milestone Miguel Cabrera', 'CABRERA', 3, (
        (12, (dd_rewards.card('Miguel Cabrera', 'Awards', 95),)),
        (21, (dd_rewards.card('Miguel Cabrera', 'Milestone', 99),)))),
    featured(27407, 27010, 'M', 'Awards Victor Martinez', 'MARTINEZ', 6, (
        (24, (dd_rewards.card('Victor Martinez', 'Awards', 99),)),)),
    featured(27408, 27009, 'B', 'Hall of Fame Carlos Beltran', 'BELTRAN', 8, (
        (30, (dd_rewards.card('Carlos Beltran', 'Hall of Fame', 99),)),)),
    featured(27409, 27007, 'Z', 'MLBx Ben Zobrist', 'ZOBRIST', 11, (
        (30, (dd_rewards.card('Ben Zobrist', 'MLBx', 99),)),)),
    featured(27401, 27001, 'E', '2026 Finest Elly De La Cruz', 'DELACRUZ', 12, (
        (32, (dd_rewards.card('Elly De La Cruz', '2026 Finest', 99, 'CIN'),)),)),
)

# ---- Live Series -----------------------------------------------------------------------------------------------------
TEAM_CARDS = 40
DIVISION_REWARDS = (
    ('Dustin Pedroia', 'Awards', 93), ('Anibal Sanchez', 'Standout', 94), ('Chone Figgins', 'Milestone', 91),
    ('Ken Singleton', 'Breakout', 92), ('Jeromy Burnitz', 'Prime', 90), ('Roy Campanella', 'Postseason', 94))
TEAMS, DIVISIONS = range(27200, 27230), range(27230, 27236)
AMERICAN, NATIONAL, MLB = 27236, 27237, 27238
DIVISION_NUMBERS = range(91, 97)            # what the game calls the divisions in `division_id`
# What the answer to collection.advance calls them: the celebration plays for those with complete="1".
PARENTS = dict(zip((*DIVISIONS, AMERICAN, NATIONAL, MLB), (
    'division_al_east', 'division_al_central', 'division_al_west', 'division_nl_east', 'division_nl_central',
    'division_nl_west', 'division_al', 'division_nl', 'mlb')))


def live_series():
    def parent(identifier, name, parts, stubs, *given):
        """Done as soon as its parts are, whose last cards it shows. The leagues' Stubs are ours."""
        return Collection(identifier, LIVE_GROUP, f'{name} Live Series',
                          tuple(rows[part].tiers[-1][1][0] for part in parts),
                          ((len(parts), (*given, dd_rewards.stubs(stubs))),), parts=tuple(parts))

    rows = {}
    for index, club in enumerate(affinity.CLUBS):
        rows[TEAMS[index]] = Collection(
            TEAMS[index], LIVE_GROUP, f'{club.name} Live Series', ('live', index),
            (*((count, (dd_rewards.stubs(count * 10),)) for count in (10, 20, 30)),
             (TEAM_CARDS, (dd_rewards.card(*affinity.LIVE_REWARDS[club.abbreviation], club.abbreviation),))))
    for index, identifier in enumerate(DIVISIONS):
        rows[identifier] = parent(identifier, affinity.DIVISIONS[index], TEAMS[index * 5:index * 5 + 5], 5000,
                                  dd_rewards.card(*DIVISION_REWARDS[index]))
    rows[AMERICAN] = parent(AMERICAN, 'American League', DIVISIONS[:3], 10000,
                            dd_rewards.card('Félix Hernández', 'Awards', 99))
    rows[NATIONAL] = parent(NATIONAL, 'National League', DIVISIONS[3:], 10000,
                            dd_rewards.card('Albert Pujols', 'Signature', 99, 'STL'))
    rows[MLB] = parent(MLB, 'MLB', (AMERICAN, NATIONAL), 10000,
                       dd_rewards.card('Troy Tulowitzki', 'Milestone', 99, 'COL'),
                       dd_rewards.item('Live Series Collection Troy Tulowitzki Icon', sub_category_id=10005,
                                       texture_name_lg='ICON_LEGEND_TULOWITZKI_LG'))
    return tuple(rows.values())


# What Fastball 0.2.2 paid for these instead; a save may still hold some.
OLD_VOUCHERS = tuple(dd_rewards.item(f'{name} Live Series Completion Voucher', sub_category_id=10007) for name in (
    *(club.name for club in affinity.CLUBS), *affinity.DIVISIONS, 'American League', 'National League'))


# ---- the others ------------------------------------------------------------------------------------------------------
def vouchers(rows):
    return tuple(dd_rewards.item(label, texture=f'VOUCHER_{art}' if art else '', sub_category_id=10007)
                 for label, art in rows)


def stub_steps(*stops):
    """((cards needed, Stubs, what else), …) as steps."""
    return tuple((target, (*extra, dd_rewards.stubs(stubs))) for target, stubs, *extra in stops)


PREDICTION_WIN = vouchers((('2026 World Series NL Winning Voucher', 'POSTSEASON_NL_WINNER'),
                           ('2026 World Series Brewers Winning Voucher', 'POSTSEASON_MIL')))
PREDICTION_LOSS = vouchers(tuple((f'2026 World Series {label} Losing Voucher', f'POSTSEASON_{art}') for label, art in (
    ('AL', 'AL_WINNER'), ('TB', 'TB'), ('NYY/BOS', 'NYY_BOS'), ('LA', 'LAD'), ('CLE', 'CLE'))))
ALL_STAR_WIN = vouchers(tuple((f'2026 All-Star Week Winning Voucher {index}', '') for index in range(1, 5)))
ALL_STAR_LOSS = vouchers(tuple((f'2026 All-Star Week Losing Voucher {index}', '') for index in range(1, 5)))
SIXTY = ((15, 500), (30, 1000), (45, 1500), (60, 2500))         # SDS's steps for the 60 stadium sounds
UNIFORMS = (                    # their names and pictures are SDS's, and 315 in all; what each takes and pays is ours
    ('MiLB Uniforms', 'milb', 'MILB', ((15, 500), (30, 1000), (45, 1500), (75, 2500))),
    ('MLB Gold Uniforms', 'gold', 'MLB_GOLD', SIXTY),
    ('MLB Diamond Alternate Uniforms', 'alternate', 'MLB_DIAMOND_ALT', SIXTY),
    ('AL Diamond Throwback Uniforms', 'al', 'AL_DIAMOND_THROWBACKS', SIXTY),
    ('NL Diamond Throwback Uniforms', 'nl', 'NL_DIAMOND_THROWBACKS', SIXTY),
)


def base_collections():
    starter = (dd_rewards.stubs(100),)
    yield from FEATURED
    yield from SERIES_COLLECTIONS
    yield from (
        Collection(27402, 27005, 'Winning Vouchers', PREDICTION_WIN,
                   ((1, (dd_packs.VAULT,)), (2, (dd_rewards.pack(LIVE91),))),
                   'COLLECT_POSTSEASON_PREDICTION_WIN'),
        Collection(27403, 27005, 'Losing Vouchers', PREDICTION_LOSS,
                   ((1, (dd_packs.DELUXE_CHOICE,)), (2, (dd_packs.PREMIER_RANDOM,))),
                   'COLLECT_POSTSEASON_PREDICTION_LOSE'),
        Collection(27404, 27013, 'Winning Vouchers', ALL_STAR_WIN, ((1, ()), (2, ()), (3, ()), (4, ())),
                   'COLLECT_HRD_ASG_PREDICTION_WIN', LOCAL),
        Collection(27405, 27013, 'Losing Vouchers', ALL_STAR_LOSS, ((1, ()), (2, ()), (3, ()), (4, ())),
                   'COLLECT_HRD_ASG_PREDICTION_LOSE', LOCAL),
        Collection(27410, 27016, 'Audio Calls', ('cosmetic', 'call'), stub_steps((5, 250), (10, 500), (15, 1000), (
            25, 2000, dd_rewards.item("Homerun! It's Time To Get Ill Audio Call", texture='UNLOCKABLE_HOMERUN',
                                    title="Homerun! It's Time To Get Ill", sub_category_id=10003))),
                   'COLLECT_UNLOCKABLES_AUDIOCALLS'),
        Collection(27411, 27016, 'Stadium Sounds', ('cosmetic', 'sound'), stub_steps(*SIXTY[:3], (
            60, 2500, dd_rewards.item("That'll Do, Pig Stadium Sound", texture='UNLOCKABLE_STADIUMSOUNDS',
                                    title="That'll Do, Pig", sub_category_id=10001))),
                   'COLLECT_UNLOCKABLES_STADIUMSOUNDS'),
        Collection(27412, 27016, 'Bats', ('cosmetic', 'bat'), stub_steps((10, 250), (20, 500), (40, 1000), (
            75, 2500, dd_rewards.Reward('item', 541006))), 'COLLECT_EQUIPMENT_BATS'),
        Collection(27413, 27016, 'Socks', ('cosmetic', 'sock'), stub_steps((1, 100), (2, 200), (3, 300), (
            4, 1000, *((dd_rewards.SHOW,) * 5))), 'COLLECT_EQUIPMENT_SOCKS'),
        Collection(27414, 27016, 'Classic Stadiums', CLASSIC_STADIUMS, stub_steps((1, 100), (3, 300), (6, 500), (
            11, 1000, dd_rewards.item('Kingdome Stadium', 1, 'STADIUM_KINGDOME'))), 'COLLECT_STADIUMS_CLASSIC', LOCAL),
    )
    yield from live_series()
    yield from (
        Collection(STARTER_INFIELD, STARTER_GROUP, 'Starter Infield', ('starters', 3, 4, 5, 6), ((4, starter),),
                   'COLLECT_STARTER_INFIELD', LOCAL),
        Collection(26102, STARTER_GROUP, 'Starter Outfield', ('starters', 7, 8, 9), ((3, starter),),
                   'COLLECT_STARTER_OUTFIELD', LOCAL),
        Collection(26103, STARTER_GROUP, 'Starter Pitchers', ('starters',), ((5, starter),), 'COLLECT_STARTER_PITCHER',
                   LOCAL),
        Collection(27251, STARTER_GROUP, 'Collect Common Players', ('common',), ((9, ()),),
                   'COLLECT_STARTER_PLAYERS'),
        Collection(27252, STARTER_GROUP, 'Collect Bat Skins', ('cosmetic', 'bat'), ((1, ()),),
                   'COLLECT_STARTER_BATSKIN'),
        Collection(27254, STARTER_GROUP, 'Collect Uniforms', ('cosmetic', 'uniform'), ((1, starter),),
                   'COLLECT_STARTER_UNIFORMS', LOCAL),
        Collection(27253, STARTER_GROUP, 'Collect Unlockables', ('cosmetic', 'icon', 'banner', 'sound', 'call'),
                   ((3, ()),), 'COLLECT_STARTER_UNLOCKABLE'),
        *(Collection(27420 + index, 27015, name, ('cosmetic', kind), stub_steps(*steps), f'COLLECT_UNIFORMS_{art}',
                     LOCAL) for index, (name, kind, art, steps) in enumerate(UNIFORMS)),
        *(Collection(27310 + index, 27004, f'Variant {name}',
                     (dd_rewards.card(name, 'Spooky', 99), VARIANT_VOUCHERS[index]),
                     ((2, (dd_rewards.card(name, 'Spooky', 99, variant=True),)),),
                     f'COLLECT_SPOOKY_{name.split()[-1].upper()}', link=f'= Variant {name.replace("J.R.", "J. R.")}')
          for index, name in enumerate(VARIANT_NAMES)),
        Collection(27600, INNING_GROUP, '9th Inning Boss Collection',
                   (dd_rewards.card('Chipper Jones', 'Signature', 99),
                    dd_rewards.card('Ted Williams', 'Milestone', 99)),
                   ((2, (INNING_VOUCHER,)),), 'COLLECT_INNING_09'),
        Collection(27601, INNING_GROUP, '10th Inning XP Path Voucher', (INNING_VOUCHER,), ((1, ()),),
                   'COLLECT_INNING_10'),
    )
    yield from spotlight()
    yield from mission_collections()


INNING_VOUCHER = dd_rewards.item('10th Inning XP Path Voucher', texture='VOUCHER_COLLECT_INNING_10',
                                 sub_category_id=10007)
# What the two collections of a month pay: for the last cards of its programs, then for the best ones of its packs, who
# also give a pack of the month's players for the first five.
LIGHTNING = {
    'April': ('5 Elly De La Cruz (Spotlight 94)', '10 José Soriano (Spotlight 93), 16 Chipper Jones (Spotlight 94)'),
    'May': ('4 Aaron Judge (Spotlight 95), 5 Jacob Misiorowski (Spotlight 96)',
            '10 Cristopher Sánchez (Spotlight 95), 15 Fernando Tatis Jr. (Spotlight 96)'),
    'June': ('3 Sandy Alcantara (Milestone 97), 4 Pete Crow-Armstrong (Spotlight 98)',
             '8 Dansby Swanson (Spotlight 97), 13 Cedric Mullins (Spotlight 98)'),
    'July': ('3 Salvador Perez (Milestone 99), 4 CJ Abrams (Spotlight 99)',
             '8 Brice Turang (Spotlight 99), 13 David Ortiz (Spotlight 99)'),
    'August': ('3 JJ Bleday (Milestone 99), 4 Jac Caglianone (Spotlight 99)',
               '8 Corey Seager (Spotlight 99), 13 Kris Bryant (Spotlight 99)'),
    'September': ('4 Carter Jensen (Spotlight 99)', '8 Brett Baty (Spotlight 99), 13 Lance Berkman (Spotlight 99)'),
}


def spotlight():
    def tiers(text):
        return tuple((int(count), (programs.card_named(name),))
                     for count, name in (step.split(' ', 1) for step in text.split(', ')))

    for index, month in enumerate(MONTHS):
        drops = [program for program in reversed(programs.PROGRAMS.values())
                 if program.name.startswith(f'{month} Spotlight Drop')]
        bosses = tuple([reward for _, given in program.levels for reward in given if reward.kind == 'card'][-1]
                       for program in drops)
        players = dd_packs.BY_NAME[f'{month} Spotlight Player Pack']
        group, art = SPOTLIGHT_GROUP + index, f'COLLECT_SPOTLIGHT_{month.upper()}'
        yield Collection(27620 + index, group, f'{month} Lightning', bosses, tiers(LIGHTNING[month][0]), art)
        yield Collection(27630 + index, group, f'{month} Retro Lightning', dd_rewards.PACK_RULES[players.value].draws,
                         ((5, (players,)), *tiers(LIGHTNING[month][1])), f'{art}_RETRO')


# ---- what single missions of programs ask for ------------------------------------------------------------------------
# Where SDS lists them with others: by the program's number.
MISSION_GROUPS = {10773: 27017, 10694: 27018}
# What is known of their own rewards.
MISSION_PAY = {
    '2026 Finest 1 Program Collection': '2500 XP', 'Collect Spooky Clay Buchholz': '2500 XP',
    'Collect Spooky Kerry Wood OR Spooky Bo Bichette': '2500 XP',
    'Common Courtesy Collection': 'Trevor Story (Contributor 90) + Jorge Soler (Postseason 89) + '
                                  'Carlos Pena (Breakout 88) + Kerry Wood (2nd Half Heroes 87)'}


def asked_for(link):
    """The cards or items of a mission's text: 'Mookie Betts (Captain 99)', several joined with +, 'Icon: …', or
    'Spotlight in June Spotlight Week 1 Pack' and '88 in Deluxe New Threads Pack' for some of a pack's players."""
    kind, inside, name = link.partition(' in ')
    if not inside:
        return programs.rewards(link)
    rule = dd_rewards.PACK_RULES[dd_packs.BY_NAME[name].value]
    if kind.isdecimal():
        return 'series', rule.series, (int(kind), int(kind))
    return tuple(reward for reward in rule.draws if reward.value.series == kind)


def mission_collections():
    """A small collection for every mission that asks for one, the same one where several ask for the same."""
    asked = {}
    for program in reversed(programs.PROGRAMS.values()):
        for task in program.tasks:
            if task.stat == 'collection' and not task.link.startswith('= '):
                asked.setdefault(task.link, (program, task))
    for link, (program, task) in asked.items():
        number = program.id * 100 + [other.key for other in program.tasks if other.stat == 'collection'].index(task.key)
        name = re.sub(r'^(BONUS|OPTIONAL): ', '', task.name)
        pay = programs.rewards(MISSION_PAY[name]) if name in MISSION_PAY else ()
        yield Collection(number, MISSION_GROUPS.get(program.id, 0), name, asked_for(link), ((task.target, pay),),
                         link=link)


COLLECTIONS = {entry.id: entry for entry in base_collections()}
LINKS = {entry.link or f'= {entry.name}': entry.id for entry in COLLECTIONS.values()}
programs.NUMBERS.update({('collection', link): number for link, number in LINKS.items()})
SHOWCASE = {                    # what a group's tile shows beside its picture
    LIVE_GROUP: COLLECTIONS[MLB].tiers[-1][1][:1],
    STARTER_GROUP: (dd_rewards.SHOW,),
    **{entry.group: entry.tiers[-1][1] for entry in FEATURED},
}


# ---- members and progress --------------------------------------------------------------------------------------------
def kind_of(type_id, fields):
    """What a cosmetic is, for the collections' rules: ('uniform', 'gold') for a uniform, else one word."""
    sub = fields.get('sub_category_id')
    if type_id == 2:
        return {cosmetics.BAT_SLOT: ('bat',), cosmetics.SOCK_SLOT: ('sock',)}.get(fields.get('slot_type_id'), ())
    if type_id != 7:
        return ()
    if sub in CALL_SUBS:
        return ('call',)
    if sub == cosmetics.UNIFORM_SUB:
        club, year = fields.get('unlock_id', -1), re.search(r'\b(1[89]|20)\d\d\b', fields.get('name', ''))
        grade = {2: 'milb', 3: 'gold'}.get(fields.get('rarity_id'))
        if grade is None and club in range(30):
            grade = ('al' if club < 15 else 'nl') if year and year[0] != '2026' else 'alternate'
        return ('uniform', grade)
    return {cosmetics.SOUND_CATEGORY: ('sound',), 10005: ('icon',), 10006: ('banner',)}.get(sub, ())


def find_members(dd, definition):
    rule, *criteria = definition.members or ('',)
    if not isinstance(rule, str):
        return tuple(dict.fromkeys(identifier(dd, reward) for reward in definition.members))
    if rule == 'cosmetic':
        own = cosmetics.catalogue(dd.romfs)
        wanted = [item for item, fields in own.items() if set(criteria) & set(kind_of(fields['type_id'], fields))]
        # The shop's and the rewards' numbers for things that this install doesn't have.
        wanted += [item for item, (_, kind, _, _, _, mode) in economy.ITEMS.items()
                   if mode == 'DD' and set(criteria) & set(kind_of(kind, economy.ITEM_PRESENTATION.get(item, {})))
                   and economy.install_item(dd, item) is None]
        return tuple(dict.fromkeys(wanted))
    if rule == 'starters':          # of the squad everybody begins with: by position, or its starting pitchers
        return (tuple(item for item, position in dd.initial['lineup'] if position in criteria)
                or tuple(dd.initial['starters']))
    if rule == 'series':
        return series_members(dd, definition, *criteria)
    club = criteria[0] if criteria else None
    found = sorted((card for card in dd.cards.values() if (card.imported or {}).get('series', 'Live') == 'Live'
                    and (club is None or card.team == club) and (rule != 'common' or card.rank < 65)),
                   key=lambda card: (card.imported is None, -card.rank, card.item))
    return tuple(card.item for card in found[:None if club is None else TEAM_CARDS])


def series_members(dd, definition, series, ranks, others=()):
    """The series' cards, the best first, without its last reward, the cards that only an exchange gives and the no-sell
    twins (a variant has the same name and rating as the card that packs give)."""
    cards = [card for card in dd.cards.values() if card.imported and card.imported['series'] == series
             and (ranks is None or ranks[0] <= card.rank <= ranks[1])]
    name = lambda card: (dd_rewards.normalized(card.imported['name']), card.rank)
    sold = {name(card) for card in cards if card.imported.get('is_sellable')}
    last = {identifier(dd, reward) for reward in definition.tiers[-1][1] if reward.kind == 'card'}
    kept = [card for card in cards if card.item not in last and card.imported.get('locations') != ['EXCHANGE']
            and (card.imported.get('is_sellable') or name(card) not in sold)]
    kept += [dd.cards[item] for item in (identifier(dd, reward) for reward in others) if item in dd.cards]
    return tuple(card.item for card in sorted(kept, key=lambda card: (-card.rank, name(card), card.item)))


def identifier(dd, reward):
    return dd_rewards.resolve(dd, reward.value) if reward.kind == 'card' else reward.value


def members(dd, definition):
    """The numbers of a collection's cards or items; kept, as the hub asks for every collection and the card list
    doesn't change."""
    kept = dd.__dict__.setdefault('_dd_members', {})
    if kept.get('cards') is not dd.cards:
        kept.clear()
        kept['cards'] = dd.cards
    if definition.id not in kept:
        kept[definition.id] = find_members(dd, definition)
    return kept[definition.id]


def holdings(dd):
    """{item: copies} of what the player has. An install's own item stands under the install's number."""
    state = dd.state or {}
    have = dict.fromkeys(dd.base_owned(state), 1)
    for key, count in state.get('owned_items', {}).items():
        item = int(key)
        if count > 0:
            item = item if item in dd.cards else economy.install_item(dd, item) or item
            have[item] = have.get(item, 0) + count
    return have


def saved(state, number):
    entry = state.get('dd_collections', {}).get(str(number))
    if entry is None and number == STARTER_INFIELD and state.get('starter_collection'):
        old = state['starter_collection']          # as Fastball 0.2.2 saved it
        return dict(uuids=old.get('locked', ()), paid=[4] if old.get('claimed') else [])
    return entry or {}


def collected(dd, state, definition):
    """The members that are in."""
    entry, known = saved(state, definition.id), members(dd, definition)
    if 'uuids' in entry:
        return {item for item in known if dd.cards[item].fields()['uuid'] in entry['uuids']}
    inside = {item if item in dd.cards else economy.install_item(dd, item) or item for item in entry.get('locked', ())}
    return inside & set(known)


def steps(dd, definition):
    """[(the step's own number, the cards it takes here, rewards)], rising. A card list without all of a collection's
    cards takes fewer of them."""
    here, last, rows = len(members(dd, definition)), definition.tiers[-1][0], []
    limit = min(here, last)
    for count, rewards in reversed(definition.tiers):
        limit = count if here >= last else max(1, min(limit, -(-count * here // last)))
        rows.append((count, limit, rewards))
        limit -= 1
    return rows[::-1]


def target(dd, definition):
    return steps(dd, definition)[-1][1]


def paid(state, definition):
    """Whether the last step has been handed out."""
    return definition.tiers[-1][0] in saved(state, definition.id).get('paid', ())


def progress(dd, state, definition):
    if paid(state, definition):
        return target(dd, definition)
    if definition.parts:
        return sum(complete(dd, state, COLLECTIONS[part]) for part in definition.parts)
    return len(collected(dd, state, definition))


def complete(dd, state, definition):
    """A division, league or MLB is complete once it has paid: its parts may all be there before that."""
    return paid(state, definition) or not definition.parts and progress(dd, state, definition) >= target(dd, definition)


def listed(dd, group):
    """A group's collections, without those that this card list has nothing for."""
    return [entry for entry in COLLECTIONS.values() if entry.group == group and members(dd, entry)]


def ready(dd, definition, have):
    """The owned members that could go in now: not those that the player keeps out."""
    if definition.parts or complete(dd, dd.state, definition):
        return []
    inside, out = collected(dd, dd.state, definition), set(dd.state.get('collect_keep', ()))
    return [item for item in members(dd, definition) if have.get(item) and item not in inside and item not in out]


def locked_ids(dd, state):
    """The cards and items that are in some collection."""
    numbers = {number for row in state.get('dd_collections', {}).values() for number in row.get('locked', ())}
    old = set(state.get('starter_collection', {}).get('locked', ()))
    if old:
        numbers.update(card.item for card in dd.cards.values() if card.fields()['uuid'] in old)
    return numbers


# ---- collecting ------------------------------------------------------------------------------------------------------
def pay(dd, state, definition, inside):
    """Save what is in a collection and hand out the steps it reached."""
    done = set(saved(state, definition.id).get('paid', ()))
    for count, needed, rewards in steps(dd, definition):
        if needed <= len(inside) and count not in done:
            for reward in rewards:
                dd_rewards.grant(dd, state, reward)
            done.add(count)
    state.setdefault('dd_collections', {})[str(definition.id)] = dict(locked=sorted(inside), paid=sorted(done))


def collect(dd, chosen):
    """Put items into collections: {collection number: items}. -> the collections that this finished, a division, league
    or MLB after the last one of its parts"""
    have, state, finished = holdings(dd), deepcopy(dd.state), []
    for number, items in chosen.items():
        definition = COLLECTIONS[number]
        inside, known = collected(dd, state, definition), set(members(dd, definition))
        added = set(items) - inside
        if definition.parts or not added or complete(dd, state, definition):
            continue
        if any(item not in known or not have.get(item) for item in added):
            raise economy.DDRequestError('You must own every selected card or item in this set.')
        base, no_sell = dd.base_owned(state), state.setdefault('no_sell_items', {})
        for key in state.get('owned_items', {}):            # what is collected can't be sold any more
            item = int(key)
            if item not in base and (item in added or economy.install_item(dd, item) in added):
                no_sell[key] = max(1, no_sell.get(key, 0))
        inside |= added
        pay(dd, state, definition, inside)
        programs.reach(dd, state, 'collection', definition.link or f'= {definition.name}', len(added))
        for key, collection in progression.COLLECTIONS.items():
            if collection == number:
                progression.advance(state, 0, {key: len(added)})
        if complete(dd, state, definition):
            finished.append(definition)
    for number in PARENTS:
        definition = COLLECTIONS[number]
        if not paid(state, definition) and progress(dd, state, definition) >= len(definition.parts):
            pay(dd, state, definition, members(dd, definition))
            finished.append(definition)
    if state != dd.state:
        dd.save(state)
    return finished


def numbers(text):
    """A list the game sends: "12,34,56"."""
    try:
        text = str(text or '')
        if len(text) > 13000:
            raise ValueError
        return [int(part) for part in text.split(',') if part]
    except ValueError as exc:
        raise economy.DDRequestError('Invalid item selection.') from exc


def selection(params):
    """What collection.advance asks for. The Live Series' Collect All sends several collections: their numbers, and how
    many of the items belong to each."""
    items = numbers(params.get('item_ids'))
    if params.get('collection_ids'):
        chosen, counts = {}, numbers(params.get('item_counts'))
        for number, count in zip(numbers(params['collection_ids']), counts):
            chosen.setdefault(number, []).extend(items[:count])
            items = items[count:]
    else:
        chosen = {int(params.get('collection_id') or 0): items}
    if not set(chosen) <= set(COLLECTIONS):
        raise economy.DDRequestError('Unknown collection.')
    return chosen


# ---- the answers -----------------------------------------------------------------------------------------------------
def tile(dd, definition):
    count, total = progress(dd, dd.state, definition), target(dd, definition)
    return dict(id=definition.id, name=definition.name, collection_group_id=definition.group,
                description=definition.name, texture_name=definition.art, is_first_collection=0,
                is_complete=int(count >= total),
                progress_current=min(total, count), progress_max=total, provenance=definition.provenance)


def groups_reply(dd, node, parent):
    have = holdings(dd)
    for group, name, description, art in GROUPS:
        rows = [(entry, progress(dd, dd.state, entry), target(dd, entry)) for entry in listed(dd, group)]
        if not rows:
            continue
        done = sum(count >= total for _, count, total in rows)
        # The Live Series counts its teams' cards, not the divisions and leagues that they finish.
        count = sum(count for entry, count, _ in rows if not entry.parts)
        total = sum(total for entry, _, total in rows if not entry.parts)
        row = node(parent, 'collection_group', id=group, name=name, description=description, texture_name=art,
                   collection_count=len(rows), collections_complete=done, total_items=total, collected_items=count,
                   num_complete_collections=done, total_collections=len(rows),
                   num_collectable=sum(len(ready(dd, entry, have)) for entry, _, _ in rows),
                   progress_current=count, progress_max=total)
        shown = node(row, 'featured_items')
        for reward in SHOWCASE.get(group, ()):
            dd_rewards.reward_face(dd, node, shown, reward, tag='featured_item')


def live_hub(dd, node, response):
    """The Live Series page: 30 teams by division, the six divisions, then MLB and its two leagues. `notification` picks
    one of the page's marks: 1 ready to complete, 2 rewards to collect, 3 cards to collect."""
    have = holdings(dd)
    for group, tag, collections in (('teams', 'team', TEAMS), ('divisions', 'division', DIVISIONS),
                                    ('leagues', 'league', (MLB, AMERICAN, NATIONAL))):
        holder = node(response, group)
        for index, number in enumerate(collections):
            entry = COLLECTIONS[number]
            count, total, waiting = progress(dd, dd.state, entry), target(dd, entry), len(ready(dd, entry, have))
            row = node(holder, tag, id=number, name=entry.name, collected=min(count, total), collection_max=total,
                       complete=int(complete(dd, dd.state, entry)),
                       notification=0 if not waiting else 1 if count + waiting >= total else 3)
            if group == 'teams':
                row.attrib.update(team_id=str(index), abbreviation=affinity.CLUBS[index].abbreviation)
            dd_rewards.reward_face(dd, node, node(row, 'reward'), entry.tiers[-1][1][0])


def collect_all(dd, node, response, params):
    """The cards that Collect All would take, and those that the player keeps out. From a team's tile on the Live Series
    page they are that team's, from a division's the five teams'."""
    number, division = int(params.get('collection_id') or 0), int(params.get('division_id') or 0)
    chosen = [COLLECTIONS[number]] if number in COLLECTIONS else []
    if division in DIVISION_NUMBERS and number not in TEAMS:
        chosen = [COLLECTIONS[team] for team in COLLECTIONS[DIVISIONS[division - DIVISION_NUMBERS[0]]].parts]
    have, out = holdings(dd), set(dd.state.get('collect_keep', ()))
    lists = {'available': [(entry, item) for entry in chosen for item in ready(dd, entry, have)],
             'locked': [(entry, item) for entry in chosen for item in members(dd, entry)
                        if item in out and have.get(item) and item not in collected(dd, dd.state, entry)]}
    grades = [economy.item_fields(dd, item).get('rarity_id') for _, item in lists['available']]
    items = node(response, 'items', have_collectable_cards=int(bool(lists['available'])),
                 have_locked_cards=int(bool(lists['locked'])),
                 **{f'rarity_{grade}': grades.count(grade) for grade in range(6)})
    for tag, rows in lists.items():
        holder = node(items, tag)
        for entry, item in rows:
            economy.profile_item(node, holder, economy.item_fields(dd, item), have[item], False, collection_id=entry.id,
                                 collection_index=0, is_collectable=int(tag == 'available'))


def reward_rows(dd, node, parent, definition, tiers):
    done = saved(dd.state, definition.id).get('paid', ())
    for count, needed, rewards in tiers:
        first = next((reward for reward in rewards if reward.kind in ('item', 'card', 'pack')), None)
        stubs, xp = (sum(reward.value for reward in rewards if reward.kind == kind) for kind in ('stubs', 'xp'))
        row = node(parent, 'reward', item_id=identifier(dd, first) if first else 0, qty_required=needed,
                   has_collected=int(count in done), stubs=stubs, xp=xp, name='Stubs' if stubs else 'XP')
        if first:
            face = dd_rewards.reward_face(dd, node, row, first, quantity=rewards.count(first), preview=True)
            row.set('name', face.get('name', ''))


def celebration(dd, node, response, definition):
    """The Live Series' celebration: up to five of the cards that finished the collection, and the reward itself with
    the card's own fields, as the page draws it like one of them."""
    detail = node(response, 'collection', **tile(dd, definition), complete=1)
    items = node(detail, 'items')
    shown = members(dd, definition) if definition.parts else [
        item for item in members(dd, definition) if item in collected(dd, dd.state, definition)]
    for item in shown[:5]:
        economy.profile_item(node, items, economy.item_fields(dd, item), 1, True, collection_index=1)
    total = target(dd, definition)
    rewards = node(detail, 'rewards', progress_current=total, progress_max=total)
    reward_rows(dd, node, rewards, definition, steps(dd, definition)[-1:])
    for row in rewards:
        face = row.find('item')
        for key, value in face.attrib.items() if face is not None else ():
            row.attrib.setdefault(key, value)


def view(dd, node, response, definition, params):
    size = max(5, min(100, int(params.get('per_page') or PAGE_SIZE)))
    have, inside, out = holdings(dd), collected(dd, dd.state, definition), set(dd.state.get('collect_keep', ()))
    order = list(members(dd, definition))
    if definition.members[:1] == ('cosmetic',):
        order.sort(key=lambda item: (not have.get(item), item in inside))        # hundreds of them: what is owned first
    pages = max(1, -(-len(order) // size))
    page = max(1, min(pages, int(params.get('page') or 1)))
    attrs = tile(dd, definition)
    detail = node(response, 'collection', **attrs, complete=attrs['is_complete'], page=page, total_pages=pages)
    items = node(detail, 'items')
    done = complete(dd, dd.state, definition)
    for item in order[(page - 1) * size:page * size]:
        held = item in inside or bool(definition.parts and done)
        fields = dict(slot_type_id=0, sub_category_id=0) | economy.item_fields(dd, item)
        economy.profile_item(node, items, fields, have.get(item, 0),
                             held or bool(dd.state.get('no_sell_items', {}).get(str(item))),
                             collection_index=int(held), collected=int(held), is_collectable=int(item not in out))
    rewards = node(detail, 'rewards', progress_current=attrs['progress_current'], progress_max=attrs['progress_max'])
    reward_rows(dd, node, rewards, definition, steps(dd, definition))


ROUTES = frozenset(f'collection.{name}' for name in (
    'view_groups', 'view_collections', 'view', 'view_collect_all', 'advance', 'view_live_series', 'celebration',
    'toggle_is_collectable'))


def reply(dd, node, response, route, params):
    if route == 'collection.view_groups':
        groups_reply(dd, node, node(response, 'collection_groups'))
    elif route == 'collection.view_live_series':
        live_hub(dd, node, response)
    elif route == 'collection.view_collections':
        parent, have = node(response, 'collections'), holdings(dd)
        for entry in listed(dd, int(params.get('collection_group_id') or 0)):
            node(parent, 'collection', **tile(dd, entry), num_collectable=len(ready(dd, entry, have)))
    elif route == 'collection.toggle_is_collectable':
        out = set(dd.state.get('collect_keep', ())) ^ {int(params.get('item_id') or 0)}
        dd.save(dict(dd.state, collect_keep=sorted(out)))
    elif route == 'collection.view_collect_all':
        collect_all(dd, node, response, params)
    elif route == 'collection.advance':
        chosen = selection(params)
        finished = {entry.id for entry in collect(dd, chosen)}
        for number in chosen:
            # `complete` is for the menus, which take 1; the game's own reader of `is_complete` takes "true". With
            # is_live_series the celebration also plays after a card's own page.
            node(response, 'collection', id=number, name=COLLECTIONS[number].name, complete=int(number in finished),
                 is_complete='true' if number in finished else 'false', is_live_series=int(number in TEAMS))
        for number, tag in PARENTS.items():
            node(response, tag, id=number, complete=int(number in finished))
    else:
        number = int(params.get('collection_id') or 0)
        if number not in COLLECTIONS:
            raise economy.DDRequestError('Unknown collection.')
        if route == 'collection.celebration':
            celebration(dd, node, response, COLLECTIONS[number])
        else:
            view(dd, node, response, COLLECTIONS[number], params)
