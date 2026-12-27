"""The packs that Diamond Dynasty's programs, collections, maps and shops hand out: SDS's names and pictures, and what
is in them. BY_NAME finds one by the name that SDS's programs write.

The first name given to `product` is where a pack's number comes from, so it stays as it was in earlier saves; `title`
is the one that shows."""

from copy import deepcopy
from dataclasses import replace
from secrets import SystemRandom, randbelow

import dd_economy as economy
from dd_rewards import (
    BALLIN, PACK_RULES, SHOW, WBC_SERIES, PackRule, Reward, blank_pack, card, grant, local_id, offered_rounds, pack,
    players, product, resolve, uniform,
)

PACK_ROUTES = economy.PACK_OPEN | {'inventory.draft_pack_open', 'inventory.draft_pack_submit_picks'}
HEADLINERS = pack(economy.HEADLINERS)
BY_NAME = {'The Show Pack': SHOW, "Ballin' is a Habit Pack": BALLIN, 'Headliners Pack': HEADLINERS}


def named(name, description, texture, *, saved='', no_sell=True, **contents):
    """A pack by SDS's name, as a reward. `saved`: the name that its number comes from."""
    made = replace(pack(product(saved or name, description, texture, title=name, **contents)), no_sell=no_sell)
    BY_NAME[name] = made
    return made


def choice(name, description, options, texture, **more):
    """A pack to pick one card (or pack) from."""
    return named(name, description, texture, rounds=((1, tuple(options)),), **more)


def tiered(name, description, texture, *tiers, saved=''):
    """A choice pack whose offer is one tier. Each tier is (one in, rewards), rarest first."""
    return named(name, description, texture, saved=saved, rounds=((1, tiers[-1][1]),), tiers=tiers)


def chase_pack(number, name, series):
    return pack(product(f'Chase Pack {number}',
                        f'Contains 1 Diamond player with a chance to find {series} Series {name}.',
                        f'PACK_CHASE{number}', series='Live', band=(85, 99), chase=card(name, series, 99)))


def mixed(entries):
    return tuple(card(name, series, rank, recorded_club=club) for name, series, rank, club in entries)


def clubbed(series, entries):
    return tuple(card(name, series, rank, recorded_club=club) for name, rank, club in entries)


# ---- promo packs: Deluxe holds one card of a series, Premier three, Ultra five ---------------------------------------
# What it is called, the series, the ratings, the pictures' stem.
PROMOS = (
    ('Moonshot', 'Moonshot', (0, 99), 'MOONSHOT'), ('Pipeline', 'Pipeline', (0, 99), 'PIPELINE'),
    ('Trade Deadline', 'New Threads', (92, 99), 'DEADLINE'), ('2026 All-Star', '2026 All-Star', (0, 99), 'ASG2026'),
    ('Summer', 'Summer', (0, 99), 'SUMMER'), ('Vintage', 'Vintage', (0, 99), 'VINTAGE'),
    ('Mural', 'Mural', (0, 99), 'MURAL'), ('Cityscapes', 'Cityscapes', (0, 99), 'CITYSCAPES'),
    ('Jackie Robinson Day', '', (), 'JRD'), ('Candy Basket', 'Egg Hunt', (0, 99), 'BASKET'),
    ('New Threads', 'New Threads', (0, 91), 'NEWTHREADS'),
    ('World Baseball Classic', WBC_SERIES, (85, 90), 'WBC'),
)
SAVED = {'2026 All-Star': 'All-Star Game'}
JACKIE = clubbed('The Negro Leagues', (('Josh Gibson', 91, ''), ('John Donaldson', 91, ''), ('Biz Mackey', 90, ''))) + \
    clubbed('Awards', (('Gunnar Henderson', 91, 'BAL'), ('Jacob deGrom', 91, 'NYM'), ('Tommy Edman', 91, 'STL')))


def promo(size, count, name, series, band, stem):
    title = f'{name} {size} Pack' if name == 'Candy Basket' else f'{size} {name} Pack'
    drawn = dict(series=series, band=band, count=count) if series else dict(draws=JACKIE, count=count)
    return named(title, f'Contains {count} Player{"s" * (count > 1)}', f'PACK_{stem}_{size.upper()}',
                 saved=f'{SAVED.get(name, name)} {size} Pack', **drawn)


DELUXE_OPTIONS = tuple(promo('Deluxe', 1, *row) for row in PROMOS)
DELUXE_CHOICE = choice('Deluxe Choice Pack', 'Choose 1 Deluxe Pack.', DELUXE_OPTIONS, 'CPACK_RANDOM_DELUXE')
RANDOM_DELUXE = named('Deluxe Pack', 'Contains a random Deluxe Pack.', 'PACK_RANDOM_DELUXE', draws=DELUXE_OPTIONS)
EGG_TIERS = 'Choose 1 Diamond player item from one of two tiers: Rare (90 OVR) and Base (88 OVR).'
BUNNY = tiered('Chocolate Bunny Choice Pack', EGG_TIERS, 'CPACK_CHOCOLATE_BUNNY', (10, clubbed('Egg Hunt', (
    ('Bryan Reynolds', 90, 'PIT'), ('Austin Riley', 90, 'ATL'), ('Ray Durham', 90, 'CWS')))), (1, clubbed('Egg Hunt', (
        ('Jim Kaat', 88, 'MIN'), ('Mike Napoli', 88, 'TEX'), ('Kyle Stowers', 88, 'MIA')))), saved='Chocolate Bunny')
EGGS = tiered('Chocolate Eggs Choice Pack', EGG_TIERS, 'CPACK_CHOCOLATE_EGGS', (10, clubbed('Egg Hunt', (
    ('Cam Schlittler', 90, 'NYY'), ('James Wood', 90, 'WAS'), ('Rafael Devers', 90, 'SF')))), (1, clubbed('Egg Hunt', (
        ('Shawn Armstrong', 88, 'CLE'), ('Torii Hunter', 88, 'LAA'), ('Masyn Winn', 88, 'STL')))),
    saved='Chocolate Eggs')
