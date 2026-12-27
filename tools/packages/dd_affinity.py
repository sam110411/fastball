"""Team Affinity: SDS's reward path and #1 Fan program for each club."""

from copy import deepcopy
from dataclasses import dataclass, replace

from dd_packs import BY_NAME
from dd_programs import Program, Scene, Task, emit_program, program_reply, saved_program, who
from dd_rewards import (
    BALLIN, SHOW, CardSpec, card, grant, item, local_id, normalized, pack, product, resolve, stubs, uniform, xp,
)


AFFINITY = 10015
CLUB_GROUP = 10030
AL_GROUP, NL_GROUP = 10007, 10008
TRACK_BASE, FAN_BASE = 10562, 10603         # SDS's numbers of the first club's programs; the others follow
BLUE_JAYS, BRAVES = 4, 15
DIVISIONS = ('AL East', 'AL Central', 'AL West', 'NL East', 'NL Central', 'NL West')
DIVISION_KEYS = ('ALE', 'ALC', 'ALW', 'NLE', 'NLC', 'NLW')


@dataclass(frozen=True)
class Club:
    name: str
    city: str
    abbreviation: str
    hitter: str             # the two Jolt cards
    pitcher: str
    pitcher_first: bool     # the pitcher at 70,000 points and the hitter at 100,000, or the other way round
    hitter_moment: str
    pitcher_moment: str
    sound: str
    years: str              # of the cap on its second icon
    early: tuple            # the 83 cards at 20,000 and 35,000 points
    late: tuple
    records: str            # hits, home runs, strikeouts in a season, home runs for the club; whose they are

    @property
    def full(self):
        return f'{self.city} {self.name}'.strip()


