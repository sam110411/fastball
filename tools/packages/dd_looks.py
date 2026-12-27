"""Icons and banners by the names and rarities theshow.com's item list gives them (December 2026).

The pictures are the game's own: CROSS/LIVE/ICON_<key>.WEBP and ICON_<key>_LG.WEBP, PROFILEBANNER_<key>.WEBP and
PROFILEBANNER_<key>_SM.WEBP. The list doesn't say which picture an item has; the keys below were matched to it by hand.
A picture that isn't here belongs to none of its items, the World Baseball Classic's icons for one. Not matched: which
of the five Kaiju is "Crypta", "Doracarvee", "Gekcon", "Horner" or "Morphic", and which pictures "Coach Brings The Heat"
and "Coach Can't Believe It" have.
"""
import re

# Rarity id (0 Common to 4 Diamond): "<key>=<name>|...". Each name ends in Icon or Banner on the list.
ICONS = {
    4: '1000RANKED=Ranked Rating 1000|12BATTLEROYALE=10-0 Battle Royale Run|'
       '12BATTLEROYALE_10X=10-0 Battle Royale Run x10|12BATTLEROYALE_20X=10-0 Battle Royale Run x20|'
       '12BATTLEROYALE_5X=10-0 Battle Royale Run x5|ALIEN_BOBA=Alien Boba|ALLSTARGAME=MLB All-Star Game|'
       'ALWAYSINTENSE=Always Intense|BACON=Bacon In The Sun|BANANA=Slippery Banana Man|BOBA_SPILL=Boba Accident|'
       'BUBBLE_WAFFLE=Bubble Waffle|COACH_CATCHER=Ho-Ho-Home Plate|COACH_CELEBRATORY=Coach Celebrates|'
       'COACH_CONFUSED=Coach Is Confused|COACH_COOKIES=Coach Caught Stealing|COACH_SHOCKED=Coach Is Shocked|'
       'COTW=Challenge of the Week Winner|CUPCAKE=Horrified Cupcake|DINOSAUR=Clever Girl|DRUMS=Drumming|'
       "DUNG=Baseball Beetle|FATHERSDAY=Father's Day|FLYBALL=Fly Ball|GOAT_DIAMOND=G.O.A.T.EST|"
       'GOAT_GOLD=G.O.A.T.ER|GOAT_SILVER=G.O.A.T.|HAMBURGER=Ecstatic Burger Man|HOTDOG=Disgruntled Hot Dog|'
       'HOTPOT=Hot Pot|ICECREAM=Clumsy Ice Cream Cone|JACKIEROBINSONDAY=Jackie Robinson Day|'
       'JACKIE_ROBINSON=Sanford Greene Jackie Robinson|KINGSALADEEN=King Saladeen|KRAKEN=Release The Kraken!|'
       'LEGEND_AARON=Hank Aaron|LEGEND_CLEMENTE=Roberto Clemente|LEGEND_GRIFFEY=Ken Griffey Jr.|'
       'LEGEND_JETER=Derek Jeter|LEGEND_JOHNSON=Randy Johnson|LEGEND_MARTINEZ=Pedro Martinez|'
       'LEGEND_MAYS=Willie Mays|LEGEND_RIPKEN=Cal Ripken Jr.|LEGEND_ROBINSON=Jackie Robinson|LEGEND_RUTH=Babe Ruth|'
       'LEGEND_TULOWITZKI=Live Series Collection Troy Tulowitzki|LIGHTNING_BUNDLE=Lightning Bundle|'
       'LLAMA=Cool Llama|MUMMY=Mummy|NARWHAL=The Saddest Narwhal|NINJA=Ninja|POPCORN=Popcorn Friends|'
       'POSTSEASON=Postseason™ 26|RS_CHAMPIONSHIP=Ranked Championship Series|RS_WORLDSERIES=Ranked World Series|'
       'SCOUTINGREPORT=Scouting Report|SHARKY_CONQUER=Sharky The Conqueror|SKATEBOARD=Skateboarding|'
       'SKETONE=Sket One|SKULL=Skull|SNOWMAN=Snowman|SODA=Giddy Soda|SOMBRERO=Sombrero|SURFBOARD=Tasty Waves|'
       'SUSHI=Moody Sushi|THANKSGIVING=Thanksgiving|THEREAL99=Real 99|TOUCHGRASS=Touch Grass|TROUT=Big Fish|'
       'UP_DIAMOND=Diamond|VINYL_RECORD=Vinyl Record|ZOMBIE=Zombie',
    3: 'ANIMALS_AXOLOTL=Axolotl|ANIMALS_BAT=Bat|ANIMALS_BULL=Bull|ANIMALS_CAPYBARA=Capybara|ANIMALS_CRAB=Crab|'
       'ANIMALS_FISH=Fish|ANIMALS_IGUANA=Iguana|ANIMALS_KOALA=Koala|ANIMALS_LEMUR=Lemur|ANIMALS_OCTO=Octopus|'
       'ANIMALS_PANDA=Panda|ANIMALS_PENGUIN=Penguin|ANIMALS_RACCOON=Raccoon|ANIMALS_RHINO=Rhinoceros|'
       'ANIMALS_SHARK=Shark|ANIMALS_SLOTH=Sloth|ANIMALS_SNAIL=Snail|ANIMALS_SUGARGLIDER=Sugar Glider|'
       'ANIMALS_TORTOISE=Tortoise|AZ_MEXICO=Mexico City Series - Arizona Diamondbacks|'
       'BALLPARK_SCOOP=Ballpark Scoops|BATTING_BUNNY=Swing Bunny Bunny Swing|BIGDOG_01=Big Dog 01|'
       'BIGDOG_02=Big Dog 02|BIGDOG_03=Big Dog 03|CANOCORN=Can Of Corn|COACH_BATTING=Coach Takes The Plate|'
       'COACH_BUNNY=Coach "Springs" Into Action|COACH_CARDS=Coach Wants To Trade|COACH_PITCHING=Coach Winds Up|'
       'COWBOY=Cowboy|DUALDRAGON=Dual Dragon|DUMPLING=Happy Dumpling|GOLDEN_EGG=Golden Egg|'
       "GOOSE=Goose on the Loose|JACKOLANTERN=Jack-O'-Lantern|KAIJU_01=Kaiju 01|KAIJU_02=Kaiju 02|"
       'KAIJU_03=Kaiju 03|KAIJU_04=Kaiju 04|KAIJU_05=Kaiju 05|MINISEASONS_CAI=Cairo Cats|'
       'MINISEASONS_LIM=Lima Lemurs|MINISEASONS_LIW=Liechtenstein Whales|MINISEASONS_LON=London Lords|'
       'MINISEASONS_NOP=New Orleans Pinheads|MINISEASONS_SS=Seoul Singers|MINISEASONS_TOK=Tokyo Kaiju|'
       'MUSIC_NOTES=Musical|NLB_ALLNATIONS=All Nations|NLB_BARONS=Birmingham Black Barons|'
       'NLB_CAG=Chicago American Giants|NLB_CLOWNS=Indianapolis Clowns|NLB_CRAWFORDS=Pittsburgh Crawfords|'
       'NLB_DETROIT=Detroit Stars|NLB_EAGLES=Newark Eagles|NLB_GIANTS=Baltimore Elite Giants|'
       'NLB_GRAYS=Homestead Grays|NLB_HILLDALE=Hilldale Athletic Club|NLB_MONARCHS=Kansas City Monarchs|'
       'NLB_MUSEUM=Negro Leagues Baseball Museum|NLB_STLOUIS=St. Louis Stars|OGRE=Ogre|PIRATE=Pirate|'
       'PIZZA=Pizza Party!|RS_DIVISIONAL=Ranked Division Series|RS_PENNANT=Ranked Pennant Race Division|'
       'RS_WILDCARD=Ranked Wild Card Division|SD_MEXICO=Mexico City Series - San Diego Padres|UFO=U.F.O.|'
       'WEREWOLF=Werewolf|WORLDSERIES=World Series Trophy',
    2: '8BIT=Pixel Baseball|BASEBALLEMOJI_ANGRY=Angry Baseball|BASEBALLEMOJI_HAPPY=Happy Baseball|'
       'BASEBALLEMOJI_NAUSEOUS=Nauseous Baseball|BASEBALLEMOJI_SAD=Sad Baseball|'
       'BASEBALLEMOJI_SHOCKED=Shocked Baseball|CASSETTE=Cassette|EGGU=Funny Side Up|FROG=Big Frog|'
       'FRUIT_DRAGONFRUIT=Fruity Dragonfruit|FRUIT_KIWI=Fruity Kiwi|FRUIT_LEMON=Fruity Lemon|'
       'FRUIT_LIME=Fruity Lime|FRUIT_ORANGE=Fruity Orange|FRUIT_STRAWBERRY=Fruity Strawberry|'
       'PIXEL_BATFLIP=Pixel Bat Flip|PIXEL_BATTING_A=Pixel Batting|PIXEL_CATCH=Pixel Catch|'
       'PIXEL_CATCHER=Pixel Catcher|PIXEL_HOTDOG=Pixel Hot Dog|PIXEL_PITCHING_A=Pixel Pitching 01|'
       'PIXEL_PITCHING_B=Pixel Pitching 02|PIXEL_PITCHING_C=Pixel Pitching 03|PIXEL_POINTUP=Pixel Celebrating|'
       'PIXEL_RUNNING=Pixel Running|PIXEL_STADIUM=Pixel Stadium|ROBHR=Robbing A Home Run|'
       'RS_ALLSTAR=Ranked All-Star Division|SHARK_DOG=Shark Dog',
    1: 'RAINBOWFLAG=Rainbow Flag|SOUTHKOREA=Korea Flag|USA=United States of America Flag',
    0: 'SD_STUDIO=San Diego Studio|THESHOW_LOGO=The Show™ 26',
}
BANNERS = {
    4: '12BATTLEROYALE=10-0 Battle Royale Run|12BATTLEROYALE_10X=10-0 Battle Royale Run x10|'
       '12BATTLEROYALE_20X=10-0 Battle Royale Run x20|12BATTLEROYALE_5X=10-0 Battle Royale Run x5|'
       "80S_RETRO=1980's Retro|ALLSTARGAME=MLB All-Star Game|COTW=Challenge Of The Week Winner|"
       "FATHERSDAY=Father's Day|GALAXY=Galaxy|GOAT_DIAMOND=G.O.A.T.EST|GOAT_GOLD=G.O.A.T.ER|GOAT_SILVER=G.O.A.T.|"
       'KOI=Koi Pond|LIGHTNING_BUNDLE=Lightning Bundle|MINISEASON_WINNER=Mini Seasons Championship|'
       "MOTHERSDAY=Mother's Day|POSTSEASON=Postseason™ 26|RS_CHAMPIONSHIP=Ranked Championship Series|"
       'RS_WORLDSERIES=Ranked World Series|SHARKY_CONQUER=Sharky The Conqueror|THANKSGIVING=Thanksgiving|'
       'THEREAL99=Real 99',
    3: 'ALWAYSINTENSE=Always Intense|CAMO_DIGITAL=Digital Camo|GHOUL_GOAT=Ghoulish Goats|'
       'HOLIDAYSWEATER=Holiday Sweater|LEOPARD_PRINT=Leopard Print|LLAMA=Leaping Llama|'
       'MEXICO=Mexico City Series 2026|RS_DIVISIONAL=Ranked Division Series|'
       'RS_PENNANT=Ranked Pennant Race Division|RS_WILDCARD=Ranked Wild Card Division|SPIDER=Spider Web|'
       'TIGER_PRINT=Tiger Print|WAITING_ROOM=Wait Here|WINTER=Winter Wonderland',
    2: 'BRICKWALL=Brick Wall|CAMO_STANDARD=Standard Camo|DONUT=Donut|FIREWORKS=Fireworks|FLAMES=Caliente|'
       'IVYWALL=Ivy|RS_ALLSTAR=Ranked All-Star Division|SANDLOT=The Lot|WAVES=Tasty Waves',
    0: 'SIGNLANGUAGE=Take Me Out To The Ball Game|THESHOW_LOGO=The Show™ 26',
}
# "<Country> Flag", Bronze. The key is the country's name in capitals without spaces.
FLAGS = ('Afghanistan|American Samoa|Aruba|Australia|Austria|Bahamas|Belgium|Belize|Brazil|Canada|Canary Islands|'
         'China|Colombia|Cuba|Curacao|Czech Republic|Denmark|Dominican Republic|England|Finland|France|Germany|'
         'Greece|Guam|Honduras|Indonesia|Ireland|Israel|Italy|Jamaica|Japan|Lithuania|Mexico|Netherlands|'
         'New Zealand|Nicaragua|Norway|Pakistan|Panama|Philippines|Poland|Puerto Rico|Saudi Arabia|Scotland|'
         'Singapore|South Africa|Spain|Sweden|Switzerland|Venezuela|Vietnam|Virgin Islands|Wales')