PREMIER_PACKS = tuple(promo('Premier', 3, *row) for row in PROMOS if row[0] != 'Candy Basket')
BY_NAME['Premier World Baseball Classic Program Pack'] = PREMIER_PACKS[-1]
PREMIER_OPTIONS = (*PREMIER_PACKS[:9], BUNNY, EGGS, *PREMIER_PACKS[9:])
PREMIER_CHOICE = choice('Premier Choice Pack', 'Choose 1 Premier Pack.', PREMIER_OPTIONS, 'CPACK_RANDOM_PREMIER')
PREMIER_RANDOM = named('Premier Pack', 'Contains 3 Players', 'PACK_RANDOM_PREMIER', count=3, band=(75, 99))
ULTRA_OPTIONS = tuple(promo('Ultra', 5, *row) for row in PROMOS if row[0] != 'Candy Basket')

ULTRA = pack(product('Ultra Pack', 'Contains a random Ultra Pack.', 'PACK_RANDOM_ULTRA', draws=ULTRA_OPTIONS))


def bundle(count, name, texture):
    return named(name, f'Contains {count} The Show Packs.', texture, contents=(SHOW,) * count)


for number in (5, 10, 20, 50):
    bundle(number, f'{number} The Show Packs', f'BOX{number:02}_THESHOW')
BUNDLE_5, BUNDLE_10, BUNDLE_20 = (bundle(number, f'{number} The Show Packs Bundle', f'BOX_MINISEASONS_BUNDLE{size}')
                                  for number, size in ((5, '_5'), (10, '_10'), (20, '')))
# The live pack costs as much as ten The Show Packs. Its item count is not published.
JUMBO = pack(product('JUMBO The Show Pack', 'Contains 10 The Show Packs.', 'PACK_THESHOW_JUMBO', contents=(SHOW,) * 10))
LIVE_85, LIVE_89 = (pack(product(f'Live Series Diamond {low}+ Pack', f'Contains 1 Live Series {low}+ OVR player.',
                                 f'PACK_LIVE_DIAMOND_{low}', series='Live', band=(low, 99))) for low in (85, 89))


CHASE_28, CHASE_29 = chase_pack(28, 'Larry Walker', 'Finest'), chase_pack(29, 'Mike Trout', 'Awards')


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
    '2026 ASG MidSummer Classic Choice Pack',
    'Choose 1 Red Diamond 2026 All-Star player item from one of three rarity tiers.', 'CPACK_ASG2026_REACTIVE',
    (10, players('2026 All-Star', (('Yoshinobu Yamamoto', 98), ('Dylan Cease', 98)))),
    (3, players('2026 All-Star', (('Tristan Peters', 97), ('Jesús Luzardo', 97)))),
    (1, players('2026 All-Star', (('Nick Martinez', 96), ('Iván Herrera', 96)))),
    saved='2026 All-Star Night Choice Pack')
PIPELINE_THREE = pack(product(
    'Pipeline No-Sell Choice Pack', 'Choose 3 Pipeline Series player items. Items cannot be sold.',
    'CPACK_PIPELINE_CHOOSE3',
    rounds=((3, players('Pipeline', (
        'Seth Hernandez', 'Sebastian Walcott', 'Mike Sirota', 'Ethan Holliday', 'Liam Doyle', 'Josuar Gonzalez',
        'Ethan Salas', 'Ralphy Velazquez', 'Bryce Rainer', 'Michael Arroyo', 'Jhonny Level', 'Gage Wood',
        'Nate George', 'Carlos Lagrange', 'Kayson Cunningham'))),)))
SPRING_BREAKOUT = pack(product(
    'Spring Breakout Two-Player Choice Pack', 'Choose 2 of 12 Diamond Spring Breakout player items.',
    'CPACK_SPRINGBREAKOUT', rounds=((2, tuple(card(name, 'Spring Breakout', 88) for name in (
        'Charlie Condon', 'Jesús Made', 'JJ Wetherholt', 'Kade Anderson', 'Lazaro Montes', 'Max Clark',
        'Michael Arroyo', 'Rainiel Rodriguez', 'Jamie Arnold', 'Eli Willits', 'Ryan Sloan', 'Franklin Arias'))),)))
# Three of the live pack's cards are identified.
RISING_ROOKIES = pack(product('Rising Rookies Choice Pack', 'Choose 1 Red Diamond player item.', 'CPACK_RISING_ROOKIES',
                              rounds=((1, (card('Trey Yesavage', 'Cityscapes', 96),
                                           card('JJ Wetherholt', 'Cityscapes', 96),
                                           card('Samuel Basallo', 'Mural', 96))),)))

# ---- packs to choose from --------------------------------------------------------------------------------------------
FINEST_POOLS = (
    (('Fernando Tatis Jr.', 'Jhoan Duran', 'Shohei Ohtani'),
     ('Walbert Ureña', 'Miguel Vargas', 'Sonny Gray', 'David Bednar', 'CJ Abrams')),
    (('Andy Pages', 'Cristopher Sánchez', 'Mason Miller'),
     ('Cade Smith', 'Michael Wacha', 'Max Fried', 'Jacob Latz', 'Dillon Dingler')),
    (('Kyle Schwarber', 'Josh Hader', 'Chris Sale'),
     ('Chase DeLauter', 'Louis Varland', 'TJ Rumfield', 'Eduardo Rodriguez', 'Drew Rasmussen')),
)
FINEST_PACKS = tuple(
    named(f'2026 Finest Choice Pack {index}', 'Choose 1 Red Diamond player item from one of two tiers: Rare (1:5): '
          + ', '.join(name.split()[-1] for name in rare) + ' | Base (1:1): '
          + ', '.join(name.split()[-1] for name in base) + '.',
          'CPACK_DIAMOND_PLAYER', saved=f'2026 Finest Pack {index} Choice',
          rounds=((1, players('2026 Finest', (*rare, *base))),),
          rare_rounds=((1, players('2026 Finest', rare)),))
    for index, (rare, base) in enumerate(FINEST_POOLS, 1)
)
ULTRA_CHOICE = choice('Ultra Choice Pack', 'Choose 1 Ultra Pack or Finest Choice Pack.',
                      (*reversed(FINEST_PACKS), *ULTRA_OPTIONS), 'CPACK_RANDOM_ULTRA', saved='Ultra or Finest')
for identifier, options, description in (           # the XP path's own
    (economy.FINEST, FINEST_PACKS, 'Choose 1 2026 Finest Choice Pack.'),
    (economy.ULTRA_FINEST, (*FINEST_PACKS, *ULTRA_OPTIONS), 'Choose 1 Ultra Pack or Finest Choice Pack.'),
):
    PACK_RULES[identifier] = PackRule(description, rounds=((1, options),))
