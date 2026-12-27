"""The World Baseball Classic Mini Season. The user's club takes the place of one of twenty countries: four games in
its pool, then a quarterfinal, a semifinal and the final, single games all three.

The title has its own pages for this season (theme_id 1). It numbers the countries 1 to 20, five to a pool in the
order of COUNTRIES, and the user's club 0. It picks the parks itself, and a country's uniform by its logo."""

import random
from collections import defaultdict
from dataclasses import dataclass

from dd_rewards import WBC_SERIES


@dataclass(frozen=True)
class Country:
    name: str
    abbreviation: str
    logo: int               # the title's number of its logo
    uniform: int            # and of its uniform
    births: tuple = ()      # where its players were born, by the roster's numbers
    players: str = ''       # who plays for it but was born elsewhere


COUNTRIES = (
    # Pool A, San Juan
    Country('Puerto Rico', 'PUR', 112, 218, (95,),
            'Nolan Arenado, Seth Lugo, Carlos Cortes, MJ Melendez, Rico Garcia'),
    Country('Cuba', 'CUB', 100, 200, (67,)),
    Country('Canada', 'CAN', 96, 210, (63,), 'Otto Lopez, Matt Davidson, Adam Macko'),
    Country('Panama', 'PAN', 111, 203, (92,), 'Johan Camargo'),
    Country('Colombia', 'COL', 99, 211, (65,), 'Elias Diaz'),
    # Pool B, Houston
    Country('USA', 'USA', 113, 214, (*range(51), 112)),
    Country('Mexico', 'MEX', 108, 213, (86,),
            'Jarren Duran, Rowdy Tellez, Alek Thomas, Randy Arozarena, Nick Gonzales, Joey Ortiz, Taijuan Walker, '
            'Brennan Bernardino, Robert Garcia, Nacho Alvarez Jr.'),
    Country('Italy', 'ITA', 105, 201, (82,),
            'Aaron Nola, Adam Ottavino, Andrew Fischer, Dante Nori, Greg Weissert, Jac Caglianone, Kyle Teel, '
            'Michael Lorenzen, Sam Antonacci, Vinnie Pasquantino, Jon Berti, Zach Dezenzo, Nick Morabito, '
            'Miles Mastrobuoni, Jakob Marsee, Dominic Canzone, Ron Marinaccio, Joe La Sorsa, Dan Altavilla, '
            'Matt Festa, Kyle Nicolas, Thomas Saggese, Alek Jacob'),
    Country('Great Britain', 'GBR', 103, 212, (57, 76),
            'Harry Ford, Najer Victor, Nate Eaton, Trayce Thompson, Vance Worley, Tristan Beck, Brendan Beck, '
            'Ivan Johnson, Jack Anderson'),
    Country('Brazil', 'BRA', 97, 206, (61,), 'Dante Bichette Jr., Joseph Contreras, Lucas Ramirez'),
    # Pool C, Tokyo
    Country('Japan', 'JPN', 106, 208, (84,)),
    Country('Australia', 'AUS', 95, 205, (55,), 'Mitch Neunborn'),
    Country('Korea', 'KOR', 107, 209, (104,), "Jahmai Jones, Shay Whitcomb, Dane Dunning, Riley O'Brien"),
    Country('Czechia', 'CZE', 101, 207, (), 'Terrin Vavra, Martin Cervinka, Martin Muzik, Ondrej Satoria'),
    Country('Chinese Taipei', 'TPE', 98, 204, (108,), 'Stuart Fairchild'),
    # Pool D, Miami
    Country('Venezuela', 'VEN', 114, 219, (110,)),
    Country('Dominican Republic', 'DOM', 102, 215, (71,), 'Vladimir Guerrero Jr., Manny Machado, Austin Wells'),
    Country('Netherlands', 'NED', 109, 202, (53, 68, 87), 'Druw Jones'),
    Country('Israel', 'ISR', 104, 216, (),
            'Dean Kremer, Harrison Bader, Harrison Cohen, Spencer Horwitz, Tommy Kahnle, Matt Mervis, '
            'Garrett Stubbs, Cole Carrigg, Max Lazar, Eli Morgan, Noah Mendlinger'),
    Country('Nicaragua', 'NCA', 110, 217, (88,), 'Mark Vientos, Jeter Downs'),
)
OWNERS = tuple(range(21101, 21101 + len(COUNTRIES)))
PARKS = (71, 10, 70, 16)                # the four pools' parks, by the title's numbers
POOL_GAMES = 4
ROUNDS = ('quarterfinal', 'semifinal', 'final')
WAITING = ((), (('Quarterfinal 1 Winner', 'Quarterfinal 3 Winner'), ('Quarterfinal 2 Winner', 'Quarterfinal 4 Winner')),
           (('Semifinal 1 Winner', 'Semifinal 2 Winner'),))         # the title's words for the clubs not known yet
