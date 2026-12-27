"""What a card gains beyond its printed ratings: Parallels, Parallel Mods and Captains, and the stats that unlock them.

PXP rates, Parallel levels and the Diamond Mods are The Show 26's own (showzone.gg, showdd.io, theshowbase.com); the
Silver and Gold Mods are SDS's August 21 values (theshow.com, "Updates to Parallel Mods in Diamond Dynasty"). The names
of the fields sent here are the ones the menus read (FRONTEND.NSW) or the game parses (main+0xa93af0 and following).
"""
from copy import deepcopy
from dataclasses import dataclass
import time
import unicodedata

LEVELS = (500, 1500, 3000, 6000, 10000)
SKILL_NAMES = ('Rookie', 'Veteran', 'All-Star', 'Hall of Fame', 'Legend', 'G.O.A.T.')
SKILL_RATES = (10, 13, 18, 23, 30, 35)          # in tenths
# Per event, by the name of the title's own stat (dd_programs.STAT_NUMBERS); an inning is three outs.
PXP = {'total_plate_appearances': 40, 'singles': 10, 'doubles': 15, 'triples': 30, 'home_runs': 40, 'runs_batted_in': 10,
       'runs': 10, 'stolen_bases': 20, 'base_on_balls': 10}, {
       'pitching_innings_pitched': 40, 'pitching_strike_outs': 10, 'pitching_wins': 20, 'pitching_saves': 50,
       'pitching_holds': 50, 'pitching_completed_games': 25, 'pitching_shut_outs': 25, 'pitching_quality_starts': 10}
MINIMUM_PLATE_APPEARANCES = 8       # or a win, as the game's own help says

# Rating code: the card fields it raises and their places in the attribute row.
RATING = {
    'CONL': (('contact_left',), (4,)), 'CONR': (('contact_right',), (5,)),
    'PWRL': (('power_left',), (6,)), 'PWRR': (('power_right',), (7,)),
    'CLT': (('batting_clutch',), (8,)), 'BUN': (('bunting_ability',), (9,)), 'DRG': (('drag_bunting_ability',), (10,)),
    'VIS': (('plate_vision',), (11,)), 'DIS': (('plate_discipline',), (12,)),
    'SPD': (('speed',), (15,)), 'STL': (('base_stealing', 'stealing'), (16,)),
    'ARM': (('arm_strength',), (18,)), 'ACC': (('arm_accuracy',), (19,)), 'FLD': (('fielding_ability',), (20,)),
    'REA': (('reaction_time', 'reaction_time_left', 'reaction_time_right', 'reaction_time_forward',
             'reaction_time_back'), (21, 22, 23, 24)),
    'BLK': (('blocking',), (25,)), 'POP': (('pop_time',), (26,)),
    'STA': (('stamina',), (40,)), 'PCL': (('pitching_clutch',), (41,)),
    'H9L': (('hits_per_bf', 'hits_per_bf_left'), (42,)), 'H9R': (('hits_per_bf_right',), (43,)),
    'HR9': (('hr_per_bf',), (44,)), 'K9L': (('k_per_bf_left',), (45,)), 'K9R': (('k_per_bf', 'k_per_bf_right'), (46,)),
    'BB9': (('bb_per_bf',), (47,)), 'CTL': (('pitch_control',), tuple(range(48, 54))),
    'VEL': (('pitch_velocity',), tuple(range(54, 60))), 'BRK': (('pitch_movement',), tuple(range(60, 66))),
}
GROUPS = {'CON': ('CONL', 'CONR'), 'PWR': ('PWRL', 'PWRR'), 'RUN': ('SPD', 'STL'), 'BNT': ('BUN', 'DRG'),
          'DEF': ('ARM', 'ACC', 'FLD', 'REA', 'BLK', 'POP'), 'H9': ('H9L', 'H9R'), 'K9': ('K9L', 'K9R'),
          'STUFF': ('STA', 'VEL', 'BRK')}
UP_TO_125 = {'CONL', 'CONR', 'PWRL', 'PWRR', 'CLT', 'VIS', 'STA', 'PCL', 'H9L', 'H9R', 'K9L', 'K9R'}
NAMES = {'CONL': 'Contact Left', 'CONR': 'Contact Right', 'PWRL': 'Power Left', 'PWRR': 'Power Right', 'CLT': 'Clutch',
         'VIS': 'Vision', 'SPD': 'Speed', 'FLD': 'Fielding', 'STA': 'Stamina', 'PCL': 'Pitch Clutch',
         'H9L': 'H/9 Left', 'H9R': 'H/9 Right', 'K9L': 'K/9 Left', 'K9R': 'K/9 Right'}
FIELDING = ('ARM', 'ACC', 'FLD', 'REA')
HITTER_RATINGS = (*GROUPS['CON'], *GROUPS['PWR'], 'CLT', 'VIS', 'DIS', *GROUPS['RUN'], *GROUPS['DEF'], *GROUPS['BNT'])
PITCHER_RATINGS = (*GROUPS['H9'], *GROUPS['K9'], 'HR9', 'BB9', 'CTL', 'PCL', *GROUPS['STUFF'], *FIELDING)


def boosts(text):
    """'CON6 DEF1 REA4' as {rating: points}; a later entry replaces an earlier one."""
    result = {}
    for part in text.split():
        name = part.rstrip('0123456789')
        # H9 and K9 end in a digit of their own.
        if name in ('H', 'K'):
            name = part[:2]
        for rating in GROUPS.get(name, (name,)):
            result[rating] = int(part[len(name):])
    return result


@dataclass(frozen=True)
class Mod:
    id: int
    name: str
    group: int          # 0 hitting, 1 pitching
    category: int
    tier: int           # 0 Silver, 1 Gold, 2 Diamond
    needs: dict
    boosts: dict

    @property
    def text(self):
        return ', '.join(f'+{points} {rating}' for rating, points in self.boosts.items())


