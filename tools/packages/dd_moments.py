"""What the title's Moments and everything that is played like one (Diamond Quest, Showdown, Storylines) have in common:
their goals, their rules and the totals that come back."""

import json
import re

TEXTURE = 'MOM_PLAYER_MENU_BKG'
EMPTY_RESULT = {'winning_totals': [], 'losing_totals': []}
AVAILABLE = 2
COMPLETE = 4
ROOKIE = 4              # the title's number of the lowest difficulty; the others follow


# The title has its own names for the statistics, one set for batting and one for the rest, and never counts a name that
# it doesn't know. WORDS: what SDS's goals say before the number, after it, and after a 1.
BATTING = {'RUNS': 'R', 'TOB': 'OB', 'BB': 'WALKS'}
OTHERS = {'H': 'HITS', 'BB': 'WALK', 'WIN': 'USER WIN'}
WORDS = {
    'H': ('Tally', 'Hits', 'Hit'), 'XBH': ('Tally', 'Extra-Base Hits (XBH)', 'Extra-Base Hit (XBH)'),
    'RBI': ('Tally', 'Runs Batted In (RBI)', 'Run Batted In (RBI)'),
    'TB': ('Tally', 'Total Bases (TB)', 'Total Base (TB)'), 'R': ('Tally', 'Runs', 'Run'),
    'HR': ('Hit', 'Home Runs (HR)', 'Home Run (HR)'), '2B': ('Hit', 'Doubles (2B)', 'Double (2B)'),
    '3B': ('Hit', 'Triples (3B)', 'Triple (3B)'), 'OB': ('Reach Base', 'Times', 'Time'),
    'SB': ('Steal', 'Bases (SB)', 'Base (SB)'), 'CS': ('Avoid', 'Caught Stealing (CS)', 'Caught Stealing (CS)'),
    'ASSISTS': ('Record', 'Assists', 'Assist'), 'PUTOUT': ('Record', 'Putouts', 'Putout'),
    'IP': ('Pitch', 'Innings (IP)', 'Inning (IP)'), 'K': ('Tally', 'Strikeouts (K)', 'Strikeout (K)'),
    'USER WIN': ('Win', 'Games', 'Game'), 'RUNS': ('Do Not Give Up', 'Runs', 'Run'),
    'HITS': ('Do Not Give Up', 'Hits', 'Hit'), 'WALK': ('Do Not Give Up', 'Walks (BB)', 'Walk (BB)'),
    'HBP': ('Do Not Give Up', 'Hits By Pitch (HBP)', 'Hit By Pitch (HBP)'),
}


def title_json(data):
    """JSON for the title. Its reader (main+0x153e900) never comes back from a backslash and the game stands still, so
    letters go out as they are, and a text's quotation marks as single ones."""
    def plain(value):
        if isinstance(value, str):
            return re.sub(r'["\\\x00-\x1f]', "'", value)
        if isinstance(value, dict):
            return {key: plain(entry) for key, entry in value.items()}
        return [plain(entry) for entry in value] if isinstance(value, (list, tuple)) else value

    return json.dumps(plain(data), ensure_ascii=False)


def native(mode, stat):
    return (BATTING if mode == 'batting' else OTHERS).get(stat, stat)


def goals(mode, wanted, *, losing=False):
    """A mission's goals, which all have to be reached, or what loses it, any of it. The title keeps one total for each
    `id`."""
    rows = []
    for index, (stat, count) in enumerate(wanted):
        name = native(mode, stat)
        rows.append(dict(mode=mode, field=name, condition='>=', value=count, id=index,
                         **dict(zip(('pre', 'post', 'post_singular'), WORDS[name], strict=True))))
    return title_json(dict(stat_binder=int(losing), stat_conditions=rows))


def goal_texts(mode, wanted):
    for stat, count in wanted:
        before, many, one = WORDS[native(mode, stat)]
        yield f'{before} {count} {one if count == 1 else many}'


def reached(data, wanted):
    """Whether the result (totals()) has every goal and nothing that loses."""
    return ({row['id'] for row in data['winning_totals'] if row['success']} >= set(range(len(wanted)))
            and not any(row['success'] for row in data['losing_totals']))


# HittingDifficulty and PitchingDifficulty: 4 Rookie, 5 Veteran, 6 All-Star, 7 Hall of Fame, 8 Legend, 9 G.O.A.T.
def options(team_id, *, team_type='custom_team', situation_id=0):
    gameplay = dict(Balks='Off', Ejections='Off', GuessPitch='Off', HittingDifficulty='4',
                    PitchingDifficulty='4', Injuries='Off', NumInnings=9, PresMode='Fast Play',
                    QuickCounts='Off', Stadium='0', Time='1100', UmpireClosePlays='On',
                    UmpiringAccuracy='Perfect', Weather='0', BlackAndWhiteMode=False,
                    VideoName='', StrikeZone='On', HotZones='Off')
    start = dict(situationId=situation_id, userCurrentBatter=0, cpuCurrentBatter=0,
                 cpuCurrentPitcher=0, userCurrentPitcher=0, cpuCurrentPitcherIsStarter=True,
                 userCurrentPitcherIsStarter=True, firstBase=-1, secondBase=-1, thirdBase=-1)
    return title_json(dict(OptionsList=[
        dict(GameplaySetupData=gameplay, OpponentTeamData=dict(TeamType='mlb_team', TeamId=0),
             UsersTeamData=dict(TeamType=team_type, TeamId=team_id, allowLineupEditing=False),
             StartingSituationData=start, DurationData=dict(Type='outs', Value=1)),
    ]))


def totals(params):
    data = params.get('data', EMPTY_RESULT)
    if isinstance(data, str) and len(data) <= 8192:
        data = json.loads(data)
    if (not isinstance(data, dict) or not set(EMPTY_RESULT) <= set(data)
            or set(data) - {*EMPTY_RESULT, 'bonus_totals'}):
        raise ValueError('invalid Moment totals')
    for rows in data.values():
        if not isinstance(rows, list) or len(rows) > 16:
            raise ValueError('invalid Moment criteria')
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {'id', 'value', 'success'}
                    or type(row.get('id')) is not int
                    or type(row.get('value')) is not int or not 0 <= row['value'] <= 0x7fffffff
                    or type(row.get('success')) not in (int, bool) or row['success'] not in (0, 1)):
                raise ValueError('invalid Moment criterion')
    return data


def result(node, response, won, data):
    """What the title hears after a game. `games_completed` is the place of the next game in a mission of several: the
    title takes the rules, the teams and the clubs of a mission by it, so one with a single game stays at 0, won or
    not."""
    node(response, 'SinglesMissionProgress', state=COMPLETE if won else 0, games_completed=0, data=title_json(data),
         result_bzyyv77=0)