WS_REWIND_PLAYERS = (
    ('Byron Buxton', '2026 Finest', 99), ('Bryce Harper', '2026 Finest', 99),
    ('Vladimir Guerrero', 'Milestone', 99), ('Lou Boudreau', 'Awards', 99),
    ('Terry Pendleton', 'Awards', 99), ('Aníbal Sánchez', 'Milestone', 99),
    ('Ryan Braun', 'Milestone', 99), ('Jason Varitek', 'Milestone', 99),
    ('Cody Bellinger', '2026 All-Star', 98), ('Jhoan Duran', '2026 All-Star', 98),
    ('Jorge Polanco', 'Topps Now', 96), ("Darren O'Day", 'Finest', 96),
    ('Chris Sale', 'All-Star', 94), ('Alex Bregman', 'Awards', 94),
    ('Christian Yelich', 'Awards', 92), ('Trea Turner', 'Awards', 92),
    ('Geraldo Perdomo', 'World Baseball Classic', 90), ('Clayton Kershaw', 'World Baseball Classic', 90),
)
WS_REWIND = choice('Ranked FOREVER - World Series REWIND Choice Pack',
                   'Choose 1 of 6 Diamond or 1 of 12 Red Diamond player items.',
                   (card(*row) for row in WS_REWIND_PLAYERS),
                   'CPACK_RANKED_WS_REWIND', saved='World Series Reward Rewind')
EVENT_REWIND_PLAYERS = (
    ('Iván Rodríguez', 'Awards', 99), ('Andy Pettitte', 'Awards', 99), ('Bobby Grich', 'Moonshot', 99),
    ('Curtis Granderson', 'Moonshot', 99), ('Harmon Killebrew', 'Field of Dreams', 99),
    ('Robin Roberts', 'Field of Dreams', 99), ('Trevor Hoffman', 'Hall of Fame', 99),
    ('Yandy Díaz', '2026 All-Star', 97), ('Nick Castellanos', 'Awards', 96), ('Roman Anthony', 'Summer', 96),
    ('Gleyber Torres', 'Vintage', 93), ('Mike Moustakas', 'Mural', 93),
    ('Carlos Cortes', 'Spotlight', 92), ('Lourdes Gurriel Jr.', 'Mexico City', 92),
    ('Michael King', 'Mexico City', 92), ('Biz Mackey', 'The Negro Leagues', 90),
    ('Colson Montgomery', 'Egg Hunt', 89), ('Freddy Peralta', 'New Threads', 89),
    ('Leo De Vries', 'Spring Breakout', 89), ('Brice Turang', 'World Baseball Classic', 88),
)
EVENT_REWIND = choice('Events - Rewind - Player Choice Pack',
                      'Choose 1 of 20 Diamond or Red Diamond player items.',
                      (card(*row) for row in EVENT_REWIND_PLAYERS), 'CPACK_EVENTS_REWIND',
                      saved='Events Rewind Choice Pack')
BY_NAME['Ranked Ws Rewind'], BY_NAME['Events Rewind'] = WS_REWIND, EVENT_REWIND
DRAFT_NAMES = ('Roch Cholowsky', 'Vahn Lackey', 'Jackson Flora', 'Derek Curiel', 'Zion Rose',
               'Drew Burress', 'AJ Gracia', 'Tyler Bell', 'Jared Grindlinger', 'Trevor Condon',
               'Jacob Lombard', 'Justin Lebron', 'Liam Peterson', 'Cameron Flukey', 'Cade Townsend',
               'Carson Bolemon', 'Kuehns', 'Logan Reddemann', 'Cole Carlon', 'Bo Lowrance',
               'Aiden Ruiz', 'Caden Sorrell', 'Strohnider', 'Brody Bumila')
DRAFT = choice('2026 MLB Draft Choice Pack',
               'Choose 1 Red Diamond 2026 MLB Draft player item. Base, Mid, Rare or Variant.',
               (*players('2026 Draft', DRAFT_NAMES), card('Roch Cholowsky', '2026 Draft', 99, variant=True)),
               'CPACK_MLBDRAFT_CHOOSE1')
VAULT_NAMES = (
    ('Dick Allen', 'Awards'), ('Mike Trout', 'Awards', 99), ('Larry Walker', 'Finest', 99),
    ('Ozzie Smith', 'Awards'), ('Ryan Sloan', 'Pipeline'), ('Franklin Arias', 'Pipeline'),
    ('Theo Gillen', 'Pipeline'), ('Rainiel Rodríguez', 'Pipeline'), ('Leo De Vries', 'Pipeline'),
    ('Adrián Beltré', 'Awards'), ('Billy Wagner', 'Finest', 99), ('Willie McGee', 'Awards'),
    ('Byron Buxton', '2026 Finest'), ('Geraldo Perdomo', 'Awards', 99),
    ('Roch Cholowsky', '2026 Draft'), ('Yoshinobu Yamamoto', '2026 Finest'),
    ('Vahn Lackey', '2026 Draft'), ('Jackson Flora', '2026 Draft'), ('Derek Curiel', '2026 Draft'),
    ('Zion Rose', '2026 Draft'), ('Bryce Harper', '2026 Finest'), ('Lance Berkman', 'Postseason', 97),
    ('Chris Sale', '2026 Finest'), ('Derek Jeter', 'Jolt'), ('Ted Simmons', 'Jolt'),
    ('Trey Yesavage', 'Cityscapes', 96), ('Samuel Basallo', '2026 Topps Update Series Baseball'),
    ('Carlos Santana', 'Spooky'), ('Ken Griffey Jr.', 'Finest', 99), ('Shohei Ohtani', '2026 Finest'),
)
VAULT = choice('Vault Choice Pack', 'Choose 1 of 2 Diamond player items.', (card(*row) for row in VAULT_NAMES),
               'CPACK_VAULT_CHOOSE1', random_offer=2)