TIERS = ('Silver', 'Gold', 'Diamond')
TIER_LEVELS = (1, 3, 5)
CATEGORIES = (('Contact', 'Power', 'Fielding', 'Speed'), ('H/9', 'K/9', 'Control'))
BASE = (('BNT1', 'BNT3', 'BNT5'), ('PCL2 STUFF1', 'PCL5 STUFF3', 'PCL6 STA5 BRK5 ACC5 FLD5'))
# Needs: H hits, HR home runs, SB stolen bases, IP innings, K strikeouts.
MOD_TABLE = ((('Contact', '', 'CON3 VIS3 CLT3'), ('Power', '', 'PWR3 CLT3'),
              ('Fielding', '', 'DEF4 CLT3 RUN2'), ('Speed', '', 'RUN7 CLT3 DEF2'),
              ('H/9', '', 'H93'), ('K/9', '', 'K94'), ('Control', '', 'CTL4')),
             (('Contact', 'H10', 'CON6 VIS6 CLT6 PWR1 DEF1 RUN1'),
              ('Contact - Power', 'H8 HR3', 'CON5 VIS5 CLT5 PWR3 DEF1'),
              ('Contact - Speed', 'H8 SB2', 'CON5 VIS5 CLT5 RUN7 PWR1 DEF1'),
              ('Contact - Fielding', 'H8 IP45', 'CON5 VIS5 CLT5 DEF4 PWR1 RUN1'),
              ('Power', 'HR5', 'PWR6 CLT6 CON1 VIS1 DEF1 RUN1'),
              ('Power - Contact', 'H7 HR4', 'PWR5 CLT5 CON3 VIS2 DEF1 RUN1'),
              ('Power - Speed', 'HR4 SB2', 'PWR5 CLT5 RUN7 CON1 VIS1 DEF1'),
              ('Power - Fielding', 'HR4 IP45', 'PWR5 CLT5 DEF4 CON1 VIS1 RUN1'),
              ('Fielding', 'IP63', 'DEF9 CLT5 RUN4 CON1 PWR1 VIS1'),
              ('Fielding - Contact', 'H7 IP54', 'DEF7 CLT5 CON3 VIS3 PWR1 RUN1'),
              ('Fielding - Power', 'HR3 IP54', 'DEF7 CLT5 PWR3 VIS1 CON1 RUN1'),
              ('Fielding - Speed', 'SB2 IP54', 'DEF7 RUN7 CLT5 CON1 PWR1 VIS1'),
              ('Speed', 'SB8', 'RUN12 CLT5 DEF3 REA4 CON2 VIS2 PWR1'),
              ('Speed - Contact', 'H7 SB6', 'RUN10 CLT5 DEF2 REA3 CON3 VIS3 PWR1'),
              ('Speed - Power', 'HR3 SB6', 'RUN10 CLT5 DEF2 REA3 PWR3 CON1 VIS1'),
              ('Speed - Fielding', 'SB6 IP45', 'RUN10 CLT5 DEF4 REA5 CON2 VIS2 PWR1'),
              ('H/9', 'IP27', 'H96 PCL6 K91 CTL1'), ('H/9 - K/9', 'K25 IP24', 'H95 K93 CTL1'),
              ('H/9 - Control', 'IP27', 'H95 CTL3 K91'),
              ('K/9', 'K30 IP24', 'K98 H91 CTL1'), ('K/9 - H/9', 'K25 IP24', 'K96 H93'),
              ('K/9 - Control', 'K25 IP24', 'K96 CTL3 H91'),
              ('Control', 'IP27', 'CTL8 H91 K91'), ('Control - H/9', 'IP27', 'CTL6 H93'),
              ('Control - K/9', 'K25 IP24', 'CTL6 K93 H91')),
             (('Contact', 'H40', 'CON9 PWR2 VIS9 CLT9 DEF2 RUN2'),
              ('Contact - Power', 'H30 HR12', 'CON7 PWR5 VIS5 CLT7 DEF2 RUN2'),
              ('Contact - Speed', 'H30 SB8', 'CON7 PWR2 VIS7 CLT7 DEF2 RUN10'),
              ('Contact - Fielding', 'H30 IP150', 'CON7 PWR2 VIS7 CLT7 DEF6 RUN2'),
              ('Power', 'HR20', 'CON2 PWR9 VIS2 CLT8 DEF2 RUN2'),
              ('Power - Contact', 'H25 HR15', 'CON5 PWR7 VIS3 CLT7 DEF2 RUN2'),
              ('Power - Speed', 'HR15 SB8', 'CON2 PWR7 VIS2 CLT7 DEF2 RUN10'),
              ('Power - Fielding', 'HR15 IP150', 'CON2 PWR7 VIS2 CLT7 DEF6 RUN2'),
              ('Fielding', 'IP200', 'CON2 PWR2 VIS2 CLT7 DEF13 RUN5'),
              ('Fielding - Contact', 'H25 IP180', 'CON5 PWR2 VIS4 CLT7 DEF10 RUN2'),
              ('Fielding - Power', 'HR12 IP180', 'CON2 PWR5 VIS1 CLT7 DEF10 RUN2'),
              ('Fielding - Speed', 'SB8 IP180', 'CON2 PWR2 VIS2 CLT7 DEF10 REA11 BLK11 POP11 RUN10'),
              ('Speed', 'SB30', 'CON3 PWR2 VIS3 CLT7 DEF3 REA6 POP6 RUN20'),
              ('Speed - Contact', 'H25 SB25', 'CON5 PWR2 VIS5 CLT7 DEF2 REA5 POP5 RUN15'),
              ('Speed - Power', 'HR12 SB25', 'CON3 PWR5 VIS2 CLT7 DEF2 RUN15'),
              ('Speed - Fielding', 'SB25 IP150', 'CON3 PWR2 VIS3 CLT7 DEF6 REA8 POP8 RUN15'),
              ('H/9', 'IP90', 'H98 PCL8 K91 CTL2'), ('H/9 - K/9', 'K100 IP80', 'H96 K95 CTL2'),
              ('H/9 - Control', 'IP90', 'H96 CTL5 K92'),
              ('K/9', 'K120', 'K910 H92 CTL2'), ('K/9 - H/9', 'K100 IP80', 'K98 H95 CTL2'),
              ('K/9 - Control', 'K100 IP80', 'K98 CTL5 H91'),
              ('Control', 'IP90', 'CTL10 H92 K92'), ('Control - H/9', 'IP90', 'CTL8 H95 K92'),
              ('Control - K/9', 'K100 IP80', 'CTL8 K95 H91')))
NEEDS = {'H': ('Hits', ('hits',), 1), 'HR': ('Home Runs', ('home_runs',), 1), 'SB': ('Stolen Bases', ('stolen_bases',), 1),
         'IP': ('Innings', ('innings', 'pitching_innings_pitched'), 3), 'K': ('Strikeouts', ('pitching_strike_outs',), 1)}


def read_mods():
    mods = {}
    for tier, rows in enumerate(MOD_TABLE):
        for index, (name, needs, text) in enumerate(rows):
            head = name.split(' - ')[0]
            group = int(head in CATEGORIES[1])
            number = (tier + 1) * 100 + index + 1
            needs = {part.rstrip('0123456789'): int(part.lstrip('HRSBIPK')) for part in needs.split()}
            mods[number] = Mod(number, f'{TIERS[tier]} {name}', group, CATEGORIES[group].index(head), tier, needs,
                               boosts(f'{BASE[group][tier]} {text}'))
    return mods


MODS = read_mods()


# ---- Captains (showdd.io/captains, theshowbase.com/captains): one hitter and one pitcher per squad.
def plain(name):
    return unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower().replace('.', '').strip()


def names(text):
    return {plain(name) for name in text.replace('\n', ' ').split(',')}


CY_YOUNG = names('''Don Newcombe, Warren Spahn, Bob Turley, Early Wynn, Vern Law, Whitey Ford, Don Drysdale,
    Sandy Koufax, Dean Chance, Mike McCormick, Jim Lonborg, Bob Gibson, Denny McLain, Mike Cuellar, Tom Seaver,
    Jim Perry, Vida Blue, Ferguson Jenkins, Fergie Jenkins, Gaylord Perry, Steve Carlton, Jim Palmer, Catfish Hunter,
    Mike Marshall, Randy Jones, Sparky Lyle, Ron Guidry, Mike Flanagan, Bruce Sutter, Steve Stone, Rollie Fingers,
    Fernando Valenzuela, Pete Vuckovich, LaMarr Hoyt, John Denny, Willie Hernandez, Rick Sutcliffe, Bret Saberhagen,
    Dwight Gooden, Roger Clemens, Mike Scott, Steve Bedrosian, Frank Viola, Orel Hershiser, Mark Davis, Bob Welch,
    Doug Drabek, Tom Glavine, Dennis Eckersley, Greg Maddux, Jack McDowell, David Cone, Randy Johnson, Pat Hentgen,
    John Smoltz, Pedro Martinez, Barry Zito, Roy Halladay, Eric Gagne, Johan Santana, Chris Carpenter, Bartolo Colon,
    Brandon Webb, CC Sabathia, Jake Peavy, Cliff Lee, Tim Lincecum, Zack Greinke, Felix Hernandez, Justin Verlander,
    Clayton Kershaw, David Price, R.A. Dickey, Max Scherzer, Corey Kluber, Dallas Keuchel, Jake Arrieta, Rick Porcello,
    Blake Snell, Jacob deGrom, Shane Bieber, Trevor Bauer, Robbie Ray, Corbin Burnes, Sandy Alcantara, Gerrit Cole,
    Tarik Skubal, Chris Sale, Paul Skenes, Jacob Misiorowski, Cam Schlittler''')