# SDS's (theshow.com, December 2026), in the title's order of the clubs.
CLUBS = (
    Club('Orioles', 'Baltimore', 'BAL', 'Adam Jones', "Darren O'Day", False, 'Baltimore Roots', 'Surgical Submarine',
         'Bird Whistle', '1964-1965', ('Mike Mussina', 'Breakout'), ('Cal Ripken Jr.', '2nd Half Heroes'),
         "257|53|232|431 Cal Ripken Jr.'s"),
    Club('Red Sox', 'Boston', 'BOS', 'David Ortiz', 'Dennis Eckersley', True, 'Big Papi Power', 'Eck Gains Respect',
         'Chowdah!', '1931', ('Clay Buchholz', '2nd Half Heroes'), ('Dustin Pedroia', 'Veteran'),
         "240 Wade Boggs' 1985|54 David Ortiz's 2006|313 Pedro Martínez's 1999|521 Ted Williams'"),
    Club('Yankees', 'New York', 'NYY', 'Derek Jeter', 'Andy Pettitte', True, 'Captain Clutch', 'Big-Game Blueprint',
         'Cash Register', '1915', ('Clay Holmes', 'All-Star'), ('Bernie Williams', 'Breakout'),
         "238 Don Mattingly's 1986|62 Aaron Judge's 2022|257 Gerrit Cole's 2022|659 Babe Ruth's"),
    Club('Rays', 'Tampa Bay', 'TB', 'Fred McGriff', 'Drew Rasmussen', True, 'Fire Dog Heats Up', 'Razzle Dazzle',
         'Game Over Horn', '2005-2007', ('Johnny Damon', 'Veteran'), ('Blake Snell', 'Rookie'),
         "198|46 Carlos Peña's 2007|252|261"),
    Club('Blue Jays', 'Toronto', 'TOR', 'José Bautista', 'Roger Clemens', False, 'Flip the Script', 'Rocket Fuel',
         'Fog Horn', '2004-2011', ('Alek Manoah', 'Breakout'), ('Carlos Delgado', 'Contributor'),
         "215|54 José Bautista's 2010|292 Roger Clemens' 1997|336 Carlos Delgado's"),
    Club('White Sox', 'Chicago', 'CWS', 'Harold Baines', 'Rich Gossage', False, 'Line Drive Legend',
         'The Goose Takes Flight', 'Wind Blowing', '1982-1986', ('Luis Robert Jr.', 'Contributor'),
         ('Chris Sale', 'All-Star'), "224|49|274 Chris Sale's 2015|448"),
    Club('Guardians', 'Cleveland', 'CLE', 'Jim Thome', 'Corey Kluber', False, 'The Thomenator', 'Klubot Online',
         'Jackpot', '1973-1977', ('Shane Bieber', 'Veteran'), ('Carlos Santana', 'Contributor'),
         "233|52 Jim Thome's 2002|348 Bob Feller's 1946|337 Jim Thome's"),
    Club('Tigers', 'Detroit', 'DET', 'Hank Greenberg', 'Hal Newhouser', True, 'Hammer of Detroit', 'Prince Hal',
         'Tiger Growl', '1995-1997', ('Curtis Granderson', 'Contributor'), ('Justin Verlander', 'Veteran'),
         "248|58 Hank Greenberg's 1938|308|399"),
    Club('Royals', 'Kansas City', 'KC', 'Mike Moustakas', 'Jeff Suppan', True, 'Moose on the Loose', 'Soup Season',
         'Royal Trumpet', '2010-2011', ('Carter Jensen', 'Topps Now'), ('Brady Singer', 'Breakout'),
         "230|48 Jorge Soler's 2019|244|317 George Brett's"),
    Club('Twins', 'Minnesota', 'MIN', 'Justin Morneau', 'Johan Santana', True, 'Northern Thunder', 'El Gocho',
         'Loon', '1987-1993', ('Brian Dozier', 'All-Star'), ('Taylor Rogers', 'All-Star'),
         "239 Rod Carew's 1977|49 Harmon Killebrew's 1964 & 1969|313|559 Harmon Killebrew's"),
    Club('Astros', 'Houston', 'HOU', 'Jeff Bagwell', 'Billy Wagner', False, 'Compact Powerhouse', 'Southpaw Fireball',
         'Train Horn', '1994-1999', ('Roy Oswalt', '2nd Half Heroes'), ('Craig Biggio', 'Postseason'),
         "225 José Altuve's 2014|47 Jeff Bagwell's 2000|326 Gerrit Cole's 2019|449 Jeff Bagwell's"),
    Club('Angels', 'Los Angeles', 'LAA', 'Wally Joyner', 'Jered Weaver', True, 'Wally World', "Weaver's Web",
         'Car Horn', '1997-2001', ('Don Baylor', 'Postseason'), ('Nolan Ryan', 'Contributor'),
         "240|47 Troy Glaus' 2000|383 Nolan Ryan's 1973|404 Mike Trout's|through the 2025 season"),
    Club('Athletics', '', 'OAK', 'Jason Giambi', 'Vida Blue', True, 'The Great Giambino', 'Blue Flame',
         'Throwing Bat', '1971-1981', ('Mark McGwire', 'Contributor'), ('Rollie Fingers', 'Contributor'),
         "253|58|349|363 Mark McGwire's"),
    Club('Mariners', 'Seattle', 'SEA', 'Mike Cameron', 'Cliff Lee', True, 'Center of Attention', 'Cliff Raises the Bar',
         'Train Whistle', '1981-1986', ('Bryce Miller', 'Postseason'), ('Kyle Seager', 'Breakout'),
         "262|60 Cal Raleigh's 2025|308 Randy Johnson's 1993|417 Ken Griffey Jr.'s"),
    Club('Rangers', 'Texas', 'TEX', 'Rafael Palmeiro', 'Gaylord Perry', True, 'Steady Power', 'Craft and Control',
         'Western Gunshot', '1981-1983', ('Jordan Montgomery', 'Postseason'), ('Michael Young', '2nd Half Heroes'),
         "221 Michael Young's 2005|57|301 Nolan Ryan's 1989|372"),
    Club('Braves', 'Atlanta', 'ATL', 'Terry Pendleton', 'Greg Maddux', True, 'TP on a Roll', 'Mad Dog Mentality',
         'Sizzle', '1972-1980', ('Tom Glavine', '2nd Half Heroes'), ('Hank Aaron', 'All-Star'),
         "237|54 Matt Olson's 2023|417|733 Hank Aaron's"),
    Club('Marlins', 'Miami', 'MIA', 'Gary Sheffield', 'Al Leiter', False, 'Sheff Cooks', 'Lefty Leader',
         'Race Car', '1993-1996', ('Anibal Sanchez', 'Rookie'), ('Giancarlo Stanton', 'All-Star'),
         "221|59 Giancarlo Stanton's 2017|253|267 Giancarlo Stanton's"),
    Club('Mets', 'New York', 'NYM', 'Mike Piazza', 'Tom Seaver', True, 'Heart of the Order', 'Tom Terrific Torches',
         'Apple Bite', '1998-2011', ('Jeromy Burnitz', 'Rookie'), ('Zack Wheeler', 'Breakout'),
         "227|53 Pete Alonso's 2019|289 Tom Seaver's 1971|264 Pete Alonso's|set in the 2025 season"),
    Club('Phillies', 'Philadelphia', 'PHI', 'Chase Utley', 'Steve Carlton', True, 'Philly Fire', 'Southpaw Surge',
         'Liberty Bell', '1997-2007', ('Robin Roberts', 'All-Star'), ('Ryan Howard', 'Contributor'),
         "254|58 Ryan Howard's 2006|319|548"),
    Club('Nationals', 'Washington', 'WAS', 'Andre Dawson', 'Pedro Martinez', False, 'Hawk Liftoff', 'Fire and Finesse',
         'Hail To The Chief', '1992-2004', ('Lane Thomas', 'Breakout'), ('Max Scherzer', 'Contributor'),
         "206 Vladimir Guerrero's 2002|46 Alfonso Soriano's 2006|305 Pedro Martinez's 1997|284"),
    Club('Cubs', 'Chicago', 'CHC', 'Ryne Sandberg', 'Jake Arrieta', True, 'Ryno Charges the Bases',
         'Untouchable Run',
         'Goat', '1914', ('Bruce Sutter', 'All-Star'), ('Sammy Sosa', 'Contributor'),
         "229|66 Sammy Sosa's 1998|314|545 Sammy Sosa's"),
    Club('Reds', 'Cincinnati', 'CIN', "Paul O'Neill", 'Rob Dibble', False, 'Intensity at the Plate', 'Officer on Duty',
         'Howling', '1961-1966', ('Barry Larkin', 'All-Star'), ('John Franco', 'Breakout'),
         "230|52|274|389 Johnny Bench's"),
    Club('Brewers', 'Milwaukee', 'MIL', 'Ted Simmons', 'CC Sabathia', True, 'Steady Simmons', 'Ace on the Run',
         'Slide Whistle', '1978-1993', ('Robin Yount', 'Contributor'), ('Don Sutton', 'Veteran'),
         "219|50 Prince Fielder's 2007|264|352 Ryan Braun's"),
    Club('Pirates', 'Pittsburgh', 'PIT', 'Roberto Clemente', 'Bert Blyleven', True, 'The Great One', 'Curveball Clinic',
         'Pirate', '1987-1996', ('Willie Stargell', 'All-Star'), ('Mitch Keller', 'All-Star'),
         "237|54 Ralph Kiner's 1949|326|475 Willie Stargell's"),
    Club('Cardinals', 'St. Louis', 'STL', 'Matt Carpenter', 'Lee Smith', False, 'Table Setter', 'Closer Code',
         'Horse Walking', "1920's", ('Scott Rolen', 'Veteran'), ('Bob Gibson', 'Veteran'),
         "250|70 Mark McGwire's 1998|274 Bob Gibson's 1968|475 Stan Musial's"),
    Club('Diamondbacks', 'Arizona', 'ARI', 'Luis Gonzalez', 'Corbin Burnes', False, 'Desert Drive', 'Spin Master',
         'Rattlesnake', '1999-2006', ('Robbie Ray', 'Contributor'), ('Joc Pederson', 'Contributor'),
         "206 Luis Gonzalez's 1999|57 Luis Gonzalez'z 2001|372 Randy Johnson's 2001|224 Luis Gonzalez's"),
    Club('Rockies', 'Colorado', 'COL', 'Larry Walker', 'Ubaldo Jiménez', True, 'Walking the Walk',
         'Rocky Mountain Heat', 'Goal Horn', '2004-2016', ('Chase Dollander', 'Topps Now'),
         ('Ryan McMahon', 'All-Star'),
         "219|49 Larry Walker's 1997 and Todd Helton's 2001|230 German Marquez's 2018|369 Todd Helton's"),
    Club('Dodgers', 'Los Angeles', 'LAD', 'Gil Hodges', 'Eric Gagne', False, 'Brooklyn Muscle', 'Gagne Gas',
         'Organ', '1949-1957', ('Dave Roberts', 'Breakout'), ('Roki Sasaki', 'Postseason'),
         "241|54 Shohei Ohtani's 2024|382|389"),
    Club('Padres', 'San Diego', 'SD', 'Chase Headley', 'Yu Darvish', True, 'Breakout Impact', 'The Pitch Architect',
         'Church Bell', '1991-1998', ('Graig Nettles', 'All-Star'), ('Trevor Hoffman', '2nd Half Heroes'),
         "220 Tony Gwynn's 1997|50|257|194 Manny Machado's|through the 2025 season"),
    Club('Giants', 'San Francisco', 'SF', 'Chili Davis', 'Juan Marichal', True, 'Turn Up the Heat', 'High-Kick Command',
         'Splash', '1973-1982', ('Tyler Fitzgerald', 'Rookie'), ('Matt Cain', 'All-Star'),
         "254|73|345|646 Willie Mays'"),
)
# The card that each club's Live Series collection pays.
LIVE_REWARDS = {
    'BAL': ('Zack Britton', 'All-Star', 87), 'BOS': ('Fred Lynn', 'All-Star', 90),
    'NYY': ('Graig Nettles', 'Standout', 93), 'TB': ('Zach Eflin', 'Breakout', 85),
    'TOR': ('Tony Fernandez', 'All-Star', 88),
    'CWS': ('Larry Doby', 'Contributor', 80), 'CLE': ('Lou Boudreau', 'All-Star', 91),
    'DET': ('George Kell', 'All-Star', 91), 'KC': ('George Brett', 'All-Star', 91),
    'MIN': ('Joe Mauer', 'All-Star', 89),
    'HOU': ('Lance Berkman', 'All-Star', 89), 'LAA': ('Vladimir Guerrero', '2nd Half Heroes', 85),
    'OAK': ('Keith Foulke', 'All-Star', 86), 'SEA': ('Adrian Beltre', 'Contributor', 91),
    'TEX': ('Ivan Rodriguez', 'All-Star', 89),
    'ATL': ('Andruw Jones', 'Postseason', 88), 'MIA': ('Jeff Conine', 'Breakout', 80),
    'NYM': ('David Wright', '2nd Half Heroes', 92), 'PHI': ('Dick Allen', 'Rookie', 90),
    'WAS': ('Jeimer Candelario', 'Veteran', 80),
    'CHC': ('Ron Santo', 'Breakout', 85), 'CIN': ('Joe Morgan', 'All-Star', 85),
    'MIL': ('Ryan Braun', '2nd Half Heroes', 85), 'PIT': ('Andrew McCutchen', 'All-Star', 90),
    'STL': ('Red Schoendienst', 'All-Star', 80),
    'ARI': ('Paul Goldschmidt', 'Breakout', 90), 'COL': ('Kyle Freeland', 'Breakout', 80),
    'LAD': ('Manny Ramirez', '2nd Half Heroes', 94), 'SD': ('Mark Davis', '2nd Half Heroes', 89),
    'SF': ('Willie McGee', 'Veteran', 84),
}


