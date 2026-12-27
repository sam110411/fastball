"""The statistics of a Mini Season's league: its leaders and the End of Season Overview. The user's players have the
numbers they played for. Nobody plays the CPU clubs' games, so their players get numbers here that fit how many games
there were and how good they are, always the same ones for a season."""

import random
from collections import Counter

import dd_growth


# A leader's number in the title's stat list, and what a player needs to be ranked.
LEADERS = {'avg': (181, 'at_bats'), 'ops': (194, 'at_bats'), 'hr': (137, 'home_runs'),
           'era': (84, 'pitching_innings_pitched'), 'k': (12, 'pitching_strike_outs'), 'sv': (43, 'pitching_saves')}
RATES = ('avg', 'ops', 'era')
ERA, OPS = 84, 194
PLACES = 3                  # of a list of leaders on the season's page; the overview has five
AWARDS_FROM = 3             # games, before there are front-runners for the awards


def batter(card, games, innings, rng):
    line, contact, power = Counter(), card.attributes[5], card.attributes[7]
    for _ in range(games):
        for _ in range(int(innings * .45 + rng.random())):
            line['at_bats'] += 1
            ball, runner = rng.random(), rng.random()
            homer = .004 + .0006 * power
            if ball < homer:
                line.update(hits=1, total_bases=4, home_runs=1, runs=1,
                            runs_batted_in=1 + (runner < .4) + (runner < .1))
            elif ball < homer + .1 + .0016 * contact:
                line.update(hits=1, total_bases=1 + (rng.random() < .25), runs=int(runner < .3),
                            runs_batted_in=int(runner > .75))
        line['base_on_balls'] += rng.random() < innings / 27
    return line


def pitcher(card, games, innings, rng, *, turn=None):
    """`turn` is a starter's place in the rotation, None the closer."""
    line = Counter()
    for game in range(games):
        works, luck = rng.random(), rng.random()
        if turn is None:
            if works > .4:
                continue
            outs = 3
            line['pitching_saves'] += luck < .6
        else:
            if game % 5 != turn:
                continue
            outs = max(3, int(innings * 1.5 + works * innings / 1.5))
            line['pitching_wins'] += luck < .4
        line['pitching_innings_pitched'] += outs
        line['pitching_strike_outs'] += sum(rng.random() < .15 + .0022 * card.rank for _ in range(outs))
        line['pitching_earned_runs'] += sum(rng.random() < .25 - .0018 * card.rank for _ in range(outs))
    return line


def league(dd, run, clubs, innings):
    """(card, statistics, club) of everyone who played. `clubs` are the CPU's as (number, cards, squad, games)."""
    rows = [(dd.grown(dd.cards[int(item)]), stats, 0) for item, stats in run.get('player_stats', {}).items()
            if int(item) in dd.cards]
    for number, cards, squad, games in clubs:
        luck = lambda item: random.Random(f"{run.get('seed', 0)} {number} {item}")
        rows += [(cards[item], batter(cards[item], games, innings, luck(item)), number) for item, _ in squad['lineup']]
        rows += [(cards[item], pitcher(cards[item], games, innings, luck(item), turn=turn), number)
                 for turn, item in enumerate(squad['starters'])]
        rows.append((cards[squad['relief'][-1]], pitcher(cards[squad['relief'][-1]], games, innings,
                                                         luck(squad['relief'][-1])), number))
    return [(card, stats, number, dd_growth.stat_list(stats)) for card, stats, number in rows]


def leaders(rows, games):
    """{statistic: rows, best first}. For a rate a player needs an at-bat, or an out, for every game of his club."""
    result = {}
    for key, (number, needed) in LEADERS.items():
        least = max(1, games) if key in RATES else 1
        result[key] = sorted((row for row in rows if row[1].get(needed, 0) >= least),
                             key=lambda row: float(row[3][number]) * (1 if key == 'era' else -1))
    return result


def hitting(row):
    get = lambda key: row[1].get(key, 0)
    return (get('total_bases') + get('base_on_balls') + get('runs') + get('runs_batted_in') + get('stolen_bases'))


def pitching(row):
    get = lambda key: row[1].get(key, 0)
    return (get('pitching_innings_pitched') + get('pitching_strike_outs') + 5 * get('pitching_wins')
            + 5 * get('pitching_saves') - 6 * get('pitching_earned_runs'))


def best(rows):
    """(hitters, pitchers), the most valuable first."""
    return (sorted((row for row in rows if row[1].get('at_bats') and row[0].position), key=hitting, reverse=True),
            sorted((row for row in rows if row[1].get('pitching_innings_pitched')), key=pitching, reverse=True))


def put(node, parent, tag, rows, number, **extra):
    for card, _, club, values in rows:
        node(parent, tag, **card.fields(), value=values[number], team_idx=club, **extra)


def board(node, mini, rows, games):
    """The Stats tab: the league's leaders, and from a few games on the front-runners for the awards."""
    ranked = leaders(rows, games)
    hitters, pitchers = best(rows) if games >= AWARDS_FROM else ((), ())
    stats = node(mini, 'stats', mvp_show=int(bool(hitters)), bestp_show=int(bool(pitchers)),
                 **{f'{key}_show': int(bool(found)) for key, found in ranked.items()})
    for key, found in ranked.items():
        put(node, stats, f'{key}_leader', found[:PLACES], LEADERS[key][0])
    put(node, stats, 'award_mvp', hitters[:PLACES], OPS)
    put(node, stats, 'award_best_p', pitchers[:PLACES], ERA)


def star(node, parent, rows):
    """The user's best player, who gets the World Baseball Classic's MVP award."""
    hitters, pitchers = best([row for row in rows if row[2] == 0])
    for card, *_ in (hitters or pitchers)[:1]:
        node(parent, 'mvp', **card.fields())


def awards(node, response, rows, games):
    """The End of Season Overview: MVP, Best Pitcher, Coach's Award (best hitter), Reliever of the Year, the season's
    team and the leaders."""
    root = node(response, 'awards')
    hitters, pitchers = best(rows)
    put(node, node(root, 'mvp'), 'mvp_leader', hitters[:3], OPS)
    put(node, node(root, 'cy'), 'cy_leader', pitchers[:3], ERA)
    put(node, node(root, 'hank'), 'hank_leader', leaders(rows, games)['ops'][:3], OPS)
    put(node, node(root, 'roty'), 'roty_leader', [row for row in pitchers if not row[0].starter][:3], ERA)
    stars = node(root, 'allstar')
    chosen = [next((row for row in hitters if row[0].position == position), None) for position in range(1, 10)]
    for row in (*pitchers[:1], *filter(None, chosen)):
        put(node, stars, 'player', [row], OPS if row[0].position else ERA, pos=row[0].fields()['display_position'])
    stats = node(root, 'stats')
    for key, found in leaders(rows, games).items():
        put(node, stats, f'{key}_leader', found[:5], LEADERS[key][0])
    node(root, 'wacky')