HITS_210 = names('''Ty Cobb, Rogers Hornsby, George Sisler, Lou Gehrig, Tris Speaker, Nap Lajoie, Joe DiMaggio,
    Joe Medwick, Paul Waner, Lloyd Waner, Bill Terry, Al Simmons, Jimmie Foxx, Earle Combs, Charlie Gehringer,
    Chuck Klein, Heinie Manush, Stan Musial, George Kell, Tommy Davis, Hank Aaron, Tony Oliva, Roberto Clemente,
    Curt Flood, Felipe Alou, Matty Alou, Pete Rose, Joe Torre, Rod Carew, Ralph Garr, Dave Parker, Jim Rice,
    George Brett, Willie Wilson, Cecil Cooper, Robin Yount, Cal Ripken Jr., Wade Boggs, Don Mattingly, Tony Gwynn,
    Willie McGee, Kirby Puckett, Paul Molitor, Kenny Lofton, Lance Johnson, Ellis Burks, Alex Rodriguez, Derek Jeter,
    Craig Biggio, Dante Bichette, Todd Helton, Darin Erstad, Johnny Damon, Ichiro Suzuki, Ichiro, Vernon Wells,
    Albert Pujols, Juan Pierre, Michael Young, Miguel Tejada, Jimmy Rollins, Matt Holliday, Magglio Ordonez,
    Dustin Pedroia, Adrian Gonzalez, Jacoby Ellsbury, Jose Altuve, Mookie Betts, Charlie Blackmon, Ronald Acuna Jr.,
    Freddie Freeman, Bobby Witt Jr., Hanley Ramirez''')
CLUB_30_30 = names('''Ken Williams, Willie Mays, Hank Aaron, Bobby Bonds, Tommy Harper, Dale Murphy, Joe Carter,
    Eric Davis, Darryl Strawberry, Howard Johnson, Jose Canseco, Barry Bonds, Ron Gant, Sammy Sosa, Dante Bichette,
    Barry Larkin, Ellis Burks, Raul Mondesi, Jeff Bagwell, Larry Walker, Alex Rodriguez, Shawn Green, Preston Wilson,
    Bobby Abreu, Jose Cruz Jr., Vladimir Guerrero, Alfonso Soriano, Carlos Beltran, David Wright, Jimmy Rollins,
    Brandon Phillips, Grady Sizemore, Hanley Ramirez, Ian Kinsler, Matt Kemp, Jacoby Ellsbury, Ryan Braun, Mike Trout,
    Mookie Betts, Jose Ramirez, Christian Yelich, Ronald Acuna Jr., Cedric Mullins, Bobby Witt Jr., Francisco Lindor,
    Julio Rodriguez, Shohei Ohtani, Kyle Tucker, Corbin Carroll, Juan Soto, Jazz Chisholm Jr., Elly De La Cruz,
    CJ Abrams''')
SAVES_45 = names('''Dave Righetti, Bruce Sutter, Dennis Eckersley, Bobby Thigpen, Lee Smith, Randy Myers, Rod Beck,
    Bryan Harvey, Duane Ward, Jose Mesa, Trevor Hoffman, Jeff Shaw, Mariano Rivera, Robb Nen, Eric Gagne, John Smoltz,
    Kazuhiro Sasaki, Jason Isringhausen, Francisco Cordero, Francisco Rodriguez, Chad Cordero, Bob Wickman,
    Jose Valverde, Brian Wilson, Craig Kimbrel, John Axford, Jim Johnson, Fernando Rodney, Rafael Soriano, Greg Holland, Mark Melancon,
    Trevor Rosenthal, Jeurys Familia, Zack Britton, Zach Britton, Kenley Jansen, Alex Colome, Edwin Diaz,
    Emmanuel Clase, Ryan Helsley, Armando Benitez, Antonio Alfonseca, Tom Gordon, Eddie Guardado, Bobby Jenks''')
SERIES_MVP = names('''Johnny Podres, Don Larsen, Lew Burdette, Bob Turley, Larry Sherry, Bobby Richardson, Whitey Ford,
    Ralph Terry, Sandy Koufax, Bob Gibson, Frank Robinson, Mickey Lolich, Donn Clendenon, Brooks Robinson,
    Roberto Clemente, Gene Tenace, Reggie Jackson, Rollie Fingers, Pete Rose, Johnny Bench, Bucky Dent, Willie Stargell,
    Mike Schmidt, Ron Cey, Pedro Guerrero, Steve Yeager, Darrell Porter, Rick Dempsey, Alan Trammell, Bret Saberhagen,
    Ray Knight, Frank Viola, Orel Hershiser, Dave Stewart, Jose Rijo, Jack Morris, Pat Borders, Paul Molitor,
    Tom Glavine, John Wetteland, Livan Hernandez, Scott Brosius, Mariano Rivera, Derek Jeter, Randy Johnson,
    Curt Schilling, Troy Glaus, Josh Beckett, Manny Ramirez, Jermaine Dye, David Eckstein, Mike Lowell, Cole Hamels,
    Hideki Matsui, Edgar Renteria, David Freese, Pablo Sandoval, David Ortiz, Madison Bumgarner, Salvador Perez,
    Ben Zobrist, George Springer, Steve Pearce, Stephen Strasburg, Corey Seager, Jorge Soler, Jeremy Pena,
    Freddie Freeman, Yoshinobu Yamamoto, William Contreras''')
BATTING_TITLE = names('''Nap Lajoie, Honus Wagner, Ty Cobb, Tris Speaker, Rogers Hornsby, George Sisler, Babe Ruth,
    Harry Heilmann, Paul Waner, Lefty O'Doul, Bill Terry, Al Simmons, Jimmie Foxx, Chuck Klein, Lou Gehrig,
    Arky Vaughan, Luke Appling, Joe Medwick, Charlie Gehringer, Ernie Lombardi, Joe DiMaggio, Johnny Mize, Ted Williams, Pete Reiser,
    Stan Musial, Lou Boudreau, Dixie Walker, Phil Cavarretta, Mickey Vernon, Harry Walker, Jackie Robinson, George Kell,
    Billy Goodman, Ferris Fain, Carl Furillo, Willie Mays, Bobby Avila, Al Kaline, Richie Ashburn, Hank Aaron,
    Mickey Mantle, Harvey Kuenn, Dick Groat, Pete Runnels, Roberto Clemente, Norm Cash, Tommy Davis, Carl Yastrzemski,
    Tony Oliva, Frank Robinson, Matty Alou, Pete Rose, Rod Carew, Rico Carty, Alex Johnson, Joe Torre, Billy Williams,
    Ralph Garr, Bill Madlock, George Brett, Dave Parker, Fred Lynn, Keith Hernandez, Bill Buckner, Carney Lansford,
    Al Oliver, Willie Wilson, Wade Boggs, Tony Gwynn, Don Mattingly, Willie McGee, Tim Raines, Kirby Puckett,
    Julio Franco, Terry Pendleton, Edgar Martinez, Gary Sheffield, Andres Galarraga, John Olerud, Paul O'Neill,
    Alex Rodriguez, Frank Thomas, Larry Walker, Bernie Williams, Nomar Garciaparra, Todd Helton, Ichiro Suzuki, Ichiro,
    Barry Bonds, Manny Ramirez, Albert Pujols, Bill Mueller, Derrek Lee, Michael Young, Freddy Sanchez, Joe Mauer,
    Matt Holliday, Magglio Ordonez, Chipper Jones, Hanley Ramirez, Josh Hamilton, Carlos Gonzalez, Miguel Cabrera,
    Jose Reyes, Buster Posey, Michael Cuddyer, Justin Morneau, Jose Altuve, Dee Gordon, DJ LeMahieu, Charlie Blackmon,
    Mookie Betts, Christian Yelich, Tim Anderson, Juan Soto, Yuli Gurriel, Trea Turner, Luis Arraez, Jeff McNeil,
    Yandy Diaz, Bobby Witt Jr., Aaron Judge, Gabriel Moreno''')
