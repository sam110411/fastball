"""Storylines: The Negro Leagues, Season 4: its ten players, seven levels for each, and the clubs and parks in them.

SDS's are the players with their cards and pictures, the films, what each storyline pays (NGL_REWARDS_*), the names and
goals of the first four players' levels, and every number. A level's number is what the announcers call the Moment ID
(PXP.KEY): their lines for it tell the clubs, the score, the inning, who is on base and who pitches. The title itself
stages sixteen of the levels by that number (main+0xb4b4c), Jackie Robinson's bunt and the balls at the wall among them.
The levels here follow both. Ours are the names and goals of the other six players' levels, two names of Willard Brown's
aside (their subjects follow SDS's pictures, NGL_EPISODE_*), what the lines leave open, every level's text, which of the
seven pays which reward, and how many Stubs and how much XP.
"""

from dataclasses import dataclass

from dd_conquest_catalog import bat, choice, icon, item
from dd_cosmetics import NEGRO_LEAGUES
from dd_rewards import card, stubs, uniform, xp

GROUP = 10064               # the title opens the page after a level for this number only
SERIES = 'The Negro Leagues'
COMISKEY, FORBES, MUEHLEBACH, SOUTH_SIDE, BUSH, HILLDALE, GREENLEE, RICKWOOD, RUPPERT, MACK, TERRAPIN = range(72, 83)
SPORTSMANS, POLO_GROUNDS, GRIFFITH = range(57, 60)      # the title's numbers of the parks


@dataclass(frozen=True)
class Club:
    """`players`: who of the card list played for it, the first pitcher as the one who starts, and where, if not where
    his card says ("Cool Papa Bell:CF")."""
    team: int               # the title's number of the team,
    home: int               # and of its uniforms (UNIFORMS/MLBUNIS.JSON)
    away: int
    city: str
    name: str
    abbreviation: str
    players: str
    majors: bool = False

    @property
    def logo(self):
        """The club on the scoreboard: a major league one by its own number, those of the Negro Leagues by their place
        in LOGOS. 110 is the league's own mark, for clubs that the title has no logo of."""
        return self.team if 0 < self.team < 30 else 95 + LOGOS.index(self.team) if self.team in LOGOS else 110


# Whose logos the title's numbers from 95 on are, as LOGO1.TEX names them (hdc, cag, kcm, ant, bbs, nwt, bbb, hsg, pbc,
# nwe, inc, ds, sls, nyc, bal). The fifth is the Birmingham Barnstormers', who have the Black Barons' number, 174.
LOGOS = (172, 170, 173, 171, None, 175, 174, 176, 179, 180, 178, 182, 181, 183, 184)


CAG = Club(170, 1020, 1021, 'Chicago', 'American Giants', 'CAG',
           'Pete Hill, Pop Lloyd, Willie Wells, Mule Suttles, Turkey Stearnes, Bill Foster')
KAN = Club(171, 1030, 1031, 'Kansas City', 'All Nations', 'KAN', 'John Donaldson, José Méndez')
HIL = Club(172, 1028, 1029, 'Hilldale', 'Club', 'HIL',
           'Judy Johnson, Biz Mackey, Pop Lloyd, Oscar Charleston, Rap Dixon')
KCM = Club(173, 1024, 1025, 'Kansas City', 'Monarchs', 'KCM',
           'Willard Brown, Jackie Robinson, Hank Thompson, Bullet Rogan, Satchel Paige, Andy Cooper, José Méndez')
BIR = Club(174, 1128, 1132, 'Birmingham', 'Black Barons', 'BIR', 'Mule Suttles, Willie Mays, Satchel Paige')
HOM = Club(176, 1098, 1101, 'Homestead', 'Grays', 'HOM',
           'Smokey Joe Williams, Josh Gibson, Buck Leonard, Cool Papa Bell:CF, Oscar Charleston:LF, Judy Johnson')
IND = Club(178, 1112, 1111, 'Indianapolis', 'Clowns', 'IND', 'Henry Aaron, Toni Stone, Peanut Johnson')
PIT = Club(179, 1117, 1116, 'Pittsburgh', 'Crawfords', 'PIT', 'Satchel Paige, Josh Gibson, Cool Papa Bell:CF, '
           'Oscar Charleston:1B, Judy Johnson, Rap Dixon, Leroy Matlock')