# A club's name and the years of the logo on its historic icon.
CLUBS = {
    'ATH': ('Athletics', '1971-1981'), 'ATL': ('Atlanta Braves', '1972-1980'),
    'AZ': ('Arizona Diamondbacks', '1999-2006'), 'BAL': ('Baltimore Orioles', '1964-1965'),
    'BOS': ('Boston Red Sox', '1931'), 'CHC': ('Chicago Cubs', '1914'), 'CIN': ('Cincinnati Reds', '1961-1966'),
    'CLE': ('Cleveland Guardians', '1973-1977'), 'COL': ('Colorado Rockies', '2004-2016'),
    'CWS': ('Chicago White Sox', '1982-1986'), 'DET': ('Detroit Tigers', '1995-1997'),
    'HOU': ('Houston Astros', '1994-1999'), 'KC': ('Kansas City Royals', '2010-2011'),
    'LAA': ('Los Angeles Angels', '1997-2001'), 'LAD': ('Los Angeles Dodgers', '1949-1957'),
    'MIA': ('Miami Marlins', '1993-1996'), 'MIL': ('Milwaukee Brewers', '1978-1993'),
    'MIN': ('Minnesota Twins', '1987-1993'), 'NYM': ('New York Mets', '1998-2011'),
    'NYY': ('New York Yankees', '1915'), 'PHI': ('Philadelphia Phillies', '1997-2007'),
    'PIT': ('Pittsburgh Pirates', '1987-1996'), 'SD': ('San Diego Padres', '1991-1998'),
    'SEA': ('Seattle Mariners', '1981-1986'), 'SF': ('San Francisco Giants', '1973-1982'),
    'STL': ('St. Louis Cardinals', "1920's"), 'TB': ('Tampa Bay Rays', '2005-2007'),
    'TEX': ('Texas Rangers', '1981-1983'), 'TOR': ('Toronto Blue Jays', '2004-2011'),
    'WSH': ('Washington Nationals', '1992-2004')}