LCS_MVP = names('''Dusty Baker, Steve Garvey, Manny Trillo, Burt Hooton, Darrell Porter, Gary Matthews, Ozzie Smith,
    Mike Scott, Jeffrey Leonard, Orel Hershiser, Will Clark, Rob Dibble, Randy Myers, Steve Avery, John Smoltz,
    Curt Schilling, Mike Devereaux, Javy Lopez, Livan Hernandez, Sterling Hitchcock, Eddie Perez, Mike Hampton,
    Craig Counsell, Benito Santiago, Ivan Rodriguez, Albert Pujols, Roy Oswalt, Jeff Suppan, Matt Holliday, Cole Hamels,
    Ryan Howard, Cody Ross, David Freese, Marco Scutaro, Michael Wacha, Madison Bumgarner, Daniel Murphy, Javier Baez,
    Jon Lester, Chris Taylor, Justin Turner, Cody Bellinger, Howie Kendrick, Corey Seager, Eddie Rosario, Bryce Harper,
    Ketel Marte, Tommy Edman, Shohei Ohtani, Freddy Peralta, Frank White, Graig Nettles, Fred Lynn, Mike Boddicker,
    Kirk Gibson, George Brett, Marty Barrett, Gary Gaetti, Dennis Eckersley, Rickey Henderson, Dave Stewart,
    Kirby Puckett, Roberto Alomar, Bernie Williams, Marquis Grissom, David Wells, Orlando Hernandez, David Justice,
    Andy Pettitte, Adam Kennedy, Mariano Rivera, David Ortiz, Paul Konerko, Placido Polanco, Josh Beckett, Matt Garza,
    CC Sabathia, Josh Hamilton, Nelson Cruz, Delmon Young, Koji Uehara, Lorenzo Cain, Alcides Escobar, Andrew Miller,
    Justin Verlander, Jackie Bradley Jr., Jose Altuve, Randy Arozarena, Yordan Alvarez, Jeremy Pena, Adolis Garcia,
    Giancarlo Stanton, Vladimir Guerrero Jr.''')


@dataclass(frozen=True)
class Captain:
    text: str                   # "... Can Boost..."
    eligible: object            # card record -> whether he is boosted
    needs: tuple
    boosts: tuple


def tiers(needs, *steps):
    return needs, tuple(boosts(step) for step in steps)


def by_name(group, hitters=False, pitchers=False):
    return lambda card: (plain(card['name']) in group and not (hitters and not card['is_hitter'])
                         and not (pitchers and card['is_hitter']))


# (name, series) of the captains whose group isn't their own club.
SPECIAL_CAPTAINS = {(plain(name), series): Captain(text, eligible, *tiers(needs, *steps))
                    for name, series, text, eligible, needs, *steps in (
    ('Roger Clemens', 'Captain', 'Players who have won a Cy Young Award.',
     by_name(CY_YOUNG, pitchers=True), (3, 5, 7),
     'K95 PCL5 STA1', 'K910 PCL10 STA3', 'K915 PCL15 STA5'),
    ('Maikel Garcia', 'Captain', 'Players from Venezuela.',
     lambda card: card['born'] == 'Venezuela', (6, 11, 16),
     'PWR5 VIS5 H9L10', 'PWR15 VIS15 H9L15', 'PWR40 VIS40 H9L25'),
    ('Freddie Freeman', 'Captain', 'Players who have tallied 210 or more hits in one season.',
     by_name(HITS_210, hitters=True), (5, 9, 13),
     'PWR5 SPD5 FLD5', 'PWR10 SPD10 FLD10', 'PWR25 SPD25 FLD25'),
    ('Mookie Betts', 'Captain', 'Hitters who have tallied 30+ home runs and 30+ stolen bases in the same season.',
     by_name(CLUB_30_30, hitters=True), (4, 8, 12),
     'CON5 VIS5 FLD10', 'CON10 VIS10 FLD15', 'CON15 VIS15 FLD20'),
    ('Javier Baez', 'Captain', 'Players from Puerto Rico.',
     lambda card: card['born'] == 'Puerto Rico', (5, 9, 13),
     'CON10 PWR10', 'CON20 PWR20', 'CON40 PWR40'),
    ('Craig Kimbrel', 'Captain', 'Pitchers who have tallied 45 or more saves in one season.',
     by_name(SAVES_45, pitchers=True), (3, 6, 9),
     'STA5 PCL5 H95', 'STA10 PCL10 H910', 'STA15 PCL15 H940'),
    ('Munetaka Murakami', '2026 Topps Chrome Update Series Baseball', 'Hitters with both 90+ Power vs. Right and Power vs. Left.',
     lambda card: card['is_hitter'] and card['power_left'] >= 90 and card['power_right'] >= 90, (5, 9, 13),
     'CON5 FLD10 SPD10', 'CON10 FLD15 SPD15', 'CON15 FLD20 SPD20'),
    ('Ken Griffey Jr.', '2026 Topps Chrome Update Series Baseball', 'Hitters with 85+ Speed.',
     lambda card: card['is_hitter'] and card['speed'] >= 85, (5, 9, 13),
     'PWR5 VIS5 FLD10', 'PWR10 VIS10 FLD15', 'PWR15 VIS15 FLD20'),
    ('Aaron Judge', '2026 Topps Chrome Update Series Baseball', 'Hitters with 85+ Fielding.',
     lambda card: card['is_hitter'] and card['fielding_ability'] >= 85, (5, 9, 13),
     'CON5 VIS5 SPD10', 'CON10 VIS10 SPD15', 'CON15 VIS15 SPD20'),
    ('Troy Glaus', 'Captain', 'Players who have won a World Series MVP Award.',
     by_name(SERIES_MVP), (5, 10, 15),
     'PWR5 CLT5 H9R10', 'PWR10 CLT10 H9R15', 'PWR15 CLT15 H9R20'),
    ('Ray Dandridge', 'Captain', 'Players whose card is from a year prior to 1970.',
     lambda card: (card['series_year'] or 9999) < 1970, (8, 13, 18),
     'FLD3 SPD3 H93', 'FLD5 SPD5 H95', 'FLD20 SPD20 H920'),
    ('Justin Morneau', 'Captain', 'Hitters who have won an AL or NL batting title.',
     by_name(BATTING_TITLE, hitters=True), (5, 9, 13),
     'PWR5 VIS5 CLT5', 'PWR10 VIS10 CLT10', 'PWR15 VIS15 CLT15'),
    ('Rafael Palmeiro', 'Captain', 'Players who bat or throw left-handed.',
     lambda card: 'L' in (card['bat_hand'], card['throw_hand']), (10, 15, 20),
     'CONR5 PWRR5 VIS5 SPD5', 'CONR10 PWRR10 VIS10 SPD10', 'CONR15 PWRR15 VIS15 SPD15'),
    ('Ketel Marte', 'Captain', 'Players who have won an ALCS or NLCS MVP Award.',
     by_name(LCS_MVP), (8, 13, 18),
     'VIS5 CLT5 FLD10 H9L10', 'VIS10 CLT10 FLD15 H9L15', 'VIS15 CLT15 FLD20 H9L20'),
    ('Carlos Correa', 'Captain', 'Players who bat and throw right-handed.',
     lambda card: card['bat_hand'] == card['throw_hand'] == 'R', (10, 15, 20),
     'CONL5 PWRL5 VIS5 SPD5', 'CONL10 PWRL10 VIS10 SPD10', 'CONL15 PWRL15 VIS15 SPD15'),
    ('William Contreras', '2026 Postseason', '2026 Postseason series players.',
     lambda card: card['series'] == '2026 Postseason', (5, 10, 15),
     'CON3 H93', 'CON5 H95', 'CON8 H98'),
    ('Cool Papa Bell', 'The Negro Leagues', 'Players from the Negro Leagues Series.',
     lambda card: card['series'] == 'The Negro Leagues', (3, 5, 8),
     'PWR3 CLT3 PCL3', 'PWR5 CLT5 PCL5', 'PWR8 CLT8 PCL8'))}
# The two Team Affinity captains of every club: his 99 Jolt card.
CLUB_CAPTAINS = names('''Corey Kluber, Fred McGriff, Eric Gagne, Chase Headley, Mike Cameron, Larry Walker, Corbin Burnes,
    Rob Dibble, Lee Smith, Pedro Martinez, Mike Moustakas, Jason Giambi, Roberto Clemente, Yu Darvish, Wally Joyner,
    Vida Blue, Ubaldo Jimenez, Tom Seaver, Terry Pendleton, Ted Simmons, Steve Carlton, Ryne Sandberg, Roger Clemens,
    Rich Gossage, Rafael Palmeiro, Paul O'Neill, Mike Piazza, Matt Carpenter, Luis Gonzalez, Justin Morneau,
    Juan Marichal, Jose Bautista, Johan Santana, Jim Thome, Jered Weaver, Jeff Suppan, Jeff Bagwell, Jake Arrieta,
    Harold Baines, Hank Greenberg, Hal Newhouser, Greg Maddux, Gil Hodges, Gaylord Perry, Gary Sheffield,
    Drew Rasmussen, Derek Jeter, Dennis Eckersley, David Ortiz, Darren O'Day, Cliff Lee, Chili Davis, Chase Utley,
    CC Sabathia, Billy Wagner, Bert Blyleven, Andy Pettitte, Andre Dawson, Al Leiter, Adam Jones''')