NWK = Club(180, 1124, 1125, 'Newark', 'Eagles', 'NWK',
           'Leon Day, Ray Dandridge, Willie Wells, Mule Suttles, Monte Irvin, Larry Doby, Biz Mackey')
STL = Club(181, 1141, 1140, 'St. Louis', 'Stars', 'STL',
           'Leroy Matlock, Willie Wells, Mule Suttles, Cool Papa Bell:CF, Ted Radcliffe:C')
DET = Club(182, 1134, 1135, 'Detroit', 'Stars', 'DET', 'Turkey Stearnes, Pete Hill, Ray Dandridge, Andy Cooper')
BAL = Club(184, 1144, 1146, 'Baltimore', 'Elite Giants', 'BAL', 'Roy Campanella, Biz Mackey')
NEW_YORK = Club(185, 1149, 1148, 'New York', 'Giants', 'NYG', '', majors=True)          # 1923
BROWNS = Club(0, 704, 705, 'St. Louis', 'Browns', 'SLB', 'Willard Brown, Hank Thompson', majors=True)
RED_SOX_1908 = Club(1, 14, 19, 'Boston', 'Red Sox', 'BOS', '', majors=True)
RED_SOX_1940 = Club(1, 702, 703, 'Boston', 'Red Sox', 'BOS', 'Ted Williams, Bobby Doerr', majors=True)
TIGERS_1905 = Club(7, 670, 671, 'Detroit', 'Tigers', 'DET', '', majors=True)
TIGERS_1946 = Club(7, 630, 631, 'Detroit', 'Tigers', 'DET', 'Hal Newhouser, Hank Greenberg, George Kell', majors=True)
DODGERS = Club(27, 272, 460, 'Brooklyn', 'Dodgers', 'BKN',
               'Jackie Robinson, Roy Campanella, Duke Snider, Gil Hodges', majors=True)
GIANTS = Club(29, 666, 667, 'New York', 'Giants', 'NYG', 'Willie Mays, Monte Irvin, Hank Thompson', majors=True)


@dataclass(frozen=True)
class Level:
    """`goals`: how many of what, by the title's own names, and after "no" what loses the level at once."""
    name: str
    goals: str
    club: Club
    rival: Club
    park: int
    text: str
    on: str = ''                # the bases taken when it begins, "12", or by whom, "3 Leon Day:DH, 2 Ray Dandridge"
    inning: int = 1
    outs: int = 0
    score: tuple = (0, 0)       # of the player's club and of the other one
    road: bool = False          # the player's club is the visiting one
    night: bool = False
    spot: int | None = None     # where he plays, if not where his card says (0: he pitches, 9: he only bats)
    beside: str = ''            # who else has to be in his team, as in Club.players,
    against: str = ''           # and in the other one: a pitcher starts, a hitter leads off
    pitch: str = ''             # the only pitch that he throws

    @property
    def wins(self):
        words = self.goals.partition(' no ')[0].split()
        return tuple((stat, int(count)) for count, stat in zip(words[::2], words[1::2]))

    @property
    def limits(self):
        return tuple((stat, 1) for stat in self.goals.partition(' no ')[2].split())

    @property
    def role(self):
        stats = {stat for stat, _ in self.wins}
        return ('field' if stats & {'ASSISTS', 'PUTOUT'} else 'pitch' if stats & {'IP', 'K', 'WIN'} else
                'run' if 'SB' in stats else 'bat')

    @property
    def pitches(self):
        return self.role == 'pitch' or self.spot == 0

    @property
    def top(self):
        """Whether it begins in the first half of the inning: his club bats and is the visiting one, or neither."""
        return (self.role in ('bat', 'run')) == self.road

    @property
    def runners(self):
        """{base: his name or ''}, first base first."""
        return dict(sorted((int(base), name) for part in self.on.split(', ')
                           for bases, _, name in [part.partition(' ')] for base in bases))


@dataclass(frozen=True)
class Storyline:
    id: int
    first: int                  # the number of its first level
    player: str                 # as the card list has him
    rank: int                   # of the card that he gives
    title: str
    art: str                    # NGL_BACKGROUND_<art> and so on
    episodes: str               # NGL_EPISODE_<episodes>_01
    film: str                   # the four films: UI/MOVIES/STORYLINE/<film>1.BIK
    text: str
    levels: tuple
    films: tuple                # the levels that begin with the first three; the fourth is the end
    prizes: tuple               # what each level pays
    rewards: str = ''           # NGL_REWARDS_<rewards>, if not as `art`

    @property
    def card(self):
        return card(self.player, SERIES, self.rank)

    def mission(self, number):
        return self.first + number - 1


