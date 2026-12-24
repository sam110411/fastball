"""The game's own eleven Showdowns: titles, pictures, bosses, entry fees, prize cards and Stubs.

Those, and the number of steps, are the live game's, as recorded by ShowZone and theshow.com. Its goals are published
for Jacob deGrom only (marked SDS); the other Milestone Showdowns copy them. All other goals, outs and bonus runs, the
nine draft rounds and most of the draft pools are ours: replace them when the real ones turn up.
"""

from dataclasses import dataclass

from dd_programs import HOME_RUN_DERBY, WBC, WBC_SERIES, card
from dd_programs_015 import DERBY_RAID


ROOKIE, VETERAN, ALL_STAR, HALL_OF_FAME = 4, 5, 6, 7        # the game's own numbers; 0 to 3 are easier
BOOST, MINI, FINAL = 1, 3, 4            # the node types the game draws


@dataclass(frozen=True)
class Battle:
    kind: int
    club: int                           # the opponent's lineup and ballpark
    runs: int
    outs: int
    stubs: int
    skill: int = VETERAN
    bonus: int = 0                      # runs a win carries to the final boss, on top of those scored
    boss: object = None                 # the pitcher's card
    prize: object = None                # a card for beating him
    name: str = ''                      # a boss who has no card

    @property
    def title(self):
        if self.kind == BOOST:
            return 'Player Boost'
        who = self.name or self.boss.value.name
        return f"{'Final' if self.kind == FINAL else 'Mini'} Boss {who}"


@dataclass(frozen=True)
class Raid:
    id: int
    name: str
    header: str
    description: str
    cover: str
    battles: tuple[Battle, ...]
    pool: tuple = ()                    # (series, clubs) the draft is made from; empty: every card
    fee: int = 100
    repeatable: bool = True
    retry: bool = False                 # a lost Mini Boss is played again instead of passed by
    credit: tuple = ()                  # (program, task) for beating the final boss

    def moment(self, index):
        return self.id + 1 + index


def boss(kind, club, name, series, rank, runs, outs, stubs, *, prize=False, **options):
    who = card(name, series, rank)
    return Battle(kind, club, runs, outs, stubs, boss=who, prize=who if prize else None, **options)


def milestone(identifier, name, rank, club, mini, clubs, cover, repeatable=True, runs=49):
    last = name.split()[-1]
    return Raid(identifier, name, f'Face Off Against Final Boss {last}',
                f'Defeat {name} in the Final Showdown to earn Milestone Series {name}!', cover, (
        boss(MINI, mini[2], name, mini[0], mini[1], 4, 15, 100, skill=ALL_STAR, bonus=30),   # SDS: 34 in all
        # SDS for deGrom: 49, so 15 to score after the 34. For Nola a player's post says 7 to score.
        boss(FINAL, club, name, 'Milestone', rank, runs, 27, 150, skill=HALL_OF_FAME, prize=True),
    ), pool=((), clubs), repeatable=repeatable)