CLUB_TIERS = tuple(tiers((5, 8, 10), *(row.format(n) for n in (5, 8, 10))) for row in ('CON{0} PWR{0}', 'H9{0} K9{0}'))


def captain_of(card):
    """The Captain a card is, or None."""
    source = card.imported
    if source is None:
        return None
    key = plain(source['name'])
    if source['series'] == 'Jolt' and key in CLUB_CAPTAINS:
        club = source['team']
        return Captain(f'{club} players', lambda other: other['team'] == club, *CLUB_TIERS[card.position == 0])
    # A series of the same name may hold his other cards too: Bell's captain is the 87.
    if key == 'cool papa bell' and source['ovr'] != 87:
        return None
    return SPECIAL_CAPTAINS.get((key, source['series']))


def record_of(dd, card):
    """The card's theshow.com record; a disc Live card is described from its own row and his other cards. So is what a
    shop edition's record leaves out."""
    record = card.imported or {}
    if 'born' in record:
        return record
    fields = card.fields()
    return dict(name=f'{card.first} {card.last}', series='Live', series_year=2026, is_hitter=card.position > 0,
                born=dd.birthplaces().get(card.player_id, ''), team=dd.team_names().get(card.team), **card.hands(),
                power_left=fields['power_left'], power_right=fields['power_right'], speed=fields['speed'],
                fielding_ability=fields['fielding_ability']) | record


SIDES = {'hitter': ('lineup',), 'pitcher': ('starters', 'relief')}
SQUAD = {'lineup': lambda card: card.position > 0, 'bench': lambda card: card.position > 0,
         'starters': lambda card: card.starter, 'relief': lambda card: card.position == 0 and not card.starter}


def squad_items(squad, groups=tuple(SQUAD)):
    return [row[0] if group == 'lineup' else row for group in groups for row in squad[group]]


def assigned(squad, side):
    """The squad's captain on that side. One who was moved out of the lineup or the pitching staff doesn't count."""
    item = squad.get('captains', {}).get(side, 0)
    return item if item in squad_items(squad, SIDES[side]) else 0


def is_captain(squad, item):
    """The menus' captain="1": the assigned captain, who gets the C, the gold frame and "Unassign as Hitting Captain"
    ([ONLINE.CAPTCARD.captain] == 1). Being able to be one doesn't count."""
    return int(item in (assigned(squad, side) for side in SIDES))


def reach(dd, captain, squad):
    """The squad's eligible cards and how many tiers they activate."""
    eligible = {item for item in squad_items(squad) if captain.eligible(record_of(dd, dd.cards[item]))}
    return eligible, sum(len(eligible) >= need for need in captain.needs)


def captain_boosts(dd, squad):
    result = {}
    for side in SIDES:
        item = assigned(squad, side)
        captain = captain_of(dd.cards[item]) if item else None
        if captain is None:
            continue
        eligible, tier = reach(dd, captain, squad)
        if tier:
            for other in eligible:
                row = result.setdefault(other, {})
                for rating, points in captain.boosts[tier - 1].items():
                    row[rating] = row.get(rating, 0) + points
    return result


# ---- A card with its gains
@dataclass(frozen=True)
class Growth:
    xp: int = 0
    level: int = 0
    mod: Mod | None = None
    captained: bool = False
    boosts: tuple = ()

    def fields(self, fields):
        """Raise the ratings of a card's reply in place."""
        for rating, points in self.boosts:
            for name in RATING[rating][0]:
                if fields.get(name):
                    fields[name] = raised(rating, fields[name], points)
        for name in ('rank', 'new_rank'):
            fields[name] = max(fields[name], min(99, fields[name] + self.level))
        fields.update(seq_level=self.level, captained=0 if self.captained else -1, pxp=self.xp,
                      cur_pxp_level=self.level, next_pxp_level=min(self.level + 1, len(LEVELS)))
        if self.level:
            # "1/1" on the frame: in which place this player got the card there, and how many players did. Nobody else
            # plays here.
            fields.update(has_seq=1, my_sequence=1, sequence=1)

    def attributes(self, row):
        row = bytearray(row)
        for rating, points in self.boosts:
            for index in RATING[rating][1]:
                # Past the pitches he throws, and a hitter's pitching, stay 0.
                if row[index]:
                    row[index] = raised(rating, row[index], points)
        row[3] = max(row[3], min(99, row[3] + self.level))
        return bytes(row)


def raised(rating, value, points):
    return max(value, min(125 if rating in UP_TO_125 else 99, value + points))


def level_of(xp):
    return sum(xp >= need for need in LEVELS)


def saved(state, item):
    return state.get('card_growth', {}).get(str(item), {})


def growth(state, card, captain=None):
    row = saved(state, card.item)
    xp = row.get('xp', 0)
    level = level_of(xp)
    mod = MODS.get(row.get('mod'))
    total = dict(mod.boosts) if mod else dict.fromkeys(HITTER_RATINGS if card.position else PITCHER_RATINGS, level)
    for rating, points in (captain or {}).items():
        total[rating] = total.get(rating, 0) + points
    return Growth(xp, level, mod, bool(captain), tuple((key, points) for key, points in total.items() if points))


# ---- The game's stats: a player's two rows in the game report are the title's own numbered stats (PLAYER_STAT,
# main+0x48e1c0) in order, without the monthly, series and streak ones. They fit a real report: two strikeouts, the
# shortstop's assist, the catcher's two putouts. STAT_NAMES: what the missions call them.
BATTING_ROW = '''at_bats at_bats_rhp at_bats_lhp at_bats_home at_bats_away hits hits_rhp hits_lhp runs runs_batted_in
    strike_outs total_bases extra_base_hits total_plate_appearances assists put_outs innings games at_bats_rsp hits_rsp
    hits_home hits_away doubles triples home_runs home_runs_rhp home_runs_lhp home_runs_home home_runs_away
    runs_batted_in_rhp runs_batted_in_lhp runs_batted_in_rsp runs_batted_in_home runs_batted_in_away strike_outs_rhp
    strike_outs_lhp base_on_balls intentional_base_on_balls hit_by_pitch sacrifice_flies sacrifice_hits
    grounded_double_play errors stat_175 stolen_bases caught_stealing'''.split()
PITCHING_ROW = ['pitching_' + name for name in '''at_bats at_bats_rhb at_bats_lhb at_bats_rsp hits hits_rhb hits_lhb
    hits_rsp runs earned_runs earned_runs_home earned_runs_away strike_outs strike_outs_home strike_outs_away
    strike_outs_rhb strike_outs_lhb strike_outs_rsp total_batters_faced innings_pitched innings_pitched_home
    innings_pitched_away games games_home games_away games_started completed_games shut_outs quality_starts wins
    wins_home wins_away losses losses_home losses_away saves saves_home saves_away blown_saves holds home_runs
    base_on_balls wild_pitches hit_batsmen'''.split()]
STAT_NUMBERS = dict(zip(BATTING_ROW + PITCHING_ROW, (
    *range(97, 116), 121, 122, 123, 129, 133, *range(137, 142), *range(147, 152), 155, 156, 159, *range(162, 167), 173,
    175, 176, 179, *range(25), *range(27, 34), 37, 38, 39, 43, 44, 45, 50, 53, 59, 62, 71, 72)))
STAT_NAMES = {'plate_appearances': 'total_plate_appearances', 'rbi': 'runs_batted_in', 'walks': 'base_on_balls',
              'strikeouts': 'pitching_strike_outs', 'pitching_outs': 'pitching_innings_pitched',
              'wins': 'pitching_wins', 'pitched': 'pitching_games'}