def kit(number):
    club, picture, name = NEGRO_LEAGUES[number]
    return uniform(name, picture, club, number)


def park(name, stem):
    return item(f'NLB {name}', 1, f'STADIUM_{stem}_NLB', title=f'NLB {name}')


XP, STUBS = xp(1500), stubs(500)
UNIFORM_CHOICE = choice(        # of those that no level pays
    'The Negro Leagues Uniform Choice Pack', 'Choose 1 uniform item.', map(kit, (
        1034, 1039, 1090, 1095, 1102, 1103, 1104, 1108, 1109, 1113, 1120, 1121, 1122, 1123, 1133, 1138, 1147)),
    'CPACK_NLB_UNIFORMS')


def prizes(*items):
    """The seven of a storyline: its five items, and between them XP and Stubs."""
    return items[0], XP, *items[1:3], STUBS, *items[3:]


CAMPANELLA = Storyline(
    10311, 12367, 'Roy Campanella', 85, 'Roy Campanella', 'ROY_CAMPANELLA', 'ROY_CAMPANELLA', 'RCAMPY_0',
    'He learned to catch in Baltimore and won three MVP awards in Brooklyn.', (
        Level('Campy', '1 ASSISTS', BAL, HOM, TERRAPIN,
              'He is fifteen when he first catches for pay, and nobody steals on that arm.', on='1'),
        Level('Teenage Phenom', '2 H', BAL, NWK, TERRAPIN,
              'At sixteen he leaves school for the Elite Giants. Leon Day pitches for Newark.', against='Leon Day'),
        Level('Elite', '1 H 1 XBH 2 RBI', BAL, HOM, GRIFFITH, 'Biz Mackey, the best catcher of his day, teaches him.',
              on='12', inning=4, outs=1, score=(2, 1), road=True),
        Level('All In The Tools', '1 ASSISTS', BAL, KCM, TERRAPIN,
              'His arm is as good as his bat. Jackie Robinson tries a bunt.', inning=6, score=(3, 2),
              against='Jackie Robinson'),
        Level('Major Talent', '3 TB', DODGERS, GIANTS, POLO_GROUNDS, '1948: the Dodgers have found their catcher.',
              inning=2, score=(0, 1), road=True),
        Level('Hope, Justice, & Civil Rights', '1 XBH 3 RBI', DODGERS, GIANTS, POLO_GROUNDS,
              'Beside Jackie Robinson he is the Most Valuable Player three times.', on='123', outs=1, score=(2, 0),
              road=True),
        Level('Giving Back', '4 TB', BAL, PIT, TERRAPIN,
              'A car crash ends his career. From his wheelchair he teaches young catchers.', on='23', outs=1)),
    (1, 4, 5), prizes(icon('Baltimore Elite Giants Icon', 'NLB_GIANTS'), kit(1145), kit(2249), UNIFORM_CHOICE,
                      park('Terrapin Park', 'TERRAPIN_PARK')))
SUTTLES = Storyline(
    10312, 12374, 'Mule Suttles', 85, 'George "Mule" Suttles', 'GEORGE_SUTTLES', 'MULE_SUTTLES', 'MSUTTLES_0',
    'From the coal mines of Alabama, one of the longest hitters there ever was.', (
        Level('Load The Wagon', '2 H', BIR, KCM, RICKWOOD, 'He leaves the coal mines for the Birmingham Black Barons.',
              on='12', outs=1),
        Level('Suttles Not Sellers', '2 H 1 XBH', BIR, CAG, RICKWOOD, 'He makes sure that the crowd knows his name.',
              on='123'),
        Level('Brilliant Black Baron', '1 PUTOUT', BIR, DET, RICKWOOD,
              'He has a glove, too. This one is on its way over the wall in left.', spot=6),
        Level('Kick, Mule! Kick!', '1 HR', STL, KCM, MUEHLEBACH, 'The crowd calls, and the Mule kicks.', outs=2,
              road=True),
        Level('The Great Newark Eagles', '2 XBH', NWK, HOM, RUPPERT, 'He makes Newark one of the best clubs there is.',
              on='12'),
        Level('Dynamite', '3 RBI', NWK, PIT, RUPPERT, 'Four men, a million dollars: Suttles, Seay, Wells, Dandridge.',
              on='3, 2 Ray Dandridge, 1 Willie Wells', score=(0, 1), against='Leroy Matlock'),
        Level('Baseball Immortality', '4 TB', NWK, BAL, RUPPERT, 'He enters the Hall of Fame in 2006.')),
    (1, 4, 5), prizes(icon('Newark Eagles Icon', 'NLB_EAGLES'), kit(1137), kit(1139), kit(1038),
                      park('Rickwood Field', 'RICKWOOD_FIELD')))