ART_CLUB = {'ARI': 'AZ', 'OAK': 'ATH', 'WAS': 'WSH'}
CLUB_IDS = {club.abbreviation: index for index, club in enumerate(CLUBS)}
CLUB_IDS.update({alias: CLUB_IDS[club] for club, alias in ART_CLUB.items()})
CLUB_IDS['FA'] = 511


def club_fields(team):
    """The club on a card. One without a club is -1 to the title: "Free Agent", no logo, and a pack's announcer looks
    his club up. Any other number above 29 reads TEAMIDERROR, and its logo on Storylines' page closes the title
    (main+0x4b0fb4, main+0xa6ef7c)."""
    club = team if team < 30 else -1
    return dict(team_id=club, is_fa=int(team >= 30), mlb_team_color=club)


# Stock wide panels pair with the colors of the club grid.
CLUB_TILE_COLORS = {
    'BAL': 'ORANGE', 'BOS': 'RED', 'NYY': 'NAVY', 'TB': 'BLUE', 'TOR': 'BLUE',
    'CWS': 'BLACK', 'CLE': 'RED', 'DET': 'NAVY', 'KC': 'BLUE', 'MIN': 'NAVY',
    'HOU': 'NAVY', 'LAA': 'RED', 'OAK': 'GREEN', 'SEA': 'TEAL', 'TEX': 'BLUE',
    'ATL': 'NAVY', 'MIA': 'TEAL', 'NYM': 'BLUE', 'PHI': 'RED', 'WAS': 'RED',
    'CHC': 'BLUE', 'CIN': 'RED', 'MIL': 'NAVY', 'PIT': 'BLACK', 'STL': 'RED',
    'ARI': 'BLACK', 'COL': 'PURPLE', 'LAD': 'BLUE', 'SD': 'BROWN', 'SF': 'BLACK',
}
# No City Connect rewards: these clubs got a new uniform during the season, or have none.
NO_CITY_CONNECT = {'ATL', 'BAL', 'CIN', 'KC', 'MIL', 'NYY', 'OAK', 'PIT', 'SD', 'TEX'}
# Their uniform packs go by other names than "<club> Uniform Choice Pack", the last ones of two clubs apart; the Giants'
# spelling is SDS's own.
UNIFORM_PACKS = {'CIN': 'Cincinnati Reds Choice Pack', 'MIL': 'Milwaukee Brewers Choice Pack',
                 'PIT': 'Pittsburgh Pirates Choice Pack', 'SF': 'San Fransisco Giants Uniform Choice Pack'}