# ---- Games
def card_xp(stats, rate):
    """PXP of one card's game; `rate` is the difficulty in tenths."""
    get = lambda key: stats.get(key, 0)
    events = dict(stats, singles=max(0, get('hits') - get('doubles') - get('triples') - get('home_runs')))
    # In thirds, as an inning pays per out.
    points = sum(events.get(key, 0) * value * (1 if key == 'pitching_innings_pitched' else 3)
                 for rates in PXP for key, value in rates.items())
    return points * rate // 30


def winner(report, side):
    """The side that won a game; whoever leaves one early loses it. `side` is the user's."""
    other = 'home' if side == 'away' else 'away'
    if report['outcome'] != 'FINISHED':
        return side if report['outcome'] == 'QUIT_ON' else other
    runs = {team: report['totals'][team]['runs'] for team in (side, other)}
    return max(runs, key=runs.get) if len(set(runs.values())) == 2 else None


def mark_pxp(dd, report, side, items):
    """Work out the PXP of each of the squad's cards and note it in the report, where the PXP missions read it."""
    import dd_quest
    rows = {int(item): row for item, row in report.get('card_stats', {}).get(side, {}).items()
            if int(item) in items and row.get('stats')}
    won = winner(report, side) == side
    skill = dd_quest.reported_skill(report, dd_quest.ROOKIE_SKILL)
    rate = SKILL_RATES[skill - dd_quest.ROOKIE_SKILL]
    appearances = sum(row['stats'].get('total_plate_appearances', 0) for row in rows.values())
    for row in rows.values():
        row['pxp'] = card_xp(row['stats'], rate) if won or appearances >= MINIMUM_PLATE_APPEARANCES else 0
    return rows


def game_line(stats):
    """'2-4, HR, 3 RBI' or '6.1 IP, 4 H, 1 ER, 8 K'."""
    get = lambda key: stats.get(key, 0)
    if get('pitching_games'):
        outs = get('pitching_innings_pitched')
        return (f"{outs // 3}.{outs % 3} IP, {get('pitching_hits')} H, {get('pitching_earned_runs')} ER, "
                f"{get('pitching_strike_outs')} K")
    extras = ((get(key), name) for key, name in (('doubles', '2B'), ('triples', '3B'), ('home_runs', 'HR'),
                                                 ('runs_batted_in', 'RBI'), ('runs', 'R'), ('base_on_balls', 'BB'),
                                                 ('stolen_bases', 'SB')))
    return ', '.join((f"{get('hits')}-{get('at_bats')}",
                      *(name if count == 1 else f'{count} {name}' for count, name in extras if count)))


def pitcher_record(stats, letter):
    if letter == 'S':
        return stats.get('pitching_saves', 0)
    runs, outs = stats.get('pitching_earned_runs', 0), stats.get('pitching_innings_pitched', 0)
    era = average(27 * runs, outs, 2) if outs else 'INF' if runs else '0.00'
    # The home and away counts: a report's `wins` is left out when the score doesn't show the win.
    wins, losses = (stats.get(f'pitching_{key}_home', 0) + stats.get(f'pitching_{key}_away', 0)
                    for key in ('wins', 'losses'))
    return f'{wins}-{losses}, {era}'


def decisions(dd, state, report, side):
    """The pitchers' line of a game as SDS words it: "W: Andrew Heaney (2-0, 9.95), L: Babe Ruth (2-1, 3.29)". The
    user's cards show the record they have by now, the CPU's the one of this game."""
    parts = []
    for letter, key in (('W', 'pitching_wins'), ('L', 'pitching_losses'), ('S', 'pitching_saves')):
        for team, rows in report.get('card_stats', {}).items():
            for item, row in rows.items():
                stats, card = row.get('stats', {}), dd.cards.get(int(item))
                if card and (stats.get(key + '_home') or stats.get(key + '_away')):
                    if team == side:
                        stats = state['card_growth'].get(str(item), {}).get('stats', stats)
                    parts.append(f'{letter}: {card.first} {card.last} ({pitcher_record(stats, letter)})')
    return ', '.join(parts)


def record_game(dd, state, report, side, items):
    """Add the game to its cards' PXP and stats."""
    rows = dict(state.get('card_growth', {}))
    popup = []
    for item, game in mark_pxp(dd, report, side, items).items():
        if not game['stats'].get('games') and not game['stats'].get('pitching_games'):
            continue            # he stayed on the bench
        row = dict(rows.get(str(item), {}))
        stats = dict(row.get('stats', {}))
        for key, value in game['stats'].items():
            stats[key] = stats.get(key, 0) + value
        before = row.get('xp', 0)
        row.update(xp=before + game['pxp'], stats=stats)
        reached = range(level_of(before) + 1, level_of(row['xp']) + 1)
        if reached:
            row['reached'] = {**row.get('reached', {}), **dict.fromkeys(map(str, reached), int(time.time()))}
        rows[str(item)] = row
        if game['pxp']:
            popup.append(dict(item=item, before=before, after=row['xp'], line=game_line(game['stats'])))
    state['card_growth'] = rows
    if line := decisions(dd, state, report, side):
        state['decisions'] = {**state.get('decisions', {}), report['game_uuid']: line}
    state['levelups'] = sorted(popup, key=lambda row: (level_of(row['before']) == level_of(row['after']),
                                                       row['before'] - row['after']))


# ---- Replies
ROUTES = {'inventory.equip_item_mod', 'inventory.quick_sell', 'program.view_pxp_cards', 'arena_team.get_levelups',
          'arena_team.clear_levelups', 'arena_captains.info', 'arena_captains.info2', 'arena_squad.assign_captain'}
RARITY = (2, 3, 4)          # Silver, Gold, Diamond


def have(row, need):
    _, keys, scale = NEEDS[need]
    return sum(row.get('stats', {}).get(key, 0) for key in keys) // scale


def unlocked(row, mod):
    return level_of(row.get('xp', 0)) >= TIER_LEVELS[mod.tier] and all(have(row, need) >= count
                                                                       for need, count in mod.needs.items())