LLOYD = Storyline(
    10313, 12381, 'Pop Lloyd', 85, 'John Henry "Pop" Lloyd', 'JOHN_LLOYD', 'POP_LLOYD', 'PLLOYD_0',
    'The finest shortstop of his time, and to some the finest player.', (
        Level('Cuchara', '1 ASSISTS', CAG, KAN, SOUTH_SIDE, 'Cuba calls him the Spoon: he scoops up everything.'),
        Level('Superstar', '1 RBI', HIL, BAL, HILLDALE, 'Every club wants him, and he plays where the money is.',
              on='123', inning=9, outs=1, score=(3, 3)),
        Level('Outsmarted', '2 H 1 XBH', CAG, TIGERS_1905, SOUTH_SIDE,
              'Ty Cobb slides in spikes high. Lloyd wears iron shin guards under his socks.', on='2', outs=1),
        Level('The Very Best', '1 XBH', CAG, RED_SOX_1908, COMISKEY,
              'Asked for the greatest player ever, Babe Ruth is said to have named him. Here Ruth still pitches.',
              on='1', outs=1, against='Babe Ruth:P'),
        Level('Rich Talent', '1 XBH 2 RBI', CAG, KAN, SOUTH_SIDE,
              'In 1914 Rube Foster brings him to the American Giants, and they win nearly everything.', on='23',
              inning=4, outs=1, score=(3, 1)),
        Level('Great Range, Soft Hands', '1 PUTOUT', HIL, DET, MACK, 'Honus Wagner is proud to be compared with him.',
              outs=2, road=True),
        Level('Bringing Wisdom', '4 TB', HIL, HOM, HILLDALE, 'In Atlantic City he looks after the Little League.',
              on='123')),
    (1, 3, 4), prizes(icon('Chicago American Giants Icon', 'NLB_CAG'), icon('All Nations Icon', 'NLB_ALLNATIONS'),
                      kit(1036), icon('Hilldale Athletic Club Icon', 'NLB_HILLDALE'),
                      park('Mack Park', 'MACK_PARK')))
JOHNSON = Storyline(
    10315, 12395, 'Peanut Johnson', 85, 'Mamie "Peanut" Johnson', 'MAMIE_JOHNSON', 'MAMIE_JOHNSON', 'MJOHNSON_0',
    'The first woman to pitch in the Negro Leagues.', (
        Level('Can You Play?', '1 K no WALK HBP', IND, KCM, BUSH,
              "Turned away by the women's league, she gets her chance with the Indianapolis Clowns.", on='123',
              inning=4, outs=2, score=(3, 1)),
        Level('First Pitcher', '2 IP 1 K no RUNS WALK HBP', IND, BIR, RICKWOOD, '1953: a woman takes the mound.',
              road=True),
        Level('Lessons from Leroy', '1 IP no WALK RUNS HBP', IND, KCM, MUEHLEBACH,
              'Leroy "Satchel" Paige shows her how to throw his curveball. This inning she throws nothing else.',
              road=True, pitch='Curveball'),
        Level('Earned Their Respect', '2 TB', IND, DET, BUSH, 'She can hit, too.', inning=3, score=(4, 0), spot=9),
        Level('Standout Player', '1 ASSISTS', IND, KCM, BUSH,
              'The bases are full, and the ball comes right back at her.', on='123', inning=5, outs=2, score=(2, 0),
              spot=0),
        Level('Great Arm', '2 IP 1 WIN no RUNS', IND, CAG, COMISKEY, 'Five foot three, with an arm for a long season.',
              on='12', inning=8, score=(6, 5), road=True),
        Level('Powerful Story', '1 IP no RUNS HITS HBP WALK', IND, KCM, BUSH,
              'She becomes a nurse, and tells young players what she was told she could not do.')),
    (1, 3, 5), prizes(icon('Indianapolis Clowns Icon', 'NLB_CLOWNS'), kit(1114), kit(1115),
                      park('Comiskey Park', 'COMISKEY_PARK'), park('Bush Stadium', 'BUSH_STADIUM')))