TWO_AT_THE_END = {'BOS', 'TOR', 'CWS', 'CLE', 'MIN', 'LAA', 'MIA', 'NYM', 'NYY', 'TEX', 'ATL', 'CIN', 'PIT'}
# Where SDS's words for a club differ from the others'.
FAN_NAMES = {'CLE': 'CLE Guardians', 'PHI': 'PHI Phillies', 'WAS': 'WSH Nationals', 'ARI': 'AZ Diamondbacks',
             'LAD': 'LA Dodgers', 'SF': 'SF Giants'}
MISSIONS = dict.fromkeys(('DET', 'PHI', 'SF'), 'Milestone Missions')
RECORD_PLAYERS = {'OAK': "A's players", ('KC', 'season-hits'): 'Royals'}
SPELLINGS = {'Rich Gossage': 'Rich "Goose" Gossage', 'Adrian Beltre': 'Adrian Beltré'}
TRACK_THRESHOLDS = (2500, *range(5000, 95000, 5000), 100000)
BRAVES_UNIFORMS = (
    ('Alternate', 'ALTR', 560), ('Home 1937', 'TB3H', 463), ('Home 1946', 'TB4H', 440),
    ('Home 1953', 'TB2H', 656), ('Home 1972', 'TB0H', 144), ('Home 1983', 'TB1H', 143),
    ('Alternate Road', 'ALTA', 147), ('Alternate Road 2008', 'TB3ALTA1', 738),
    ('Road 1937', 'TB3A', 464), ('Road 1946', 'TB4A', 441), ('Road 1953', 'TB2A', 657),
    ('Road 1972', 'TB0A', 149), ('Road 1983', 'TB1A', 148),
)
# Standard club kit IDs from MLBUNIS, in the club order above. Road IDs are home + 5.
HOME_KITS = (1, 11, 21, 31, 41, 51, 61, 71, 81, 91, 211, 101, 111, 121, 131,
             141, 151, 171, 181, 161, 191, 201, 221, 231, 241, 251, 261, 271, 281, 291)