CLUB_ICONS = {'MODERN': ('', 0), 'ABSTRACT': (' Alternate', 3), 'RETRO': (None, 3), 'MASCOT': (' Mascot', 4)}
# City Connect: a club's newest uniform goes without a year, an older one is an item only with one.
RENEWED = ('ATL', 'AZ', 'BAL', 'BOS', 'CIN', 'COL', 'CWS', 'KC', 'LAD', 'MIA', 'MIL', 'PIT', 'SD', 'SF', 'TEX')
OLD_CITY_ICONS = {'AZ': 2021, 'BAL': 2023, 'BOS': 2021, 'CWS': 2021, 'KC': 2022, 'LAD': 2021, 'MIA': 2021, 'PIT': 2023,
                  'SD': 2022, 'SF': 2021}
OLD_CITY_BANNERS = {'AZ': 2021, 'BOS': 2021, 'LAD': 2021, 'SD': 2022}
TIERS = {'BRONZE': ('Bronze', 1), 'SILVER': ('Silver', 2), 'GOLD': ('Gold', 3), 'DIAMOND': ('Diamond', 4),
         'RED': ('Red Diamond', 4)}
STATS = {'HR': 'Home Runs', 'INNINGSPITCHED': 'Innings Pitched', 'STOLENBASES': 'Stolen Bases', 'PXP': 'PXP',
         **{name.upper(): name for name in ('Doubles', 'Hits', 'Runs', 'Saves', 'Strikeouts', 'Triples', 'Walks',
                                            'Wins')}}