WILLIAMS = Storyline(
    10317, 12409, 'Smokey Joe Williams', 88, '"Smokey" Joe Williams', 'J_WILLIAMS', 'J_WILLIAMS', 'JWILLIAMS_0',
    'Six foot five from Seguin, Texas, with a fastball for the ages.', (
        Level('Cyclone', '2 K', CAG, KCM, SOUTH_SIDE, 'That is his other name, and the hitters know why.'),
        Level('Two Catchers', '1 IP 1 K no RUNS', CAG, KAN, SOUTH_SIDE,
              'His fastball is so hard on the hands that a second catcher waits for his turn.', inning=9, score=(4, 2)),
        Level('A Sure Thirty', '1 IP no RUNS', CAG, NEW_YORK, POLO_GROUNDS,
              'He beats major league clubs, too. Ty Cobb would count on him for thirty wins a year.', inning=9,
              score=(2, 0), road=True),
        Level('Under the Lights', '1 IP 1 K no RUNS', HOM, KCM, MUEHLEBACH,
              'August 2, 1930, a night game in Kansas City: the twelfth inning, 24 strikeouts so far, a single run.',
              inning=12, score=(1, 0), road=True, night=True),
        Level('Twenty-Seven', '1 H', HOM, KCM, MUEHLEBACH,
              'So many Monarchs strike out that night. Pitchers bat, too, and now it is his turn.', inning=3, road=True,
              night=True, spot=9),
        Level('Change of Pace', '1 IP 1 K no HITS WALK', HOM, DET, MACK,
              'Who waits for the fastball gets the slow one. Turkey Stearnes is up first.', road=True,
              against='Turkey Stearnes'),
        Level('Two Out of Three', '1 IP 1 WIN no RUNS', HOM, PIT, FORBES,
              'Near the end of his career he still gets the better of Satchel Paige. Cooperstown takes him in 1999.',
              inning=9, score=(3, 2))),
    (1, 3, 4), prizes(icon('Homestead Grays Icon', 'NLB_GRAYS'), kit(1037), kit(1105),
                      icon('Negro Leagues Baseball Museum Icon', 'NLB_MUSEUM'),
                      park('South Side Park', 'SOUTHSIDE_PARK')), rewards='SMOKEYJOE_WILLIAMS')
DANDRIDGE = Storyline(
    10320, 12402, 'Ray Dandridge', 88, 'Ray Dandridge', 'RAY_DANDRIDGE', 'RAY_DANDRIDGE', 'RDANDRIDGE_0',
    'Bowlegged, sure-handed, and never called up to the major leagues.', (
        Level('Hooks', '1 ASSISTS', DET, HOM, MACK, 'A train fits between his legs, they say, but no ground ball.'),
        Level('Richmond, Virginia', '2 H', NWK, KCM, RUPPERT, 'That is where he comes from. He can hit, too.'),
        Level('Third Base', '1 ASSISTS', NWK, BAL, RUPPERT, 'He comes as a shortstop. This is where he belongs.',
              outs=2),
        Level('Go and Get It', '2 RBI', NWK, HOM, FORBES,
              'Boojum Wilson teaches him not to wait for a ground ball. He does not wait at the plate, either.',
              on='12', inning=3, outs=1, score=(1, 0), road=True),
        Level('Under the Chin', '1 XBH', NWK, PIT, GREENLEE,
              "Satchel Paige's first pitch is a warning. The next one he hits.", inning=2, road=True),
        Level('The Room Next Door', '1 H 1 RBI', NWK, PIT, RUPPERT,
              'Before a game he goes over and tells Satchel Paige what is coming.', on='3 Leon Day:DH', outs=1),
        Level('Minneapolis', '4 TB', GIANTS, DODGERS, POLO_GROUNDS,
              'The best player of his minor league in 1950, and New York never called. Here it does. Cooperstown did, '
              'in 1987.', on='12', inning=3, outs=1, score=(3, 1))),
    (1, 3, 5), prizes(icon('Pittsburgh Crawfords Icon', 'NLB_CRAWFORDS'), kit(1127), kit(1093), UNIFORM_CHOICE,
                      park('Ruppert Stadium', 'RUPPERT_STADIUM')))
