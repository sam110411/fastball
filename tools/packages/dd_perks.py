"""Perks of Showdown and Diamond Quest: SDS's names and texts, read into the numbers of the game's own perk engine.

What a perk does is read from its text, so the card can't say one thing and do another. Every condition in these texts
is one of the engine's (main+0xbbe50), which numbers effects and triggers as the game's FRONTEND/RTTS/PERKS.XML does. It
adds up the active perks' strengths and stops at 5 (main+0xbc860): slight, no word, significant, massive and ludicrous
are taken as 1 to 5.
"""

import re
from dataclasses import dataclass
from random import SystemRandom


COMMON, BRONZE, SILVER, GOLD, DIAMOND = range(5)
ITEM_TYPE = 8                           # what the game calls a perk, among items
SLOTS = 3                               # equipped at a time

EFFECTS = (                             # (words, effect): the first one found
    ('7th pitch', 8),
    ('fielding and throwing errors', 7),
    ('exit velocity', 33),
    ('drag bunt', 38),
    ('stealing', 10),
    ('vision', 34),
    ('contact .*inside pitches', 30),
    ('contact .*outside pitches', 31),
    ('contact .*outside the strike zone', 2),
    ('contact .*down the middle', 3),
    ('contact', 1),
    ('pitch velocity', 15),
    ('pitch accuracy', 14),
)
IN_THE_FIELD = {14, 15}                 # work while the other team bats
TRIGGERS = (                            # (words, field, number at bat, number in the field)
    ('first pitch', 'active_counts', 1, 1),
    ('0-2 count', 'active_counts', 2, 2),
    ('3-0 or 3-1 counts', 'active_counts', 3, 3),
    ('two strike counts', 'active_counts', 5, 5),
    ('ahead in the count', 'active_counts', 6, 7),
    ('behind in the count', 'active_counts', 7, 6),
    ('first two pitches', 'active_counts', 8, 8),
    ('0-0, 1-1, and 2-2 counts', 'active_counts', 9, 9),
    ('full counts|count is full', 'active_counts', 10, 10),
    ('no runners on base|no one on base', 'active_runner_situation', 1, 1),
    ('runner in scoring position', 'active_runner_situation', 5, 5),
    ('(?<!no )runners? (are )?on base', 'active_runner_situation', 7, 7),
    ('losing', 'active_score', 2, 1),   # the game asks how the team at bat stands
    ('less than 50% energy', 'active_score', 4, 4),
    ('3rd consecutive hit', 'active_score', 5, 5),
    ('3rd consecutive out', 'active_score', 8, 8),
    ('(?<!than )(2|two) outs', 'active_outs', 1, 1),
    ('less than two outs', 'active_outs', 2, 2),
    ('0 outs', 'active_outs', 5, 5),
    ('7th inning or later', 'active_situation', 2, 2),
)
FIELDS = ('active_counts', 'active_runner_situation', 'active_score', 'active_score_parameter', 'active_outs',
          'active_game_type', 'active_situation', 'active_comparison', 'active_comparison_parameter')
STRENGTHS = (('ludicrous', 5), ('massive', 4), ('significant', 3), ('slight(?!ly outside)', 1), ('', 2))


@dataclass(frozen=True)
class Perk:
    id: int
    name: str
    rarity: int
    text: str
    picture: str = ''                   # the game's perk_icon_..., Showdown's set