HEADLINER_PLAYERS = (
    ('Corey Kluber', 'Milestone', 99, 'NYY'), ('Cool Papa Bell', 'The Negro Leagues', 99, ''),
    ('Hank Thompson', 'Finest', 99, 'SF'), ('Ted Radcliffe', 'The Negro Leagues', 99, ''),
    ('Willard Brown', 'The Negro Leagues', 99, ''), ('Joe Morgan', 'Hall of Fame', 99, 'CIN'),
    ('Cliff Lee', 'Awards', 99, 'CLE'), ('Jered Weaver', 'Milestone', 99, 'LAA'),
    ('Bobby Doerr', 'Hall of Fame', 99, 'BOS'), ('Graig Nettles', 'Awards', 99, 'NYY'),
    ('Dave Parker', 'Awards', 99, 'PIT'), ('Rick Ferrell', 'Hall of Fame', 99, 'BOS'),
    ('Phil Rizzuto', 'Awards', 99, 'NYY'), ('Jonathan Broxton', 'Prime', 99, 'LAD'),
    ('Jeff Suppan', 'Awards', 99, 'STL'), ('Red Schoendienst', 'Signature', 98, 'STL'),
    ('Tony Oliva', 'Awards', 98, 'MIN'), ('Trevor Story', 'Milestone', 97, 'BOS'),
    ('Gary Carter', 'Awards', 96, 'NYM'), ('Matt Chapman', 'Awards', 96, 'SF'),
    ('Steve Finley', 'Awards', 95, 'SD'), ('Iván Rodríguez', 'Awards', 95, 'TEX'),
    ('Andy Pettitte', 'Standout', 94, 'NYY'), ('Adam Jones', 'Awards', 94, 'BAL'),
    ('Jake Arrieta', '2nd Half Heroes', 93, 'CHC'), ('Gil Hodges', 'Awards', 93, 'LAD'),
    ('Ryan Walker', 'Breakout', 92, 'SF'), ('Bobby Abreu', 'Standout', 92, 'PHI'),
    ('Tommy Edman', 'Awards', 91, 'STL'), ('Spencer Strider', 'Rookie', 91, 'ATL'),
    ('Brian Roberts', 'Standout', 90, 'BAL'), ('Mark McGwire', 'All-Star', 90, 'ATH'),
    ('Trevor Hoffman', 'Contributor', 89, 'SD'),
)
choice('Headliners Player Choice Pack', 'Choose 1 Diamond or better player item from Headliner Packs 1-33.',
       mixed(HEADLINER_PLAYERS), 'CPACK_HEADLINERS_PLAYER_ANY', saved='Any Headliners')