BROWN = Storyline(
    10319, 12423, 'Willard Brown', 88, 'Willard "Ese Hombre" Brown', 'WILLARD_BROWN', 'WILLARD_BROWN', 'WBROWN_0',
    'The home run king of the Kansas City Monarchs, and That Man to all of Puerto Rico.', (
        Level('That Man', '2 H', KCM, STL, MUEHLEBACH, 'There is no safe way to pitch to him.', on='23', outs=1),
        Level('From Bat Boy to Superstar', '2 TB', KCM, BIR, MUEHLEBACH,
              'The Monarchs train in Shreveport, and their bat boy watches closely.'),
        Level('Home Run Brown', '1 HR', KCM, HOM, MUEHLEBACH, 'Josh Gibson gives him the name, and he should know.',
              on='1', outs=1, score=(1, 0)),
        Level('Sunday Best', '1 PUTOUT', KCM, STL, MUEHLEBACH, 'The fuller the stands, the better he plays.'),
        Level('Ese Hombre', '1 H 2 RBI', BROWNS, RED_SOX_1940, SPORTSMANS,
              'Puerto Rico carries him on its shoulders. In July 1947 St. Louis calls, and here he is.', on='123',
              outs=2),
        Level('A Borrowed Bat', '1 XBH 2 RBI', BROWNS, TIGERS_1946, SPORTSMANS,
              "With a teammate's bat he hits one off the wall and runs all the way. The teammate breaks the bat.",
              on='1', inning=8, outs=1, score=(3, 5)),
        Level('Cooperstown', '4 TB', KCM, BAL, MUEHLEBACH, 'Back with the Monarchs. He enters the Hall of Fame in 2006.'
              )),
    (1, 3, 6), prizes(kit(1092), kit(1094), kit(2248), bat('The Negro Leagues Baseball Museum', 'KNLBM'),
                      park('Muehlebach Field', 'MUEHLEBACH_FIELD')))
HILL = Storyline(
    10314, 12388, 'Pete Hill', 91, 'John Preston "Pete" Hill', 'PETE_HILL', 'PETE_HILL', 'PHILL_0',
    'The first great outfielder of Black baseball.', (
        Level('Before the Leagues', '2 H', CAG, KAN, SOUTH_SIDE,
              'He is a star long before there is a Negro National League.'),
        Level('Never Still', '1 SB', CAG, KAN, SOUTH_SIDE, 'On the bases he drives the pitchers mad.',
              on='1 Pete Hill', inning=7, score=(4, 4)),
        Level("Rube's Captain", '1 RBI', CAG, HIL, SOUTH_SIDE,
              'Rube Foster wants a captain who thinks along, and who hits when it matters.', on='3', inning=9, outs=2,
              score=(9, 9)),
        Level('Center Field', '1 ASSISTS', CAG, HOM, FORBES,
              'Nothing falls in where he stands, and nobody runs on his arm.', on='2', outs=1, road=True, spot=7),
        Level('Over the Fence', '1 HR', DET, KCM, MACK,
              '1919, Detroit: 28 home runs, and only Babe Ruth hits more. Here he faces José Méndez.', on='12',
              outs=1, against='José Méndez'),
        Level('Five Tools', '1 H 1 XBH 1 RBI', DET, STL, MACK, 'There is nothing on a ball field that he does badly.',
              on='23', outs=1),
        Level('The Class of 2006', '4 TB', DET, CAG, MACK,
              'With sixteen others from Black baseball he enters the Hall of Fame.', on='3', outs=1)),
    (1, 3, 5), prizes(icon('Detroit Stars Icon', 'NLB_DETROIT'), kit(1136), kit(1091), UNIFORM_CHOICE,
                      park('Forbes Field', 'FORBES_FIELD')))