def rows(table):
    return {key: (name, rarity) for rarity, text in table.items()
            for key, _, name in (row.partition('=') for row in text.split('|'))}


def names():
    """({key: (name, rarity id)} of the icons, the same of the banners)."""
    icons, banners = rows(ICONS), rows(BANNERS)
    icons.update({re.sub('[^A-Z]', '', country.upper()): (f'{country} Flag', 1) for country in FLAGS.split('|')})
    icons.update({f'MILESTONE_{tier}_{stat}': (f'{metal} {name}', rarity)
                  for tier, (metal, rarity) in TIERS.items() for stat, name in STATS.items()})
    icons.update({f'PET_{n:02d}': (f'Studio Pet {n:02d}', 2) for n in range(1, 25)})
    icons.update({f'WC_FLAWLESS_IMMORTAL_{n:02d}': (f'Weekend Classic {n:02d}: Immortal 6-0', 4) for n in range(1, 10)})
    icons.update({f'WS_RING{n:02d}': (f'World Series Top 50 x{n}', 4) for n in range(1, 9)})
    banners.update({f'ARTSY_{n:02d}': (f'Artistic Style {n:02d}', 0) for n in range(1, 15)})
    for club, (name, years) in CLUBS.items():
        for kind, (suffix, rarity) in CLUB_ICONS.items():
            icons[f'{club}_{kind}'] = (f'{name} {years}' if suffix is None else name + suffix, rarity)
        icons[f'FANCHOICE_{club}'] = (f'{name} #1 Fan', 4)
        banners[club] = (name, 3)
        for found, old in ((icons, OLD_CITY_ICONS), (banners, OLD_CITY_BANNERS)):
            title = f'{name} Nike City Connect'
            for key in ('2', '25', '26'):
                found[f'{club}_CITYCONNECT{key}'] = (title, 4)
            if club not in RENEWED or club in old:
                first = (title if club not in RENEWED else f'{title} {old[club]}', 4)
                found[f'{club}_CITYCONNECT'] = found[f'CITYCONNECT_{club}'] = first
    return ({key: (f'{name} Icon', rarity) for key, (name, rarity) in icons.items()},
            {key: (f'{name} Banner', rarity) for key, (name, rarity) in banners.items()})