PALOOZA_WBC_BASE = (
    ('Shohei Ohtani', 87, 'LAD'), ('Aaron Judge', 87, 'NYY'), ('Manny Machado', 87, 'SD'),
    ('Edwin Díaz', 87, 'LAD'), ('Jarren Duran', 87, 'BOS'), ('Kenley Jansen', 87, 'DET'),
    ('Jazz Chisholm Jr.', 87, 'NYY'), ('Salvador Perez', 87, 'KC'),
)
ST_PATS = (
    ('Mike Trout', 90, 'LAA'), ('Adam Dunn', 89, 'CIN'), ('Kyle Finnegan', 89, 'DET'), ('Wade Boggs', 89, 'BOS'),
    ('James McCann', 87, 'ARI'), ('Whitey Ford', 87, 'NYY'), ("Ryan O'Hearn", 87, 'PIT'),
)
PALOOZA_RARES = (
    ('Larry Walker', 'Vintage', 94, 'COL'), ('Gary Sánchez', 'Vintage', 94, 'NYY'),
    ('Garrett Crochet', 'Vintage', 94, 'BOS'), ('Chase Utley', 'Vintage', 94, 'PHI'),
    ('David Ortiz', 'Mural', 93, 'BOS'), ('Bob Gibson', 'Mural', 93, 'STL'),
    ('José Bautista', 'Mural', 93, 'TOR'), ('Manny Machado', 'Mural', 93, 'SD'),
    ('Sammy Sosa', 'Cityscapes', 92, 'CHC'), ('Max Muncy', 'Cityscapes', 92, 'LAD'),
    ('Jacob Misiorowski', 'Cityscapes', 92, 'MIL'), ('Félix Bautista', 'Cityscapes', 92, 'BAL'),
    ('John Donaldson', 'The Negro Leagues', 91, ''), ('Josh Gibson', 'The Negro Leagues', 91, ''),
    ('Gunnar Henderson', 'Awards', 91, 'BAL'), ('Jacob deGrom', 'Awards', 91, 'NYM'),
    ('Cam Schlittler', 'Egg Hunt', 90, 'NYY'), ('Rafael Devers', 'Egg Hunt', 90, 'SF'),
    ('James Wood', 'Egg Hunt', 90, 'WAS'), ('Ray Durham', 'Egg Hunt', 90, 'CWS'),
    ('Bryan Reynolds', 'Egg Hunt', 90, 'PIT'), ('Austin Riley', 'Egg Hunt', 90, 'ATL'),
    ('Taylor Ward', 'New Threads', 90, 'BAL'), ('Tatsuya Imai', 'New Threads', 90, 'HOU'),
    ('Jorge Polanco', 'New Threads', 90, 'NYM'),
)
PALOOZA_WBC = (
    ('Eugenio Suárez', 89, 'CIN'), ('Bo-gyeong Moon', 89, ''), ('Harry Ford', 89, 'WAS'),
    ('Kensuke Kondoh', 89, ''), ('Andrés Muñoz', 89, 'SEA'), ('Roman Anthony', 89, 'BOS'),
    ('Carlos Santana', 89, ''), ('Junior Caminero', 89, 'TB'),
)
DRAFT_CARDS = (
    ('Vahn Lackey', 98, 'MIN'), ('Jackson Flora', 98, 'SF'),
    ('Derek Curiel', 98, 'PIT'), ('Zion Rose', 98, 'KC'),
)
DERBY_CARDS = (
    ('Jordan Walker', 99, 'STL'), ('Kyle Schwarber', 98, 'PHI'), ('Junior Caminero', 97, 'TB'),
    ('Willson Contreras', 97, 'BOS'), ('Bryce Harper', 96, 'PHI'), ('Munetaka Murakami', 96, 'CWS'),
    ('Jac Caglianone', 96, 'KC'), ('Ben Rice', 96, 'NYY'),
)
ALL_STAR_DELUXE = (
    ('Chris Sale', 97, 'ATL'), ('James Wood', 97, 'WAS'), ('Kevin McGonigle', 97, 'DET'),
    ('Adley Rutschman', 97, 'BAL'), ('Chase Burns', 96, 'CIN'), ('Max Muncy', 96, 'LAD'),
    ('Corbin Carroll', 96, 'ARI'), ('Vladimir Guerrero Jr.', 96, 'TOR'), ('Louis Varland', 96, 'TOR'),
    ('Brandon Marsh', 95, 'PHI'), ('Luis Arraez', 95, 'SF'), ('Pete Crow-Armstrong', 95, 'CHC'),
    ('Drew Rasmussen', 95, 'TB'), ('Riley Greene', 95, 'DET'), ('Max Meyer', 95, 'MIA'),
)
WBC_UNIFORM_KITS = (
    ('Australia', 'AUS', 205, 1054), ('Brasil', 'BRZ', 206, 1056), ('Canada', 'CAN', 210, 1064),
    ('Chinese Taipei', 'TAI', 204, 1040), ('Colombia', 'CMB', 211, 1066), ('Cuba', 'CUB', 200, 1042),
    ('Czechia', 'CZR', 207, 1048), ('Dominican Republic', 'DR', 215, 1074),
    ('Great Britain', 'GBR', 212, 1058), ('Israel', 'ISR', 216, 1076), ('Italy', 'ITA', 201, 1046),
    ('Japan', 'JPN', 208, 1050), ('Korea', 'KOR', 209, 1052), ('Mexico', 'MEX', 213, 1062),
    ('Netherlands', 'NED', 202, 1044), ('Nicaragua', 'NIC', 217, 1078), ('Panama', 'PAN', 203, 1068),
    ('Puerto Rico', 'PR', 218, 1070), ('USA', 'USA', 214, 1060), ('Venezuela', 'VNZ', 219, 1072),
)
# Each drop's pack: two Spotlight players, then three of Topps Now. Each month's last one: ten Spotlight players.
SPOTLIGHT = {
    'April': (
        (('Emerson Hancock', 'Chase DeLauter'), ('Justin Crawford', 'Owen Caissie', 'Dominic Smith')),
        (('Sal Stewart', 'Sandy Alcantara'), ('Daniel Susac', 'Michael Soroka', 'Miguel Vargas')),
        (('Angel Martinez', 'Willson Contreras'), ('Ronny Mauricio', 'Jeffrey Springs', 'Jakob Marsee')),
        (('Kenley Jansen', 'Jeremiah Jackson'), ('Noah Schultz', 'Ryan Ward', 'Trent Grisham')),
        (('Ildemaro Vargas', 'Chase Dollander', 'Matt Olson', 'Xavier Edwards', 'Jordan Walker', 'Andy Pages',
          'Louis Varland', 'Moisés Ballesteros', 'Bryce Elder', 'Liam Hicks'), ()),
    ),
    'May': (
        (('Sean Burke', 'Christian Walker'), ('Jake Bennett', 'Nathan Church', 'Brady House')),
        (('Travis Bazzana', 'Tyler Glasnow'), ('Walbert Ureña', 'Bryce Eldridge', 'Ryan Waldschmidt')),
        (('Aaron Ashby', 'Daylen Lile'), ('Yohendrick Pinango', 'Henry Bolte', 'Rodolfo Durán')),
        (('Colton Cowser', 'Kyle Harrison'), ('Reid Detmers', 'Bryan Torres', 'Heriberto Hernández')),
        (('Pete Alonso', 'Cade Smith', 'Byron Buxton', 'Davis Martin', 'Jarren Duran', 'Konnor Griffin',
          'Paul Goldschmidt', 'Keibert Ruiz', 'JJ Bleday', 'JoJo Romero'), ()),
    ),
    'June': (
        (('Isaac Paredes', 'Jackson Chourio'), ('Chad Dallas', 'Edwin Arroyo', 'Victor Bericoto')),
        (('Blaze Jordan', 'Bryce Eldridge'), ('Pedro Ramirez', 'Collin Price', 'Chase Petty')),
        (('Dustin May', 'Colt Keith'), ('Dalton Rushing', 'Justin Dean', 'Kyle Bradish')),
        (('Ranger Suarez', 'Seiya Suzuki', 'Jeremy Peña', 'Jacob Latz', 'Tyler Soderstrom', 'Foster Griffin',
          'Walker Buehler', 'Jake McCarthy', 'Sam Antonacci', 'Mauricio Dubón'), ()),
    ),
    'July': (
        (('Eury Pérez', 'Garrett Mitchell'), ('Gabriel Hughes', 'Taj Bradley', 'Cameron Cauley')),
        (('Nolan McLean', 'Andrés Chaparro'), ('Jim Jarvis', 'Lucas Spence', 'Tyler Tolbert')),
        (('Gavin Williams', 'Esteury Ruiz'), ('Eduardo Valencia', 'Heliot Ramos', 'Petey Halpin')),
        (('Jackson Merrill', 'Heriberto Hernández', 'Ezequiel Duran', 'Peter Lambert', 'Nick Gonzales',
          'Steven Kwan', 'Jordan Hicks', 'Mason Montgomery', 'Joey Ortiz', 'Jared Jones'), ()),
    ),
    'August': (
        (('Ryan Weathers', 'Alec Burleson'), ('Hagen Smith', 'Mitch Bratt', 'Derek Hill')),
        (('Ben Joyce', 'Jeff McNeil'), ('Sterlin Thompson', 'Noah Cameron', 'Brett Callahan')),
        (('Jacob deGrom', 'Randy Arozarena'), ('Héctor Rodríguez', 'Jake Rogers', 'Willy Adames')),
        (('Josh Bell', 'Kodai Senga', 'Alejandro Kirk', 'Bryson Stott', 'Cade Cavalli', 'Henry Bolte',
          'Martín Pérez', 'Ryan Johnson', 'Javier Sanoja', 'Coby Mayo'), ()),
    ),
    'September': (
        (('Bryan Woo', 'Thomas Saggese'), ('Cooper Hjerpe', 'Nick Morabito', 'Yohandy Morales')),
        (('Victor Mesa Jr.', 'Brett Bateman'), ('John Peck', 'Lawrence Butler', 'Emmanuel Rodriguez')),
        (('Cole Carrigg', 'Andrew Alvarez'), ('Mark Vientos', 'Cole Ragans', 'Jackson Holliday')),
        (('Dominic Canzone', 'Eugenio Suárez', 'Spencer Torkelson', 'Reid Detmers', 'Jakob Marsee',
          'Vinnie Pasquantino', 'Nate Lavender', 'Brandyn Garcia', 'Trevor Rogers', 'Rafael Flores'), ()),
    ),
}