def ladder(series, rows, stubs):
    """Mini Bosses of a longer Showdown, each asking for a little more."""
    return tuple(boss(MINI, club, name, series, rank, 2 + index // 2, 6 + index // 2, stubs, bonus=2)
                 for index, (name, rank, club) in enumerate(rows))


def prizes(*rows, final):
    """Bosses who are the prize themselves."""
    minis = tuple(boss(MINI, club, name, series, rank, 2 + index // 2, 6 + index // 2, 50, bonus=2, prize=True)
                  for index, (name, series, rank, club) in enumerate(rows))
    name, series, rank, club = final
    return (*minis, boss(FINAL, club, name, series, rank, 20, 25, 150, skill=ALL_STAR, prize=True))


ALL_STARS = (('2026 All-Star',), ())
RAIDS = (
    milestone(29700, 'Aaron Nola', 99, 18, (WBC_SERIES, 85, 18), (18,), 'SHOWDOWN_NOLA', repeatable=False,
              runs=41),
    Raid(DERBY_RAID, '2026 Home Run Derby', 'Face Off Against Final Boss Ramone',
         'Defeat Ramone Russell in the Final Showdown to earn progress in the 2026 Home Run Derby program!',
         'SHOWDOWN_HRD', (
             Battle(MINI, 24, 4, 10, 100, bonus=10, name='Home Run Derby'),
             Battle(FINAL, 28, 20, 25, 200, name='Ramone Russell'),
         ), pool=ALL_STARS, credit=(HOME_RUN_DERBY, 'derby-final')),
    Raid(29720, '2026 All-Star Game', 'Face Off Against Final Boss Sánchez',
         'Face off against 2026 All-Star Game pitchers and defeat Phillies All-Star Cristopher Sánchez in the Final '
         'Showdown!', 'SHOWDOWN_ASG', (
             *ladder('2026 All-Star', (('Justin Verlander', 97, 7), ('Mason Miller', 97, 28), ('Dylan Cease', 98, 4),
                                       ('Yoshinobu Yamamoto', 98, 27), ('Cam Schlittler', 98, 2),
                                       ('Jacob Misiorowski', 99, 22)), 100),
             boss(FINAL, 18, 'Cristopher Sánchez', '2026 All-Star', 97, 25, 25, 200, skill=ALL_STAR),
         ), pool=ALL_STARS),
    milestone(29740, 'Sonny Gray', 96, 1, ('New Threads', 88, 1), (1,), 'SHOWDOWN_SONNY_GRAY', repeatable=False),
    milestone(29760, 'Max Scherzer', 96, 4, ('Contributor', 83, 19), (4, 19), 'SHOWDOWN_SCHERZER'),
    milestone(29780, 'Jacob deGrom', 95, 14, ('Awards', 91, 17), (17, 14), 'SHOWDOWN_DEGROM'),       # SDS draft pool
    Raid(29800, 'Astros No-Hitter', 'Astros No-Hitter',
         'Face off against the pitchers of the Astros No-Hitter to earn their Spotlight Series cards!',
         'SHOWDOWN_ASTROS', (
             boss(MINI, 10, 'Alimber Santa', 'Spotlight', 93, 3, 9, 75, bonus=6, prize=True),
             boss(MINI, 10, 'Steven Okert', 'Spotlight', 93, 3, 9, 75, bonus=6, prize=True),
             boss(FINAL, 10, 'Tatsuya Imai', 'Spotlight', 94, 20, 25, 150, skill=ALL_STAR, prize=True),
         ), repeatable=False),
    milestone(29820, 'Kevin Gausman', 93, 4, ('Live', 78, 20), (4,), 'SHOWDOWN_GAUSMAN'),
    Raid(29840, 'Jackie Robinson Day', 'Jackie Robinson Day',
         'Face off and earn 5 new The Negro Leagues and Awards series player items that can be collected in the '
         'Jackie Robinson Day Collection.', 'SHOWDOWN_JRD', (
             Battle(BOOST, 27, 1, 6, 50),
             *prizes(('Luis Gil', 'Awards', 88, 2), ('Andy Cooper', 'The Negro Leagues', 88, 7),
                     ('Bill Foster', 'The Negro Leagues', 89, 20), ('José Méndez', 'The Negro Leagues', 89, 8),
                     final=('Bullet Rogan', 'The Negro Leagues', 90, 8)),
         ), pool=(('The Negro Leagues', 'Awards'), ())),
    Raid(29860, 'World Baseball Classic', 'Face Off Against Final Boss Uribe',
         'Face off against World Baseball Classic Series pitchers, including Final Boss Abner Uribe, to earn their '
         'cards!', 'SHOWDOWN_WBC', (
             Battle(BOOST, 16, 1, 6, 50),
             *prizes(('Mason Miller', WBC_SERIES, 82, 28), ('Paul Skenes', WBC_SERIES, 83, 23),
                     ('Fernando Cruz', WBC_SERIES, 84, 2), ('Livan Moinelo', WBC_SERIES, 85, 16),
                     final=('Abner Uribe', WBC_SERIES, 86, 22)),
         ), pool=((WBC_SERIES,), ()), retry=True, credit=(WBC, 'showdown')),
    Raid(26501, 'Starter', 'Face Off Against Final Boss Hernández',
         'Welcome to Showdown mode! Learn the basics, draft a squad, play challenges, and earn Squad Upgrades. Defeat '
         'Mariners pitcher Felix Hernandez in the Final Showdown!', 'SHOWDOWN_STARTER', (
             Battle(BOOST, 13, 1, 6, 100, skill=ROOKIE, bonus=3),
             boss(FINAL, 13, 'Felix Hernandez', 'Rookie', 82, 8, 18, 200, skill=ROOKIE),
         ), fee=0),
)
BY_ID = {str(raid.id): raid for raid in RAIDS}
BY_MOMENT = {str(raid.moment(index)): (raid, index) for raid in RAIDS for index in range(len(raid.battles))}