RADCLIFFE = Storyline(
    10318, 12416, 'Ted Radcliffe', 91, 'Ted "Double Duty" Radcliffe', 'TED_RADCLIFFE', 'TED_RADCLIFFE', 'TRADCLIFFE_00',
    'A catcher one game, a pitcher the next, and a storyteller all his life.', (
        Level('Double Duty', '1 IP no RUNS', STL, DET, MACK,
              'He catches one game and pitches the next. In 1932 a New York sportswriter names him for it.', inning=9,
              score=(4, 3), road=True),
        Level('Thou Shalt Not Steal', '1 ASSISTS', STL, KCM, MUEHLEBACH, 'It is written on his chest protector.',
              on='2', road=True, spot=1),
        Level('St. Louis, 1930', '1 RBI', STL, DET, SPORTSMANS,
              'He pitches, he catches, and this year he hits like never before.', on='12', inning=9, outs=1,
              score=(5, 5), spot=9),
        Level('The Grays of 1931', '1 H 1 RBI', HOM, BAL, FORBES,
              'Gibson, Charleston, Smokey Joe Williams: a better club he never saw.', on='3', spot=9),
        Level('The Fourth of July', '1 IP no RUNS', PIT, HOM, GREENLEE,
              'Four games in a day. He catches two, pitches two, and sleeps for 35 minutes.', on='12', inning=5,
              score=(2, 1)),
        Level('Mask Off', '1 IP no HITS WALK HBP', PIT, NWK, GREENLEE,
              'The catcher throws hard from the mound, too. Eight innings, and nobody has reached base.', inning=9,
              score=(1, 0)),
        Level('A Hundred and Three', '4 TB', CAG, BIR, COMISKEY,
              'At 48 he still plays, and manages. He lives to be 103, and has a story for every game.', on='3',
              spot=9)),
    (1, 3, 5), prizes(icon('St. Louis Stars Icon', 'NLB_STLOUIS'), kit(1129), kit(1035), UNIFORM_CHOICE,
                      park('Greenlee Field', 'GREENLEE_FIELD')))
WELLS = Storyline(
    10316, 12430, 'Willie Wells', 91, 'Willie "El Diablo" Wells', 'WILLIE_WELLS', 'WILLIE_WELLS', 'WWELLS_00',
    'A shortstop with power, a sure glove and a hard hat.', (
        Level('The First Acrobat', '1 ASSISTS', STL, DET, MACK,
              'St. Louis has a shortstop who flies, half a century before Ozzie Smith.', inning=9, outs=2, score=(4, 3),
              road=True),
        Level('Five Foot Seven', '1 XBH 1 RBI', STL, HIL, HILLDALE,
              'Shortstops of his size do not hit for power. He does.', on='2', inning=3, outs=1, road=True),
        Level('The Curveball', '1 H 1 RBI', STL, CAG, SOUTH_SIDE,
              'Once he learns to hit it, the title follows in 1928. Bill Foster throws a good one.', on='2', outs=1,
              road=True, against='Bill Foster'),
        Level('Shortstop, Newark', '2 RBI', NWK, HOM, RUPPERT, 'Second base is a bad place to run to. Now he is up.',
              on='12', outs=1),
        Level('At the Fence', '1 RBI', NWK, HOM, RUPPERT,
              'He signs for every boy at the fence. Now it is the ninth, and they want to see him win it.', on='123',
              inning=9, outs=1, score=(4, 4)),
        Level('Teacher', '1 ASSISTS', KCM, BIR, MUEHLEBACH,
              'He shows Jackie Robinson how to turn the double play. This one can end the game.', on='1', inning=9,
              outs=1, score=(3, 2), beside='Jackie Robinson:2B'),
        Level('El Diablo', '4 TB', NWK, PIT, RUPPERT,
              'Mexico names him the Devil. Mexico, Cuba and, in 1997, Cooperstown have him in their halls of fame.',
              on='3 Leon Day:DH, 2 Ray Dandridge', outs=1)),
    (1, 3, 5), prizes(icon('Birmingham Black Barons Icon', 'NLB_BARONS'), kit(1126),
                      icon('Kansas City Monarchs Icon', 'NLB_MONARCHS'), UNIFORM_CHOICE,
                      park('Hilldale Park', 'HILLDALE_PARK')))


BEGINNING = CAMPANELLA, SUTTLES, LLOYD, JOHNSON     # the four that the season began with, whose end gives the captain
STORYLINES = *BEGINNING, WILLIAMS, DANDRIDGE, BROWN, HILL, RADCLIFFE, WELLS
CAPTAIN = card('Cool Papa Bell', SERIES, 87)
CAPTAIN_TITLE = 'James "Cool Papa" Bell'
INTRO_FILM = 'NLBS4_INTRO'
MISSIONS = {line.mission(number): (line, number, level) for line in STORYLINES
            for number, level in enumerate(line.levels, 1)}