# ---- the others, by program ------------------------------------------------------------------------------------------
def spotlight():
    """A pack a week, all of a month's players as SPOTLIGHT has them, and the month's Topps Now players to pick from."""
    for month, drops in SPOTLIGHT.items():
        short = {'April': 'APR', 'August': 'AUG', 'September': 'SEPT'}.get(month, month.upper())
        cards = [players('Spotlight', best) + players('Topps Now', others) for best, others in drops]
        for week, drawn in enumerate(cards, 1):
            last = week == len(cards)
            named(f'{month} Spotlight Monthly Pack' if last else f'{month} Spotlight Week {week} Pack',
                  f'Contains 1 player item of {month} Spotlight Drop {week}.', f'PACK_SPOTLIGHT_{short}_{week:02}',
                  saved='June Spotlight Drop 4 Pack' if last and month == 'June' else '', draws=drawn, no_sell=False)
        named(f'{month} Spotlight Player Pack', 'Contains 1 Diamond Spotlight Series player item.',
              f'PACK_SPOTLIGHT_{month.upper() if month == "April" else short}_ANY', no_sell=False,
              saved='April Spotlight Pack' if month == 'April' else '',
              draws=tuple(entry for drawn, (best, _) in zip(cards, drops) for entry in drawn[:len(best)]))
        if month != 'April':
            choice(f'{month} Topps Now Choice Pack', f'Choose 1 Topps Now Series player item from {month}.',
                   [entry for drawn, (best, _) in zip(cards, drops) for entry in drawn[len(best):]],
                   f'CPACK_TOPPSNOW_{month.upper()}', no_sell=False)


spotlight()
WBC_UNIFORMS = named(
    'Special Edition - No Sell WBC Uniform Choice Pack',
    'Choose 2 of 20 Home and 2 of 20 Road WBC Uniforms. Items cannot be sold.', 'CPACK_WBC_UNIFORMS',
    saved='WBC Uniforms Choice',
    rounds=tuple((2, tuple(uniform(f'{nation} WBC {side} Uniform', f'UNI_WBC_{stem}_{suffix}', club, home_kit + away)
                           for nation, stem, club, home_kit in WBC_UNIFORM_KITS))
                 for away, (side, suffix) in enumerate((('Home', 'HOME'), ('Road', 'AWAY')))))
named('World Baseball Classic Gold Player Pack', 'Contains 1 Gold World Baseball Classic player.', 'PACK_WBC_GOLD',
      series=WBC_SERIES, band=(80, 84))
choice('WBC Choice Pack', 'Choose 1 of 8 Diamond World Baseball Classic series player items.',
       clubbed(WBC_SERIES, PALOOZA_WBC_BASE), 'CPACK_WBC_PLAYERS', saved='World Baseball Classic Players',
       no_sell=False)
choice('Legend Choice Pack', 'Choose 1 of 3 Diamond player items.', mixed((
    ('Chipper Jones', 'Last Ride', 87, 'ATL'), ('Ken Griffey Jr.', 'All-Star', 87, 'SEA'),
    ('Roy Halladay', '2nd Half Heroes', 87, 'TOR'))), 'CPACK_LEGEND_DIAMOND', saved='Legend', no_sell=False)
named('Double Up Pack', "Contains 2 of The Show Pack's players.", 'PACK_STPATRICKSDAY_SHOWPACK', contents=(SHOW,) * 2)
tiered("St. Patrick's Day Choice Pack",
       'Choose 1 Diamond player item from one of three tiers: Special Insert (90 OVR) Rare (89 OVR) and Base (87 OVR).',
       'CPACK_STPATRICKSDAY', (10, clubbed("St. Patrick's Day", ST_PATS[:1])),
       (3, clubbed("St. Patrick's Day", ST_PATS[1:4])), (1, clubbed("St. Patrick's Day", ST_PATS[4:])),
       saved="St. Patrick's Day")
choice('No-Sell Spring Breakout Choice Pack', 'Choose 1 Diamond Spring Breakout player item. Items cannot be sold.',
       players('Spring Breakout', [(name, 88) for name in (
           'Charlie Condon', 'Eli Willits', 'Franklin Arias', 'JJ Wetherholt', 'Jamie Arnold', 'Jesús Made',
           'Kade Anderson', 'Lazaro Montes', 'Max Clark', 'Michael Arroyo', 'Rainiel Rodriguez', 'Ryan Sloan')]),
       'CPACK_SPRINGBREAKOUT')
PIPELINE_CHOICE = choice('Pipeline No-Sell Choice Pack',
                         'Choose 1 Red Diamond Pipeline player item. Items cannot be sold.',
                         players('Pipeline', (
                             'Bryce Rainer', 'Ethan Holliday', 'Ethan Salas', 'Josuar Gonzalez', 'Liam Doyle',
                             'Michael Arroyo', 'Mike Sirota', 'Ralphy Velazquez', 'Sebastian Walcott', 'Seth Hernandez',
                             'Carlos Lagrange', 'Gage Wood', 'Jhonny Level', 'Kayson Cunningham', 'Nate George')),
                         'CPACK_PIPELINE', saved='Pipeline No-Sell Choice Pack 1')
choice('MyLegacy Chase Boss', 'Contains 2026 All-Star Byron Buxton. Item cannot be sold.',
       (card('Byron Buxton', '2026 All-Star', 99),), 'PACK_REDEEM_BUXTON')
choice('MyLegacy Chase Boss - Pipeline', 'Contains Pipeline Leo De Vries. Item cannot be sold.',
       (card('Leo De Vries', 'Pipeline', 99),), 'PACK_REDEEM_DEVRIES')
named('Moonshot Pitcher Pack', 'Contains 10 Moonshot pitchers.', 'PACK_MOONSHOT_PITCHERS', contents=players(
    'Moonshot', ('Al Leiter', 'Albert Pujols', 'Anibal Sanchez', 'Felix Hernandez', 'Gregory Soto', 'Jered Weaver',
                 'Jonathan Broxton', 'Keith Foulke', 'Roy Campanella', 'Zack Britton')))
DERBY = clubbed('2026 Home Run Derby', DERBY_CARDS)
DERBY_CHOICE = tiered(
    '2026 Home Run Derby Choice Pack',
    'Choose 1 Red Diamond 2026 Home Run Derby player item from one of three rarity tiers.', 'CPACK_HRD2026',
    (10, DERBY[:2]), (3, DERBY[2:4]), (1, DERBY[4:]))