def level_rows(node, player, xp):
    """The five Parallel levels: what each takes and how full it is. "... to the next Parallel" is `next_pxp_at` on a
    small card and worked out from `pxp_req` on the card page."""
    player.set('next_pxp_at', str(LEVELS[min(level_of(xp), len(LEVELS) - 1)] - min(xp, LEVELS[-1])))
    parent = node(player, 'pxp_levels')
    floor = 0
    for need in LEVELS:
        node(parent, 'level', pxp_req=need, pxp_pct=max(0, min(100, 100 * (xp - floor) // (need - floor))))
        floor = need


def mod_rows(node, response, card, row):
    """itemMods (main+0xa944d8): group 0 hitting, 1 pitching; in a category, rarity 0 is Diamond and 2 Silver."""
    root = node(response, 'itemMods')
    for group, categories in enumerate(CATEGORIES):
        holder = node(root, 'ModGroup')
        mine = group == int(card.position == 0)
        for category, name in enumerate(categories):
            mods = [mod for mod in MODS.values() if mod.group == group and mod.category == category]
            best = max((mod.tier + 1 for mod in mods if mine and unlocked(row, mod)), default=0)
            parent = node(holder, 'category', name=name, highest_tier=best)
            for tier in (2, 1, 0):
                rarity = node(parent, 'rarity', id=RARITY[tier], fresh_tier_anim=0)
                for mod in mods:
                    if mod.tier != tier or not mine:
                        continue
                    ready = unlocked(row, mod)
                    item = node(rarity, 'item', id=mod.id, name=mod.name, description=mod.text, rarity_id=RARITY[tier],
                                texture_name='', is_discovered=1, qualified=int(ready),
                                is_equipped=int(row.get('mod') == mod.id))
                    # "120/500 PXP", "3/10 Hits".
                    conditions = node(node(item, 'mission', name=mod.name), 'stat_conditions')
                    node(conditions, 'stat_condition', display='PXP', progress_max=LEVELS[TIER_LEVELS[tier] - 1],
                         progress_current=min(row.get('xp', 0), LEVELS[TIER_LEVELS[tier] - 1]))
                    for need, count in mod.needs.items():
                        node(conditions, 'stat_condition', display=NEEDS[need][0], progress_max=count,
                             progress_current=min(count, have(row, need)))
    xp_help = node(root, 'xp_help', offline_xp='1.0', online_xp='1.5')
    parent = node(xp_help, 'mults')
    for name, rate in zip(SKILL_NAMES, SKILL_RATES):
        node(parent, 'mult', name=name, value=f'{rate / 10:.1f}')
    parent = node(xp_help, 'earns')
    for key, value in PXP[card.position == 0].items():
        node(parent, 'earn', name=key.replace('pitching_', '').replace('_', ' ').title(), value=value)


def average(top, bottom, digits=3):
    """'.333', '1.000', '2.45'; a dash while there is nothing to divide."""
    if not bottom:
        return '-'
    text = f'{top / bottom:.{digits}f}'
    return text[1:] if digits == 3 and text.startswith('0.') else text


def stat_list(stats):
    """Every stat of the card page by its number in the title's list, with the ones worked out from the counts."""
    get = lambda key: stats.get(key, 0)
    values = {number: get(name) for name, number in STAT_NUMBERS.items()}
    ab, h, tb, bb, hbp = (get(key) for key in ('at_bats', 'hits', 'total_bases', 'base_on_balls', 'hit_by_pitch'))
    pa, hr, sb, cs = (get(key) for key in ('total_plate_appearances', 'home_runs', 'stolen_bases', 'caught_stealing'))
    on, chances = h + bb + hbp, ab + bb + hbp + get('sacrifice_flies')
    plays = get('assists') + get('put_outs')
    walks_and_steals = tb + bb + hbp + sb
    outs_made = ab - h + cs + get('grounded_double_play')
    sacrifices = get('sacrifice_flies') + get('sacrifice_hits')
    ops = average(on * ab + tb * chances, ab * chances)
    values.update({
        113: f"{get('innings') // 3}.{get('innings') % 3}", 181: average(h, ab), 192: average(tb, ab),
        193: average(on, chances), 194: ops, 195: average(plays, plays + get('errors')), 196: average(sb, sb + cs),
        197: average((h + bb) * tb, ab + bb, 1), 198: average(tb - h, ab), 199: average(tb - h + bb + sb - cs, ab),
        200: average(ab, hr, 1), 201: average(bb, pa), 202: average(bb, get('strike_outs'), 2),
        203: average(walks_and_steals + sacrifices, outs_made + sacrifices), 205: average(walks_and_steals, outs_made),
        207: average(tb * on, ab * chances), 208: average(hr + tb + get('runs_batted_in'), ab),
        209: f"{tb + get('runs') + get('runs_batted_in') + sb + bb / 2:.1f}", 210: average(2 * hr * sb, hr + sb, 1),
        211: average(tb, h, 2), 213: f'{0.3 * sb - 0.6 * cs:.1f}', 214: average(27 * plays, get('innings'), 2),
        223: average(get('strike_outs'), pa), 224: average(bb, pa)})
    ab, h, hr, bb, k, outs = (get('pitching_' + key) for key in ('at_bats', 'hits', 'home_runs', 'base_on_balls',
                                                                 'strike_outs', 'innings_pitched'))
    values.update({
        19: f'{outs // 3}.{outs % 3}', 80: average(h, ab), 84: average(27 * get('pitching_earned_runs'), outs, 2),
        90: average(get('pitching_wins'), get('pitching_wins') + get('pitching_losses')), 91: average(3 * (h + bb), outs, 2),
        94: average(3 * (k + bb), outs, 2), 95: average(h - hr, ab - k - hr), 96: average(27 * k, outs, 2),
        216: average(27 * bb, outs, 2), 217: average(27 * h, outs, 2), 218: average(27 * hr, outs, 2),
        219: average(k, bb, 2), 220: average(k, get('pitching_total_batters_faced'))})
    return values


def stat_rows(node, response, row):
    """The card's stats against the CPU (player_stats_cpu, main+0xa945ac): the menus look a stat up by its number,
    [DATA_STATS_ADV.s[PLAYER_STAT.HOME_RUNS].v], so the list holds all 226."""
    values = stat_list(row.get('stats', {}))
    parent = node(response, 'player_stats_cpu')
    for number in range(226):
        node(parent, 's', v=values.get(number, '-'))


def club_name(dd):
    team = dd.state['team']
    return f"{team['location']} {team['name']}"


def detail(dd, node, response, player, card):
    """What the card screen shows besides the card: levels, Mods and stats."""
    row = saved(dd.state, card.item)
    xp = row.get('xp', 0)
    level_rows(node, player, xp)
    # "First to reach" each Parallel: nobody else plays here.
    first = node(player, 'top_players')
    for level in range(1, len(LEVELS) + 1):
        reached = row.get('reached', {}).get(str(level))
        node(first, 'top_player', name=club_name(dd) if reached else '',
             date=time.strftime('%m/%d/%Y', time.localtime(reached)) if reached else '')
    mod_rows(node, response, card, row)
    stat_rows(node, response, row)
    import dd_hub
    dd_hub.locations(dd, node, response, card)


def equip(dd, item, number):
    from dd_economy import DDRequestError
    row = saved(dd.state, item)
    mod = MODS.get(number)
    if mod is None or mod.group != int(dd.cards[item].position == 0) or not unlocked(row, mod):
        raise DDRequestError('This Mod is not unlocked.')
    row = dict(row)
    if row.get('mod') == number:
        del row['mod']
    else:
        row['mod'] = number
    dd.save(dict(dd.state, card_growth={**dd.state['card_growth'], str(item): row}))


def levelups(dd, node, response):
    rates = zip(('rookie', 'veteran', 'allstar', 'hof', 'legend', 'goat'), SKILL_RATES)
    # The page shows the online rate unless the game's summary tells it otherwise, in a field whose name isn't known: so
    # that one is 1.0 here too, where every game is offline.
    node(response, 'info', itemseq_offline_mod='1.0', itemseq_online_mod='1.0',
         **{f'itemseq_skill_mod_{name}': f'{rate / 10:.1f}' for name, rate in rates})
    # Everyone's bar: before_xp to after_xp in the level the card was in, which goes from prev_level to next_level. The
    # <items> are the cards that get the page "Player Upgraded" first.
    updates, items = node(response, 'xp_updates'), node(response, 'items')
    for row in dd.state.get('levelups', ()):
        card = dd.cards.get(row['item'])
        if card is None:
            continue
        before, after = level_of(row['before']), level_of(row['after'])
        at = min(before, len(LEVELS) - 1)
        if after > before:
            node(items, 'item', **dd.grown(card).fields())
        node(updates, 'xp_update', name=f'{card.first} {card.last}', describe=row.get('line', ''),
             delta_xp=row['after'] - row['before'], before_xp=row['before'], after_xp=row['after'],
             prev_level=(0, *LEVELS)[at], next_level=LEVELS[at], prev_level_index=before,
             next_level_index=max(after, at + 1), is_levelup=int(after > before))


def captain_row(dd, node, parent, card, squad):
    """A captain, "... Can Boost..." and his tiers: what each one gives and "3/5 Players", lit once it's reached."""
    captain = captain_of(card)
    eligible, tier = reach(dd, captain, squad)
    active = is_captain(squad, card.item)
    row = node(parent, 'captain', **dd.grown(card).fields(), captain=active, is_active=active, cur_boost=tier,
               desc=captain.text)
    steps = node(row, 'boost_tiers')
    for need, step in zip(captain.needs, captain.boosts):
        parent = node(steps, 'attr_boosts')
        for rating, points in step.items():
            node(parent, 'attr_boost', name=NAMES[rating], value=points)
        node(parent, 'req_str', progress=min(need, len(eligible)), desc=f'{need} Players',
             active=int(len(eligible) >= need))


def captains(dd, node, response, pitcher, squad):
    """The squad's own Captains. "View My Hitting Captains" lists the others (dd.inventory)."""
    current = assigned(squad, 'pitcher' if pitcher else 'hitter')
    cards = [card for card in map(dd.cards.get, squad_items(squad)) if (card.position == 0) == pitcher and captain_of(card)]
    # The assigned one comes first: the tier lights next to the squad are those of the list's first captain.
    root = node(response, 'captains', capt_index=0)
    for card in sorted(cards, key=lambda card: card.item != current):
        captain_row(dd, node, root, card, squad)


def loading_captains(dd, node, response, side, squad):
    """A side's captains on the page while a game loads: "Mike Cameron Tier 2 Boost" with what it gives, or "Mike
    Cameron No Active Boost"."""
    held = {}
    for kind, place in (('hitter', 'position'), ('pitcher', 'pitcher')):
        item = assigned(squad, kind)
        held[place] = item and captain_of(dd.cards[item]), item
    has = {f'has_{place}': int(bool(captain)) for place, (captain, _) in held.items()}
    row = node(response, f'captains_{side}', **has)
    for place, (captain, item) in held.items():
        if captain:
            _, tier = reach(dd, captain, squad)
            boosts = node(node(row, place, name=dd.cards[item].fields()['name'], boost=tier), 'boosts')
            for rating, points in captain.boosts[tier - 1].items() if tier else ():
                node(boosts, 'attr_boost', name=NAMES[rating], value=points)


def seat(dd, squad, card):
    """The squad with a Captain from outside its lineup. He takes the place of the player at his position, or of the
    lowest rated pitcher of his kind (the last of several), as the game's own prompt says."""
    squad = deepcopy(squad)
    # One who had left the squad comes back as a player like any other.
    squad['captains'] = {side: assigned(squad, side) for side in SIDES if assigned(squad, side)}
    group = 'lineup' if card.position else 'starters' if card.starter else 'relief'
    held = [row[0] if card.position else row for row in squad[group]]
    index = (next(index for index, row in enumerate(squad[group]) if row[1] == card.position) if card.position else
             min(range(len(held)), key=lambda index: (dd.cards[held[index]].rank, -index)))
    inside = squad_items(squad)
    # Another card of his in the squad leaves too: its place goes to the player he replaces, or to the best that fits.
    other = next((item for item in inside if dd.cards[item].player_id == card.player_id), None)
    players = {dd.cards[item].player_id for item in inside}
    for name, fits in SQUAD.items():
        for spot, row in enumerate(squad[name]):
            item = row[0] if name == 'lineup' else row
            if name == group and spot == index:
                item = card.item
            elif item == other:
                item = held[index] if fits(dd.cards[held[index]]) else max(
                    (row for row in map(dd.cards.get, dd.playable(dd.state))
                     if row and fits(row) and row.player_id not in players),
                    key=lambda row: (row.rank, -row.item)).item
            squad[name][spot] = [item, row[1]] if name == 'lineup' else item
    return squad


def assign_captain(dd, item, squad):
    """The squad with this Captain assigned, or taken off when he is the captain already."""
    from dd_economy import DDRequestError
    card = dd.cards.get(item)
    if card is None or item not in dd.playable(dd.state) or captain_of(card) is None:
        raise DDRequestError('This player is not a Captain.')
    side = 'hitter' if card.position else 'pitcher'
    if assigned(squad, side) == item:
        return dict(squad, captains={other: held for other, held in squad['captains'].items() if other != side})
    if item not in squad_items(squad, SIDES[side]):
        squad = seat(dd, squad, card)
    squad = dict(squad, captains={**squad.get('captains', {}), side: item})
    if not dd.legal(squad, dd.state, unlocked=dd.unlock_all_cards):
        raise DDRequestError('This Captain does not fit the squad.')
    return squad


def squad_for(dd, params):
    """The squad a request is about and the way to save it: the one in use, or a Mini Season's own."""
    import dd_mini
    if not dd_mini.scoped(params):
        return dd.active_squad(), dd.keep_squad
    season = dd_mini.selected_season(dd.state, params)
    run = dd_mini.require_run(dd.state, season)
    return run['squad'], lambda squad: dd_mini.keep_squad(dd, season, run, squad)


LIVE_PRICES = {75: 50, 76: 75, 77: 100, 78: 125, 79: 150, 80: 400, 81: 600, 82: 900, 83: 1200, 84: 1500, 85: 3000,
               86: 3750, 87: 4500, 88: 5500, 89: 7000, 90: 7500, 91: 8000, 92: 8500, 93: 9000, 94: 9500}


def price(rank, live):
    value = 5 if rank < 65 else 25 if rank < 75 else LIVE_PRICES.get(rank, 10000)
    return value if live else value // 2


def quick_sell(dd, node, response, params):
    """Sell spare copies. A card in a build, a no-sell copy and a card lent by "unlock all cards" stay."""
    from dd_economy import DDRequestError
    wanted = params.get('item_ids') or params.get('item_id') or ()
    if isinstance(wanted, str):
        wanted = wanted.split(',')
    elif not isinstance(wanted, (list, tuple)):
        wanted = (wanted,)
    quantity = max(1, int(params.get('qty') or 1))
    state = dd.state
    owned = dict(state.get('owned_items', {}))
    squads = [dd.active_squad(), *(build['squad'] for build in state.get('squad_builds', {}).get('list', ()))]
    kept = {item for squad in squads for item in squad_items(squad)}
    sold = stubs = 0
    for item in map(int, wanted):
        card = dd.cards.get(item)
        if card is None:
            continue
        key = str(item)
        spare = owned.get(key, 0) - state.get('no_sell_items', {}).get(key, 0) - int(
            item in kept and item not in dd.base_owned(state))
        count = min(quantity, spare)
        if count > 0:
            owned[key] -= count
            sold += count
            stubs += count * price(card.rank, card.fields()['series'] == 'Live')
    if not sold:
        raise DDRequestError('This item cannot be sold.')
    if str(params.get('is_preview', '')).casefold() not in ('1', 'true'):
        dd.save(dict(state, owned_items={key: count for key, count in owned.items() if count},
                     solo_stubs=state.get('solo_stubs', 0) + stubs))
    node(response, 'sale', items_sold=sold, stubs_earned=stubs)


def pxp_cards(dd, node, parent, limit):
    """Player Upgrades: the cards with the most Parallel XP."""
    rows = sorted(((row.get('xp', 0), int(item)) for item, row in dd.state.get('card_growth', {}).items()
                   if int(item) in dd.cards), reverse=True)[:limit]
    cards = node(parent, 'cards')
    for xp, item in rows:
        card = dd.grown(dd.cards[item])
        row = node(cards, 'card', **card.fields())
        level_rows(node, row, xp)
        mod = card.growth.mod
        node(row, 'mod', has_mod=int(mod is not None), texture_name='', name=mod.name if mod else '',
             description=mod.text if mod else '', rarity_id=RARITY[mod.tier] if mod else 0)


def reply(dd, node, response, route, params):
    if route == 'arena_team.get_levelups':
        levelups(dd, node, response)
    elif route == 'arena_team.clear_levelups':
        if dd.state.get('levelups'):
            dd.save(dict(dd.state, levelups=[]))
    elif route == 'inventory.equip_item_mod':
        item = int(params.get('item_id', 0))
        equip(dd, item, int(params.get('mod_id', 0)))
        dd.card_detail(response, params)
    elif route == 'inventory.quick_sell':
        quick_sell(dd, node, response, params)
    elif route == 'program.view_pxp_cards':
        pxp_cards(dd, node, response, 100)
    elif route == 'arena_captains.info':
        captains(dd, node, response, bool(int(params.get('is_pitcher') or 0)), squad_for(dd, params)[0])
    elif route == 'arena_captains.info2':
        card = dd.cards.get(int(params.get('captain_id') or 0))
        if card is not None and captain_of(card):
            captain_row(dd, node, response, card, dd.active_squad())
    else:
        squad, keep = squad_for(dd, params)
        squad = assign_captain(dd, int(params.get('item_mlb_player_id') or 0), squad)
        keep(squad)
        dd.lineup(response, squad_override=squad)