TOP = 90        # the tournament's cards as they were in its season; the later ones of a player go up to 99
HOSTS = 6       # the USA. Its lesser players fill up the countries with too few of their own:
FILLER = 75     # those rated below this


def identity(number):
    country = COUNTRIES[number - 1]
    return dict(location='Team', name=country.name, abbreviation=country.abbreviation)


def owner(number):
    """The CPU owner of a country, and its park."""
    return OWNERS[number - 1], PARKS[(number - 1) // 5]


# The squads

def squads(dd):
    """{number: (cards, squad)} of the twenty countries."""
    made = getattr(dd, '_countries', None)
    if made is None:
        from dd import name_key
        born = {place: number for number, country in enumerate(COUNTRIES, 1) for place in country.births}
        named = {name_key(name): number for number, country in enumerate(COUNTRIES, 1)
                 for name in country.players.split(', ')}
        best = {}           # a player's card: the tournament's own, else his Live one
        for card in dd.cards.values():
            series = card.imported['series'] if card.imported else 'Live'
            if series == 'Live' or series == WBC_SERIES and card.rank <= TOP:
                order = series == WBC_SERIES, card.imported is not None, card.rank
                if card.player_id not in best or order > best[card.player_id][0]:
                    best[card.player_id] = order, card
        players = defaultdict(list)
        for _, card in best.values():
            number = named.get(name_key(f'{card.first} {card.last}')) or born.get(card.birthplace)
            players[number].append(card)
        made = {HOSTS: pick(players[HOSTS], ())}
        spare = [card for card in players[HOSTS]
                 if card.item not in made[HOSTS][0] and card.rank < FILLER and card.team < 30]
        for number in range(1, len(COUNTRIES) + 1):
            if number != HOSTS:
                made[number] = pick(players[number], sorted(spare, key=lambda card: ((card.team - number) % 30,
                                                                                     -card.rank, card.player_id)))
        dd._countries = made
    return made


def pick(players, others):
    """A country's best squad. `others` fill the places it has nobody for."""
    players = sorted(players, key=lambda card: (-card.rank, card.player_id))
    chosen = {}

    def take(fits, count=1, pools=(players, others)):
        found = []
        for card in (card for pool in pools for card in pool):
            if len(found) == count:
                break
            if card.player_id not in chosen and fits(card):
                chosen[card.player_id] = card
                found.append(card.item)
        return found

    spots = {}
    for pools, fits in (((players,), lambda card, spot: card.position == spot),
                        ((players,), lambda card, spot: card.secondary(spot)),
                        ((others,), lambda card, spot: card.position == spot)):
        for spot in range(1, 9):
            if spot not in spots and (item := take(lambda card: fits(card, spot), pools=pools)):
                spots[spot] = item[0]
    spots[9], = take(lambda card: card.position > 0)
    squad = dict(bench=take(lambda card: card.position > 0, 4), starters=take(lambda card: card.starter, 5),
                 relief=take(lambda card: card.position == 0 and not card.starter, 8))
    cards = {card.item: card for card in chosen.values()}
    squad['lineup'] = [[item, spot] for spot, item in sorted(spots.items(), key=lambda row: -cards[row[1]].rank)]
    return cards, squad


def strength(dd, number):
    cards, squad = squads(dd)[number]
    items = [row[0] for row in squad['lineup']] + squad['starters'] + squad['relief'][-3:]
    return sum(cards[item].rank for item in items) / len(items)


# The tournament. run['results'] holds the user's games, run['cpu'] the others: day 0 to 4 are the pool round, 5 to 7
# the quarterfinals, the semifinals and the final. The user's club has no game on day 4.

def pools(run):
    """The countries of the four pools, with the user's club (0) in the place of the one it replaces."""
    return [[0 if number == run.get('country') else number for number in range(first, first + 5)]
            for first in range(1, len(COUNTRIES) + 1, 5)]


def pool_days(run):
    """The pool round: five days of (home, away). Everyone in a pool plays everyone else in it once."""
    days = []
    for day in range(5):
        days.append([])
        for pool in pools(run):
            teams = sorted(pool, key=bool)          # the user's club first: its day off is the last day
            for one in range(5):
                for two in range(one + 1, 5):
                    if (one + two - day - 1) % 5 == 0:
                        days[-1].append((teams[one], teams[two]) if (one + day) % 2 == 0 else (teams[two], teams[one]))
    return days


def own_day(game):
    return game if game < POOL_GAMES else game + 1


def scores(run):
    """{(day, home, away): (home runs, away runs)} of every game played."""
    own = [dict(result, day=own_day(game)) for game, result in enumerate(run['results'])]
    return {(row['day'], row['home'], row['away']): tuple(row['runs']) for row in (*own, *run.get('cpu', ()))}


def tables(run):
    """The four pools, best first: rows of number, wins, losses, runs scored and allowed. Clubs level on wins are told
    apart by the games among themselves (wins, then the fewest runs allowed), then by all their games."""
    games = [(home, away, *runs) for (day, home, away), runs in scores(run).items() if day < 5]

    def count(number, rivals):
        row = dict(wins=0, losses=0, scored=0, allowed=0)
        for home, away, home_runs, away_runs in games:
            if number in (home, away) and rivals >= {home, away}:
                scored, allowed = (home_runs, away_runs) if number == home else (away_runs, home_runs)
                row['wins'] += scored > allowed
                row['losses'] += scored < allowed
                row['scored'] += scored
                row['allowed'] += allowed
        return row

    result = []
    for pool in pools(run):
        rows = {number: dict(count(number, set(pool)), number=number) for number in pool}

        def order(number):
            row = rows[number]
            level = {other for other in pool if rows[other]['wins'] == row['wins']}
            among = count(number, level)
            return -row['wins'], row['losses'], -among['wins'], among['allowed'], row['allowed'] - row['scored']

        result.append([rows[number] for number in sorted(pool, key=order)])
    return result


def bracket(run):
    """The knock-out rounds that are known, as (away, home) pairs in the order of the title's page: Quarterfinals 1 and
    3 lead to Semifinal 1, Quarterfinals 2 and 4 to Semifinal 2."""
    if len(run['results']) < POOL_GAMES:
        return []
    (a1, a2), (b1, b2), (c1, c2), (d1, d2) = ([row['number'] for row in table[:2]] for table in tables(run))
    rounds = [[(a2, b1), (c2, d1), (b2, a1), (d2, c1)]]
    played = scores(run)
    while len(rounds[-1]) > 1:
        winners = [winner(played, len(rounds) + 4, pair) for pair in rounds[-1]]
        if None in winners:
            break
        rounds.append(list(zip(winners[::2], winners[1::2])))
    return rounds


def winner(played, day, pair):
    away, home = pair
    runs = played.get((day, home, away))
    return None if runs is None else home if runs[0] > runs[1] else away


def stage(run):
    """(phase, the user's next game as (home, away), the milestones reached)."""
    if not run.get('country'):
        return 'regular', None, frozenset()
    game = len(run['results'])
    if game < POOL_GAMES:
        return 'regular', next(pair for pair in pool_days(run)[game] if 0 in pair), frozenset()
    reached, played = set(), scores(run)
    for number, pairs in enumerate(bracket(run)):
        pair = next((pair for pair in pairs if 0 in pair), None)
        if pair is None:
            return 'eliminated', None, reached
        reached.add(ROUNDS[number])
        result = winner(played, number + 5, pair)
        if result is None:
            return ROUNDS[number], pair[::-1], reached
        if result:
            return 'eliminated', None, reached
    reached.add('champion')
    return 'champion', None, reached


def place(run):
    """(wins, losses, place) of the user's club in its pool."""
    return next(((row['wins'], row['losses'], place) for table in tables(run) for place, row in enumerate(table, 1)
                 if row['number'] == 0), (0, 0, 1))


def play_others(dd, run):
    """The games of the other countries on the day the user's club has just played, and on its day off."""
    day = own_day(len(run['results']) - 1)
    run['cpu'] = list(run.get('cpu', ()))
    for day in (day, 4) if day == POOL_GAMES - 1 else (day,):
        pairs = pool_days(run)[day] if day < 5 else [pair[::-1] for pair in bracket(run)[day - 5]]
        for home, away in pairs:
            if home and away:
                run['cpu'].append(dict(day=day, home=home, away=away,
                                       runs=score(strength(dd, home) - strength(dd, away))))


def score(edge):
    """A made-up result, [home runs, away runs]: ten points better wins about three games in four."""
    least = random.choices(range(8), (12, 16, 17, 16, 13, 10, 6, 4))[0]
    most = least + random.choices(range(1, 9), (28, 18, 15, 12, 10, 8, 5, 4))[0]
    return [most, least] if random.random() < 1 / (1 + 10 ** (-edge / 20)) else [least, most]


# What the title's pages read

def shown_rounds(run):
    """The knock-out rounds, if the user's club got that far."""
    rounds = bracket(run)
    return rounds if rounds and any(0 in pair for pair in rounds[0]) else []


def fields(run):
    """The season's own values: the round, and the country the user's club replaces."""
    return dict(wbc_state=2 * len(shown_rounds(run)), team_replace_index=run.get('country') or 0)


def logo(run, number):
    return COUNTRIES[(number or run.get('country') or 1) - 1].logo


def results(run):
    """Every game played as winner and loser, in the order of the days."""
    return [dict(winner=home if runs[0] > runs[1] else away, loser=away if runs[0] > runs[1] else home)
            for (_, home, away), runs in sorted(scores(run).items())]


def standings(run):
    """The clubs in the order of the team list, which is also the place the title shows for them, each with the games
    it is behind its pool's best: the user's pool first, or in the knock-out rounds the clubs that are in them. (The
    title looks for the user's club among the first eight.)"""
    rows, rounds = tables(run), shown_rounds(run)
    behind = {row['number']: (table[0]['wins'] - row['wins'] + row['losses'] - table[0]['losses']) / 2
              for table in rows for row in table}
    if rounds:
        inside = {number for pair in rounds[0] for number in pair}
        order = sorted((row for table in rows for row in table),
                       key=lambda row: (row['number'] not in inside, -row['wins'], row['allowed'] - row['scored']))
    else:
        order = [row for table in sorted(rows, key=lambda table: all(row['number'] for row in table)) for row in table]
    if stage(run)[0] == 'champion':             # the title reads the winner's name from the first place
        order.sort(key=lambda row: bool(row['number']))
    return [(row['number'], behind[row['number']]) for row in order]


def opponents(run):
    """The countries whose line-ups the pages can show: those of the pool, and the next one of a knock-out round."""
    _, matchup, _ = stage(run)
    rounds = shown_rounds(run)
    return {number for pool in pools(run) if 0 in pool for number in pool} if not rounds else set(matchup or ())


def show(run, own, mini, node):
    """The pools' tables, the list of all countries, the bracket and the games. `own` is the user's club."""
    played, rows, rounds = scores(run), tables(run), shown_rounds(run)

    def team(parent, number, **values):
        country = COUNTRIES[(number or run.get('country') or 1) - 1]
        named = identity(number) if number else own
        node(parent, 'team', team_index=number, name=named['name'], location=named['location'],
             special_logo_id=country.logo, jersey_team_id=country.uniform, **values)

    holder = node(mini, 'wbc_pools')
    for table in rows:
        pool = node(holder, 'pool')
        for row in table:
            team(pool, row['number'], wins=row['wins'], losses=row['losses'], earned_runs=row['scored'],
                 runs_allowed=row['allowed'],
                 win_loss_percentage=f"{row['wins'] / max(1, row['wins'] + row['losses']):.3f}")
    # The title draws this list line by line with the pools as columns, and the user's logo always in the first place.
    holder = node(mini, 'all_wbc_teams')
    rows[0].sort(key=lambda row: bool(row['number']))
    for line in zip(*rows):
        for row in line:
            team(holder, row['number'], wins=row['wins'], losses=row['losses'])
    schedule = node(mini, 'schedule')
    if not rounds:
        for games in pool_days(run):
            day = node(schedule, 'day', num_games=len(games))
            for home, away in games:
                node(day, 'game', home_team=home, away_team=away)
        return
    holder = node(mini, 'wbc_brackets')
    for number in range(3):
        parent = node(holder, 'bracket')
        for away, home in rounds[number] if number < len(rounds) else ():
            pool, runs = node(parent, 'pool'), played.get((number + 5, home, away))
            for club, place in ((away, 1), (home, 0)):
                team(pool, club, use_wbc_logo=0, score=runs[place] if runs else 0,
                     winner=str(bool(runs and runs[place] > runs[1 - place])).lower())
        for names in WAITING[number] if number >= len(rounds) else ():
            pool = node(parent, 'pool')
            for name in names:
                node(pool, 'team', team_index=-1, name=name, location='', special_logo_id=0, jersey_team_id=0,
                     use_wbc_logo=1, score=0, winner='false')
    for pairs in rounds:
        series = node(schedule, 'series')
        for away, home in pairs:
            node(series, 'game', home_team=home, away_team=away)
    # By a list right here the title finds the park of the user's quarterfinal: its first two are played in Houston,
    # the others in Miami. That is Quarterfinals 1 to 4 by number, which is not the order of the page.
    series = node(mini, 'series')
    for place in (0, 2, 1, 3):
        away, home = rounds[0][place]
        node(series, 'game', home_team=home, away_team=away)