TRACK_MISSIONS = (
    ('REPEATABLE: (PXP)', 'pxp', 2026, 15000, 'Tally 2,026 Parallel XP with {name} players.'),
    ('Hits', 'hits', 15, 5000, 'Tally 15 hits with {name} players.'),
    ('Win', 'wins', 1, 5000, 'Win one game with {article} {name} pitcher.'),
    ('Ks', 'strikeouts', 10, 10000, 'Tally 10 strikeouts with {name} players.'),
    ('HR', 'home_runs', 5, 10000, 'Tally 5 home runs with {name} players.'),
    ('IP', 'innings', 9, 10000, 'Tally 9 innings pitched with {name} players.'),
    ('Runs', 'runs', 20, 10000, 'Score 20 runs with {name} players.'),
    ('TB', 'total_bases', 100, 15000, 'Tally 100 total bases with {name} players.'),
)
LEGACY_TARGETS = {'club-pxp': 2000, 'club-strikeouts': 15, 'club-innings': 10, 'captain': 2000}
SELLABLE_SHOW, SELLABLE_BALLIN = replace(SHOW, no_sell=False), replace(BALLIN, no_sell=False)


def mission(key, name, target, points, group, stat, description, selector, repeatable=False):
    return Task(key, name, target, points, group, stat, description, repeatable=repeatable, selector=selector)