# This year's texts, from Diamond Quest. It doesn't say how rare its perks are: that is ours, by strength.
QUEST = (
    Perk(26612, 'Oppo-Taco', SILVER, 'Contact boost on outside pitches', 'oppotaco'),
    Perk(26621, 'Pulse Pounder', SILVER, 'Increased Pitch Velocity while losing', 'pulsepounder'),
    Perk(26622, 'Hero Time', DIAMOND, 'Significant exit velocity boost in the 7th inning or later', 'herotime'),
    Perk(26627, 'Life Line', GOLD, 'Contact boost with runners on base and 2 outs', 'lifeline'),
    Perk(26631, 'Down But Not Out', GOLD, 'Exit Velocity while behind in the count', 'downbutnotout'),
    Perk(26632, 'Insider Info', BRONZE, 'Slight Contact boost on inside pitches', 'insider'),
    Perk(26633, 'Eagle Eye', SILVER, 'Vision bonus while behind in the count', 'eagleeye'),
    Perk(26634, 'Rally Time', GOLD, 'Exit Velocity boost while losing and with two outs', 'rallytime'),
    Perk(26635, 'Base Commander', SILVER, 'Increased Speed while stealing when there are 0 outs', 'basecommander'),
    Perk(26636, 'Bunt Cheese', BRONZE, 'Slight Drag Bunt boost with no one on base', 'buntcheese'),
)
# Showdown's: name, picture, then the Bronze, Silver, Gold and Diamond text, the last ones SDS listed for Diamond
# Dynasty (theshow.com, The Show 24). An item's page gives no rarity: the texts are in order of strength, which fits the
# 24 whose rarity the market page shows. Left out are perks with two effects, since the game reads one here
# (main+0x9fbf78), and those for pitchers and fielders, since a Showdown is batting only. A new row goes last: the place
# makes the number.
TEXTS = (
    ('Base Commander', 'basecommander',
     'Slightly increased speed while stealing while your team is losing and there are less than two outs',
     'Increased speed while stealing when your team is losing and there are less than two outs',
     'Increased speed while stealing when your team is losing',
     'Significantly increased speed while stealing'),
    ('Bunt Cheese', 'buntcheese',
     'Slight drag bunt boost with a runner on base',
     'Drag bunt boost with a runner on base',
     'Drag bunt boost',
     'Massive drag bunt boost'),
    ('Clear for Takeoff', 'cleartakeoff',
     'Exit velocity boost on normal swings when the count is full',
     'Exit velocity boost on normal swings during 3-0 or 3-1 counts',
     'Exit velocity boost on normal swings when ahead in the count',
     'Exit velocity boost on normal swings'),
    ('Defibrillator', 'defibrillator',
     'Slight contact boost in 0-0, 1-1, and 2-2 counts',
     'Contact boost in 0-0, 1-1, and 2-2 counts',
     'Contact boost while behind in the count',
     'Significant contact boost while behind in the count'),
    ('Down But Not Out', 'downbutnotout',
     'Slight contact boost in two strike counts',
     'Contact boost in two strike counts',
     'Exit velocity boost in two strike counts',
     'Significant exit velocity boost in two strike counts'),
    ('Eagle Eye', 'eagleeye',
     'Slight vision bonus when in an 0-2 count',
     'Vision bonus while behind in the count',
     'Vision bonus in two strike counts',
     'Significant vision bonus in two strike counts'),
    ('Green Light', 'greenlight',
     'Slight exit velocity boost in 3-0 or 3-1 counts',
     'Exit velocity boost in 3-0 or 3-1 counts',
     'Exit velocity boost while ahead in the count',
     'Significant exit velocity boost while ahead in the count'),
    ('Heart Attack', 'heartattack',
     'Slight contact boost while losing with a runner in scoring position',
     'Slight contact boost while losing with a runner on base',
     'Contact boost while losing with a runner on base',
     'Significant contact boost while losing with a runner on base'),
    ('Hero Time', 'herotime',
     'Slight contact boost in the 7th inning or later',
     'Contact boost in the 7th inning or later',
     'Exit velocity boost in the 7th inning or later',
     'Significant exit velocity boost in the 7th inning or later'),
    ('Ice-Water Veins', 'icewaterveins',
     'Slight contact boost in full counts',
     'Slight contact boost in two strike counts',
     'Contact boost in two strike counts',
     'Significant contact boost in two strike counts'),
    ('Inner Peace', 'innerpeace',
     'Slight contact boost on pitches down the middle',
     'Contact boost on pitches down the middle',
     'Significant contact boost on pitches down the middle',
     'Massive contact boost on pitches down the middle'),
    ('Insider Info', 'insider',
     'Slight contact boost on inside pitches when runners are on base',
     'Contact boost on inside pitches when runners are on base',
     'Significant contact boost on inside pitches when runners are on base',
     'Significant contact boost on inside pitches'),
    ('Jump Start', 'jumpstart',
     'Slight contact boost on the first pitch of an at-bat',
     'Contact boost on the first pitch of an at-bat',
     'Contact boost on the first two pitches of an at-bat',
     'Significant contact boost on the first two pitches of an at-bat'),
    ('Leadoff Magic', 'leadoffmagic',
     'Slight contact boost with no runners on base',
     'Slight exit velocity boost with no runners on base',
     'Exit velocity boost with no runners on base',
     'Significant exit velocity boost with no runners on base'),
    ('Life Line', 'lifeline',
     'Slight contact boost with runners on base while your team is losing',
     'Contact boost with runners on base while your team is losing',
     'Significant contact boost with runners on base while your team is losing',
     'Significant contact boost with runners on base'),
    ('Lucky 7', 'lucky7',
     None,
     None,
     'The 7th pitch of an at-bat is guaranteed to be a strike',
     None),
    ('Off the Radar', 'offradar',
     'Slight contact boost on pitches slightly outside the strike zone when ahead in the count',
     'Slight contact boost on pitches slightly outside the strike zone',
     'Contact boost on pitches slightly outside the strike zone',
     'Significant contact boost on pitches slightly outside the strike zone'),
    ('On Fire', 'onfire',
     'Contact boost after your 3rd consecutive hit',
     'Exit velocity boost after your 3rd consecutive hit',
     None,
     None),
    ('Oppo-Taco', 'oppotaco',
     'Slight contact boost on outside pitches when there are runners on base',
     'Contact boost on outside pitches when there are runners on base',
     'Significant contact boost on outside pitches when there are runners on base',
     'Significant contact boost on outside pitches'),
    ('Rally Time', 'rallytime',
     'Slight contact boost while losing and there are less than two outs',
     'Slight exit velocity boost while losing and there are less than two outs',
     'Exit velocity boost while losing and there are less than two outs',
     'Significant exit velocity boost while losing'),
    ('Rattled', 'rattled',
     'The opponent makes slightly more fielding and throwing errors with 2 outs',
     'The opponent makes more fielding and throwing errors with 2 outs',
     'The opponent makes more fielding and throwing errors',
     'The opponent makes significantly more fielding and throwing errors'),
    ('Running on Fumes', 'runningonfumes',
     'Slight contact boost on normal swings when the opposing pitcher has less than 50% energy',
     'Contact boost on normal swings when the opposing pitcher has less than 50% energy',
     'Exit velocity boost on normal swings when the opposing pitcher has less than 50% energy',
     'Significant exit velocity boost on normal swings when the opposing pitcher has less than 50% energy'),
    ('Spark Plug', 'sparkplug',
     'Slight vision boost in the 7th inning or later',
     None,
     None,
     None),
    ('Wake Up', 'wakeup',
     'Contact boost after your 3rd consecutive out',
     None,
     None,
     None),
)
SHOWDOWN = tuple(Perk(28500 + 10 * place + rarity, name, rarity, text, picture)
                 for place, (name, picture, *texts) in enumerate(TEXTS)
                 for rarity, text in enumerate(texts, BRONZE) if text)