choice('2026 Rare Choice Pack', 'Choose 1 Red Diamond 2026 MLB Draft, 2026 Home Run Derby, or 2026 All-Star Game '
       'player item. Item cannot be sold.',
       (*DERBY[:2], card('Roch Cholowsky', '2026 Draft', 99, recorded_club='CWS',
                         catalogue_uuid='158592a56f3f10dd693007b33d8a4862'),
        *clubbed('2026 Draft', DRAFT_CARDS), *clubbed('2026 All-Star', ALL_STAR_DELUXE[:4])),
       'CPACK_RARE_DRAFT_HRD_ASG', saved='All-Star Game / Home Run Derby / Draft 26')
choice('Pack Palooza Choice Pack', 'Choose 1 Diamond player item from the Rare Round of previous Themed Promo content. '
       'Items cannot be sold.', mixed(PALOOZA_RARES) + clubbed(WBC_SERIES, PALOOZA_WBC), 'CPACK_PALOOZA')
choice('Weekend Classic Leaderboard Rewind Choice Pack (No-Sell)',
       'Choose 1 Diamond Weekend Classic Leaderboard Rewind player item. Item cannot be sold.', mixed((
           ('Bobby Witt Jr.', '2026 Topps Update Series Baseball', 99, 'KC'), ('Babe Ruth', 'Finest', 99, 'NYY'),
           ('Jimmy Rollins', 'Prime', 99, 'PHI'), ('Jacob Misiorowski', '2026 All-Star', 99, 'MIL'))),
       'CPACK_WC_REWIND', saved='Weekend Classic Leaderboard Rewind')
# The players and the bosses of the first nine Innings' XP Reward Paths, of which the pack gives one each.
PATH_PLAYERS = mixed((
    ('Gleyber Torres', WBC_SERIES, 88, 'DET'), ('Kyle Schwarber', WBC_SERIES, 89, 'PHI'),
    ('Yoshinobu Yamamoto', WBC_SERIES, 90, 'LAD'), ('Rick Ferrell', '2nd Half Heroes', 91, 'BOS'),
    ('Bobby Doerr', 'Standout', 92, 'BOS'), ('Carlos Delgado', '2nd Half Heroes', 93, 'TOR'),
    ('Corbin Burnes', 'Breakout', 94, 'MIL'), ('Mike Piazza', 'All-Star', 95, 'LAD'),
    ('Steve Carlton', 'All-Star', 96, 'PHI'), ('Drake Baldwin', '2026 All-Star', 97, 'ATL'),
    ('Aaron Judge', '2026 All-Star', 98, 'NYY'),
    ('Max Clark', 'Pipeline', 99, 'DET'), ('Keith Foulke', 'Finest', 99, 'BOS'),
    ('George Kell', 'Milestone', 99, 'DET'), ('Brian Dozier', 'Prime', 99, 'MIN'),
    ('CC Sabathia', 'Milestone', 99, 'NYY'), ('Mule Suttles', 'The Negro Leagues', 99, 'FA'),
    ('Jake Arrieta', 'Finest', 99, 'CHC'), ('Smokey Joe Williams', 'The Negro Leagues', 99, 'FA'),
    ('Willie Wells', 'The Negro Leagues', 99, 'FA')))
PATH_BOSSES = mixed((
    ('Munetaka Murakami', WBC_SERIES, 90, 'CWS'), ('Ronald Acuña Jr.', WBC_SERIES, 90, 'ATL'),
    ('Randy Johnson', '2nd Half Heroes', 92, 'ARI'), ('Babe Ruth', 'Contributor', 92, 'NYY'),
    ('Francisco Lindor', 'Awards', 95, 'NYM'), ('Juan Soto', 'All-Star', 95, 'NYY'),
    ('Roger Clemens', 'All-Star', 97, 'HOU'), ('Rafael Devers', 'Milestone', 97, 'BOS'),
    ('Shohei Ohtani', '2026 All-Star', 99, 'LAD'),
    ('Mike Trout', '2026 All-Star', 99, 'LAA'), ('Dustin Pedroia', 'Awards', 99, 'BOS'),
    ('Ken Singleton', 'Signature', 99, 'BAL'), ('David Wright', 'Awards', 99, 'NYM'),
    ('Manny Ramirez', 'Milestone', 99, 'BOS'), ('Roy Campanella', 'Hall of Fame', 99, 'LAD'),
    ('Ken Griffey Jr.', 'Finest', 99, 'SEA'), ('Chipper Jones', 'Signature', 99, 'ATL'),
    ('Ted Williams', 'Milestone', 99, 'BOS')))
PACK_RULES[economy.REWIND] = PackRule('Choose 1 player and 1 Boss from previous XP Reward Paths.',
                                      rounds=((1, PATH_PLAYERS), (1, PATH_BOSSES)))
product('Special Insert Pack', 'Contains 1 Topps Update Special Insert player.',
        series='2026 Topps Update Series Baseball', band=(0, 99))
# Those that earlier saves may hold under another number.
for before, now in (('Deluxe All-Star Game Pack', 'Deluxe 2026 All-Star Pack'), ('Premier', 'Premier Choice Pack'),
                    ('World Baseball Classic Pack', 'Deluxe World Baseball Classic Pack'),
                    ('Chocolate Bunny Premier Pack', 'Chocolate Bunny Choice Pack'),
                    ('Chocolate Eggs Premier Pack', 'Chocolate Eggs Choice Pack'),
                    ('Headliners Choice Pack', 'Headliners Player Choice Pack'),
                    ('Home Run Derby 2026', '2026 Home Run Derby Choice Pack')):
    before, now = local_id('pack', before), BY_NAME[now].value
    economy.PACKS[before], PACK_RULES[before] = economy.PACKS[now], PACK_RULES[now]


# ---- opening them ----------------------------------------------------------------------------------------------------
def option_data(dd, option, no_sell):
    return dict(item=resolve(dd, option.value) if option.kind == 'card' else option.value,
                kind=option.kind, no_sell=no_sell, quantity=1)