def track_moments(index, jolts):
    """Their names are SDS's, what to do in them is ours except for the Braves'. The keys in the saves come from the
    names they had before."""
    club = CLUBS[index]
    rival = CLUBS[index // 5 * 5 + (index + 1) % 5].abbreviation
    plans = ((('plate_appearances', 1), (('H', 1),), (), ''), (('outs', 3), (('IP', 1),), (('RUNS', 2),), ''))
    if index == BRAVES:
        plans = ((('plate_appearances', 1), (('H', 1), ('RBI', 1)), (),
                  "Terry Pendleton's 1991 season was a masterclass in clutch hitting and leadership. His focus turned "
                  'every at bat into a battle. Channel that determination and deliver at the plate. Tally 1 Hit. '
                  'Tally 1 Run Batted In (RBI).'),
                 (('outs', 3), (('IP', 1), ('K', 1)), (('H', 1),),
                  'Greg Maddux in 2001 was still a strike-painting machine who could beat you with his mind. Hit the '
                  'corners and finish the frame untouched. Pitch 1 Inning. Strike Out 1 Batter (K). Do Not Give Up 1 '
                  'Hit.'))
    kept = ('Baltimore Roots', 'Captain Clutch', 'Flip the Script', 'Rocket Fuel', 'Line Drive Legend')
    for name, jolt, (length, goals, limits, text) in zip((club.hitter_moment, club.pitcher_moment), jolts, plans):
        yield Task(f'moment-{normalized(name if name in kept else jolt.value.name + "Jolt Moment")}', name, 1, 10000,
                   'Start Here!', 'moment', text, ('Moments',), difficulty='Veteran',
                   scene=Scene(jolt.value, '', (rival,), False, '', length, 0, 0, goals, limits))


def look(name, saved, sub_category, texture=''):
    """An item by SDS's name, under which the install has it too (dd_economy.install_item). `saved`: the name it had
    before, which its number comes from."""
    kind = dict(slot_type_id=0) if sub_category is None else dict(sub_category_id=sub_category)
    return item(name, 7 if sub_category else 2, texture, legacy_name=saved, **kind)


def track(index):
    club = CLUBS[index]
    name, full = club.name, club.full
    abbreviation = ART_CLUB.get(club.abbreviation, club.abbreviation)
    connect = club.abbreviation not in NO_CITY_CONNECT
    live = product(f'Live Series {name} Pack', f'Contains 4 Bronze or Silver Live Series {full} players.',
                   f'PACK_TA_LIVE_{abbreviation}', title=f'TA {name}', club=index, series='Live', count=4,
                   band=(65, 79))
    art = 'ATHLETICS' if abbreviation == 'ATH' else abbreviation
    options = (tuple(uniform(f'{full} {label}', f'UNI_ATL-{stem}', index, kit)
                     for label, stem, kit in BRAVES_UNIFORMS) if index == BRAVES else
               (uniform(f'{name} Home Uniform', f'UNI_{art}-HOME', index, HOME_KITS[index]),
                uniform(f'{name} Road Uniform', f'UNI_{art}-AWAY', index, HOME_KITS[index] + 5)))

    usual = f'{full} Uniform Choice Pack'

    def uniform_pack(saved, count, title=UNIFORM_PACKS.get(club.abbreviation, usual)):
        choose = f'Choose {count} Diamond {full} Throwback or Alternate Uniform item{"s" * (count > 1)}.'
        return pack(product(saved, choose, f'CPACK_UNIFORMS_{abbreviation}', title=title, rounds=((count, options),),
                            club=index))

    uniforms = last_uniforms = uniform_pack(f'{name} Uniforms Choice', 1)
    if club.abbreviation in ('CIN', 'PIT'):
        last_uniforms = uniform_pack(f'{name} Last Uniforms Choice', 1, usual)
    if index == BRAVES:
        uniform_pack('Atlanta Braves Uniforms Choice (3)', 3)       # not given out any more, but a save may hold some
    jolts = [card(player, 'Jolt', 99, club.abbreviation) for player in (club.hitter, club.pitcher)]
    first, last = reversed(jolts) if club.pitcher_first else jolts
    rewards = (
        (look(club.sound, club.sound if index in (BLUE_JAYS, BRAVES) else f'{name} Fog Horn', 10001,
              'UNLOCKABLE_STADIUMSOUNDS'),),
        (pack(live),),
        (look(f'{full} {club.years} Icon', f'{name} {club.years if index == BLUE_JAYS else "Historic"} Icon', 10005),),
        (look(f'{full} Banner', f'{name} Banner', 10006),),
        (card(*club.early, 83, club.abbreviation),),
        (look(f'{full} Alternate Icon', f'{name} Alternate Icon', 10005),),
        (uniforms,) * (1 + connect),
        (card(*club.late, 83, club.abbreviation),),
        (look(full, f'{name} Bat', None),),
        (look(f'{full} Mascot Icon', f'{name} Mascot Icon', 10005),),
        (xp(4500),),
        *(((look(f'{full} Nike City Connect Icon', f'{name} Nike City Connect Icon', 10005),),
           (look(f'{full} Nike City Connect Banner', f'{name} City Connect Banner', 10006),),
           (look(f'Nike City Connect {full}', f'{name} City Connect Bat', None),)) if connect else
          ((uniforms,), (SELLABLE_SHOW,), (SELLABLE_BALLIN,))),
        (first,),
        (uniforms,),
        (SELLABLE_BALLIN,) * (1 + (connect and club.abbreviation != 'SF')),
        (stubs(1500),),
        (last_uniforms,) * (1 + (club.abbreviation in TWO_AT_THE_END)),
        (last,),
    )
    group, article = MISSIONS.get(club.abbreviation, 'Missions'), 'an' if name[0] in 'AO' else 'a'
    missions = [mission(f'club-{stat}', f'{title} w/ {name}', target, points, group, stat,
                        description.format(name=name, article=article), who(f'club {club.abbreviation}'), stat == 'pxp')
                for title, stat, target, points, description in TRACK_MISSIONS]
    missions.insert(-1, mission(
        'maddux-pxp' if index == BRAVES else 'captain', f'(PXP) w/ Diamond {first.value.name.split()[-1]}', 500, 15000,
        group, 'pxp', f'Tally 500 Parallel XP with Jolt {first.value.name}.', (('card', (first.value,)),)))
    return Program(
        TRACK_BASE + index, full, tuple(zip(TRACK_THRESHOLDS, rewards)), (*track_moments(index, jolts), *missions),
        CLUB_GROUP + index, f'Earn {name} rewards!', index, (
            ('Start Here!', f'Play two Moments featuring the {name} Jolt Bosses{"," * (club.abbreviation == "LAA")} to '
                            'start earning program progress!'),
            (group, 'Complete a series of Missions to complete this Program!')), CLUB_TILE_COLORS[club.abbreviation])


def fan(index):
    club = CLUBS[index]
    name, full, whom = club.name, club.full, who(f'club {club.abbreviation}')
    show, ballin = SELLABLE_SHOW, SELLABLE_BALLIN
    box5, box10, box20 = (replace(BY_NAME[f'{count} The Show Packs'], no_sell=False) for count in (5, 10, 20))
    levels = tuple((step * 10000, rewards) for step, rewards in enumerate((
        (show,), (show,) * 3, (ballin,), (box5,), (ballin,), (box10,), (ballin,) * 2, (show,) * 15, (ballin,) * 3,
        (box20,), (look(f'{full} #1 Fan Icon', f'{name} #1 Fan Icon', 10005),)), 1))
    jolt = card(club.hitter if club.pitcher_first else club.pitcher, 'Jolt', 99, club.abbreviation).value
    live = card(*LIVE_REWARDS[club.abbreviation], club.abbreviation).value
    missions = []
    for number, player in enumerate((jolt, live), 1):
        full_name = SPELLINGS.get(player.name, player.name)
        missions.append(mission(
            f'player-{number}', f'(PXP) w/ Diamond {full_name.split()[-1]}', 500, 10000, 'Missions', 'pxp',
            f'Tally 500 Parallel XP with {player.series} {full_name}.' + (
                f' Complete the {name} Live Series Collection to unlock {full_name}!' if player is live else ''),
            (('card', (player,)),)))
    for part, target in zip(('I', 'II', 'III', 'IV', 'V'), (7500, 25000, 50000, 75000, 100000)):
        missions.append(mission(
            f'club-pxp-{part}', f'w/ {name}: Part {part}',
            75000 if index == BRAVES and part == 'V' else target,       # SDS's own slip
            10000, 'Missions', 'pxp', f'Tally {target:,} Parallel XP with {name} players.', whom))
    records = club.records.split('|')
    until = f' {records.pop()}' if len(records) > 4 else ''
    for record, (key, label, stat, noun) in zip(records, (
            ('season-hits', 'Season Standouts Hits', 'hits', 'hits'),
            ('season-hr', 'Season Standouts HR', 'home_runs', 'home runs'),
            ('season-ks', 'Season Standouts Ks', 'strikeouts', 'strikeouts'),
            ('club-hr', 'Clubhouse Leaders HR', 'home_runs', 'home runs'))):
        target, _, whose = record.partition(' ')
        players = (RECORD_PLAYERS.get((club.abbreviation, key)) or RECORD_PLAYERS.get(club.abbreviation)
                   or f'{name} players')
        if whose:
            whose += (f' all-time {name} record{until}' if key == 'club-hr' else
                      ' seasons' if ' and ' in whose or ' & ' in whose else ' season')
        missions.append(mission(
            f'record-{key}', f'{label} w/ {name}', int(target), 10000, 'Stat Missions', stat,
            f'Tally {target} {noun} with {players}' + (f' to match {whose}.' if whose else '.'), whom))
    return Program(
        FAN_BASE + index, f'{FAN_NAMES.get(club.abbreviation, full)} #1 Fan', levels, tuple(missions),
        CLUB_GROUP + index, 'Earn #1 Fan Icon!', index, (
            ('Missions', f"Reach Parallel XP milestones with {name} players to earn program progress and prove you're "
                         f'the {name} #1 Fan!'),
            ('Stat Missions', f"Match {name} records to earn program progress and prove you're the {name} #1 Fan!")),
        CLUB_TILE_COLORS[club.abbreviation])


def upgrade_progress(program, saved):
    units = dict(saved.get('units', {}))
    if program.id >= FAN_BASE:
        # A previously earned icon remains owned and the first tier now pays a pack.
        if units.get('team-build'):
            return {**saved, 'points': 0, 'tiers': [110000] if 10000 in saved.get('tiers', ()) else [], 'units': {}}
        return saved
    for task in program.tasks:
        if task.key not in LEGACY_TARGETS or task.key not in units:
            continue
        old_target = LEGACY_TARGETS[task.key] * task.scale
        target = task.target * task.scale
        paid, remaining = divmod(units[task.key], old_target)
        units[task.key] = paid * target + min(remaining, target - 1)
    return {**saved, 'units': units}


TRACKS = tuple(track(index) for index in range(len(CLUBS)))
FANS = tuple(fan(index) for index in range(len(CLUBS)))
PROGRAMS = tuple(program for pair in zip(TRACKS, FANS) for program in pair)
INDEX = {program.id: program for program in PROGRAMS}


def adopt(dd):
    """Once for a save from before SDS's cards were known: those of the steps it has done, for the made-up ones."""
    if not dd.has_team or dd.state.get('affinity_cards'):
        return
    state = dict(deepcopy(dd.state), affinity_cards=1)
    for club, program in zip(CLUBS, TRACKS):
        done = state.get('dd_programs', {}).get(str(program.id), {}).get('tiers', ())
        for old in (CardSpec(f'{club.name} Future Stars Player', 'Future Stars', 83),
                    CardSpec(f'{club.name} Future Stars (name unread)', 'Future Stars', 83),
                    CardSpec(club.hitter, 'Jolt', 83, club.abbreviation)):
            for kept in ('owned_items', 'no_sell_items'):
                state.get(kept, {}).pop(str(local_id('card', repr(old))), None)
        for reward in (reward for step, rewards in program.levels if step in done for reward in rewards):
            if reward.kind == 'card' and resolve(dd, reward.value) not in dd.owned(state):
                grant(dd, state, reward)
    dd.save(state)


def club_indices(group, team_code=None):
    if team_code is not None and str(team_code).isdigit() and 0 <= int(team_code) < 30:
        return (int(team_code),)
    if group == AFFINITY:
        return range(30)
    if group in (AL_GROUP, NL_GROUP):
        start = 0 if group == AL_GROUP else 15
        return range(start, start + 15)
    if CLUB_GROUP <= group < CLUB_GROUP + 30:
        return (group - CLUB_GROUP,)
    return ()


def reply(dd, node, response, route, params):
    requested = int(params.get('program_id', 0) or 0)
    if requested in INDEX and route in ('program.view', 'program.overview', 'program.mission_details',
                                        'mission.view_client'):
        return program_reply(dd, node, response, route, params, extra_programs=PROGRAMS)
    if route == 'program.team_progress':        # the bar under each club's logo, in the order of the clubs' numbers
        for pair in zip(TRACKS, FANS):
            total = sum(program.maximum for program in pair)
            points = [min(program.maximum, saved_program(dd.state or {}, program).get('points', 0)) for program in pair]
            node(response, 'team_progress', progress=100 * sum(points) // total)
        return True
    if route not in ('program.list', 'program.list_filtered'):
        return False
    raw_group = params.get('program_group_id', params.get('filter_id', 0))
    group = (int(raw_group) if str(raw_group).isdigit() else
             {'al': AL_GROUP, 'nl': NL_GROUP}.get(str(raw_group).lower(), 0))
    selected = club_indices(group, params.get('team_id') if group else None)
    if not selected:
        return False
    rows = node(response, 'programs', display_mode=0)
    for index in selected:
        emit_program(dd, node, rows, TRACKS[index])
        emit_program(dd, node, rows, FANS[index])
    node(response, 'active_program', id=TRACKS[selected[0]].id, name_short=TRACKS[selected[0]].name)
    return True