NERVE = Perk(26628, 'Losing Your Nerve', COMMON, 'Ludicrously DECREASED Pitch Accuracy')           # a yip
BY_ID = {entry.id: entry for entry in (*QUEST, *SHOWDOWN)}


def numbers(text):
    """What a text means, in the fields the game reads (main+0x9fbf78, main+0xb4ea74)."""
    words = text.lower()
    effect = next((number for pattern, number in EFFECTS if re.search(pattern, words)), 0)
    strength = next(value for pattern, value in STRENGTHS if re.search(pattern, words)) if effect else 0
    found = dict.fromkeys(FIELDS, 0)
    for pattern, field, batting, fielding in TRIGGERS:
        if re.search(pattern, words):
            found[field] = fielding if effect in IN_THE_FIELD else batting
    return dict(behavior=effect, behavior2=0, strength=-strength if 'decreased' in words else strength, strength2=0,
                **found)


def fields(entry):
    return dict(id=entry.id, type_id=ITEM_TYPE, series_id=0, rarity_id=entry.rarity, name=entry.name,
                description=entry.text, texture_name=entry.picture and f'perk_icon_{entry.picture}',
                quick_sell_value=0, is_discovered=1,
                **numbers(entry.text))


def draw(count, rarity, owned=()):
    """Perks to choose from in a Showdown: of this rarity, or the nearest when it runs out."""
    left = [entry for entry in SHOWDOWN if entry.id not in owned]
    SystemRandom().shuffle(left)
    left.sort(key=lambda entry: abs(entry.rarity - rarity))
    chosen = {}
    for entry in left:
        chosen.setdefault(entry.name, entry.id)
    return list(chosen.values())[:count]