def drawn_options(dd, rule):
    """What a pack gives. One of a series gives the series' cards that are sold: the others are rewards."""
    if rule.contents:
        return rule.contents
    if rule.draws:
        return SystemRandom().sample(rule.draws, min(len(rule.draws), rule.count))
    if rule.chase and randbelow(25) == 0:
        return [rule.chase]
    low, high = rule.band
    fitting = [card for card in dd.cards.values() if low <= card.rank <= high
               and (rule.club is None or card.team == rule.club)]
    cards = [card for card in fitting if card.imported and rule.series in ('', card.imported['series'])]
    cards = ([card for card in cards if card.imported.get('is_sellable')] or cards
             or [card for card in fitting if rule.series != 'Live' or not card.imported])
    if not cards:
        raise economy.DDRequestError('No local cards are available for this pack.')
    return [Reward('catalogue', card.item) for card in SystemRandom().sample(cards, min(len(cards), rule.count))]


def pack_card_fields(dd, node, parent, grant_data, *, previous=False):
    """A card out of a pack, or (not `previous`) one on offer in a choice pack."""
    fields = dict(grant_data)
    reward_kind = fields.pop('kind')
    item_id = fields.pop('item')
    no_sell = fields.pop('no_sell')
    quantity = fields.pop('quantity')
    if reward_kind == 'pack':
        row = blank_pack(dd, node, parent, item_id, count=quantity if previous else 0, no_sell=no_sell)
        if previous:
            row.set('granted_pack_id', str(fields.pop('granted_pack_id')))
    elif previous:
        row = economy.profile_item(node, parent, economy.item_fields(dd, item_id), quantity, no_sell)
    else:
        row = economy.option_row(dd, node, parent, item_id, no_sell)
    for key, value in fields.items():
        row.set(key, str(value))
    row.set('pick_index', str(int(previous)))
    return row


def pack_route(dd, node, response, route, params):
    if route not in PACK_ROUTES or dd.state is None:
        return False
    identifier = str(params.get('item_draft_pack_id', params.get('item_id', params.get('id', 0))))
    owned = dd.state.get('packs', {}).get(identifier)
    previous = dd.state.get('dd_program_packs', {}).get(identifier)
    product_id = owned['product'] if owned else previous['product'] if previous else 0
    rule = PACK_RULES.get(product_id)
    if rule is None:
        return False
    state = deepcopy(dd.state)
    receipts = state.setdefault('dd_program_packs', {})
    receipt = receipts.get(identifier)
    if route in economy.PACK_OPEN:
        if rule.rounds:
            if owned:
                node(response, 'items', item_draft_pack_id=identifier)
                return True
            raise economy.DDRequestError('This pack is unavailable.')
        if receipt is None:
            no_sell = owned['no_sell']
            output = []
            for option in drawn_options(dd, rule):
                data = option_data(dd, option, no_sell)
                output.append(save_pick(dd, state, data))
            receipt = receipts[identifier] = dict(product=product_id, revealed=output)
            del state['packs'][identifier]
            dd.save(state)
        parent = node(response, 'items')
        for output in receipt['revealed']:
            pack_card_fields(dd, node, parent, output, previous=True)
        return True
    if not rule.rounds:
        raise economy.DDRequestError('This reward opens as a standard pack.')
    if receipt is None:
        if route != 'inventory.draft_pack_open':
            raise economy.DDRequestError('Open the choice pack before selecting items.')
        rounds = offered_rounds(dd, rule)
        if rule.rare_rounds:
            if randbelow(5) == 0:
                rounds = rule.rare_rounds
            else:
                limit = len(rule.rare_rounds[0][1])
                rounds = tuple((picks, choices[limit:]) for picks, choices in rounds)
        if rule.tiers:
            rounds = ((1, next(options for odds, options in rule.tiers if randbelow(odds) == 0)),)
        if rule.random_offer:
            rounds = tuple((picks, tuple(SystemRandom().sample(options, rule.random_offer)))
                           for picks, options in rounds)
        receipt = receipts[identifier] = dict(product=product_id, selected=[],
                                             rounds=[dict(picks=picks, options=[option_data(dd, opt, owned['no_sell'])
                                                                             for opt in options])
                                                     for picks, options in rounds])
        dd.save(state)
    if route == 'inventory.draft_pack_submit_picks':
        submit_pick(dd, state, identifier, receipt, params)
    index = len(receipt['selected'])
    complete = index == len(receipt['rounds'])
    current = receipt['rounds'][index] if not complete else None
    section = node(response, 'draft', round_current=min(index + 1, len(receipt['rounds'])),
                   round_total=len(receipt['rounds']), picks_total=current['picks'] if current else 0)
    picks = node(section, 'picks_current')
    prec = node(section, 'picks_previous')
    if current:
        for option in current['options']:
            pack_card_fields(dd, node, picks, option)
    for selection in receipt['selected']:
        for option in selection['grants']:
            pack_card_fields(dd, node, prec, option, previous=True)
    return True


def save_pick(dd, state, data):
    if data['kind'] == 'pack':
        identifier, count = grant(dd, state, pack(data['item']), no_sell=data['no_sell'])
        return dict(data, granted_pack_id=identifier, quantity=count)
    quantity = economy.give_item(state, data['item'], no_sell=data['no_sell'])
    quantity += int(data['item'] in dd.base_owned(state))
    return dict(data, quantity=quantity, is_new=int(quantity == 1))


def submit_pick(dd, state, identifier, receipt, params):
    round_index = int(params.get('current_round', -1))
    rounds = receipt['rounds']
    selected = receipt['selected']
    picks = sorted(int(value) for value in str(params.get('item_pick_ids', '')).removesuffix(',').split(','))
    if 0 <= round_index < len(selected):
        if picks == selected[round_index]['items']:
            return
        raise economy.DDRequestError('This choice round was already submitted.')
    if round_index != len(selected) or round_index >= len(rounds):
        raise economy.DDRequestError('Select items for the current choice round.')
    current = rounds[round_index]
    options = {option['item']: option for option in current['options']}
    if len(picks) != current['picks'] or len(set(picks)) != len(picks) or any(pick not in options for pick in picks):
        raise economy.DDRequestError('Select the required number of offered items.')
    selected.append(dict(items=picks, grants=[save_pick(dd, state, options[pick]) for pick in picks]))
    if len(selected) == len(rounds):
        del state['packs'][identifier]
    dd.save(state)


def decorate_packs(response, route, state):
    if route not in economy.PACK_LIST or state is None:
        return
    for row in response.findall('items/item'):
        owned = state.get('packs', {}).get(row.get('id'))
        rule = PACK_RULES.get(owned['product']) if owned else None
        if rule:
            row.set('description', rule.description)
