"""Saved local Mini Seasons leagues backed by the LE90 clubs."""

import random
import uuid
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass

import dd_growth
import dd_mini_stats
import dd_progression
import dd_quest
import dd_wbc
from dd_economy import DDRequestError
from dd_mini_catalog import CHALLENGES, CLASSIC, SEASONS, THEMES
from dd_mini_progress import emit_missions, grant_goals, match_skill, record_goals, reward_totals, skill_label


SUB_MODES = (6, 7)
GAME_LENGTH = 3
SEASON_COVERS = {
    34100: 'MINISEASONS_SPOOKY',
    34150: 'MINISEASONS_POSTSEASON',
    34200: 'MINISEASONS_MOONSHOT',
    34250: 'MINISEASONS_PIPELINE',
    34300: 'MINISEASONS_TRADEDEADLINE',
    34350: 'MINISEASONS_HOF',
    34400: 'MINISEASONS_ASG',
    34450: 'MINISEASONS_GAUNTLET',
    34500: 'MINISEASONS_SUMMER',
    34550: 'MINISEASONS_VINTAGE',
    34600: 'MINISEASONS_MURAL',
    34650: 'MINISEASONS_CITYSCAPES',
    34700: 'MINISEASONS_NEWTHREADS',
    34800: 'MOM_PRO_WBC_BKG',      # Fastball port: a wide banner; show26-pc's square icon is stretched across the tile
}
CPU_OWNERS = tuple(range(21001, 21008))
CPU_PARKS = (44, 42, 45, 40, 46, 43, 41)        # their ballparks, in Cairo and so on, by the title's numbers
# The title assigns these club names, logos and uniforms by fixture slot.
CPU_CLUB_NAMES = (
    ('Cairo', 'Cats', 'CAI'),
    ('Liechtenstein', 'Whales', 'LIW'),
    ('Lima', 'Lemurs', 'LIM'),
    ('London', 'Lords', 'LON'),
    ('New Orleans', 'Pinheads', 'NOP'),
    ('Seoul', 'Singers', 'SS'),
    ('Tokyo', 'Kaiju', 'TOK'),
)
SQUAD_TYPES = frozenset(map(str, range(6, 14)))
PLAYOFF_WINS = 3                # best of five, as the title says; runs from before that was known are best of three
HOME_FIELD = {3: (0, 0, 1, 1, 0), 2: (0, 1, 0)}     # which of a series' two clubs, the better one first, has each game
# The title's number for how far a season is. At 3 it opens the End of Season Overview before the playoffs.
STATES = {'regular': 0, 'quarterfinal': 3, 'semifinal': 3, 'final': 4, 'eliminated': 5, 'champion': 6}
SQUAD_NOTE = 'squad_note_a0asz_3_'      # the text about an opponent's squad; only the hash of the name is known


def season_days():
    ring = list(range(8))
    rounds = []
    for _ in range(7):
        rounds.append([(ring[i], ring[7 - i]) for i in range(4)])
        ring[1:] = ring[-1:] + ring[1:-1]
    return [[pair if (cycle + day) % 2 == 0 else pair[::-1] for pair in fixtures]
            for cycle in range(4) for day, fixtures in enumerate(rounds)]


DAYS = season_days()


def regular_days(run):
    return DAYS[:run.get('season_length', len(DAYS))]


def games(run, season):
    """How many games a season has before its playoffs."""
    return dd_wbc.POOL_GAMES if season.tournament else len(regular_days(run))


def percent(run, season):
    """How much of a season is played."""
    whole = games(run, season) + (len(dd_wbc.ROUNDS) if season.tournament else 0)
    return min(100, 100 * len(run.get('results', ())) // max(1, whole))


def scoped(params):
    return ('mini_run_id' in params or 'mini_cpu_idx' in params
            or str(params.get('squad_type', '')) in SQUAD_TYPES)


def active_id(state):
    active = state.get('mini_active', CLASSIC.id)
    return active if active in SEASONS else CLASSIC.id     # a season that was taken out of the list


def get_run(state, identifier):
    if identifier == CLASSIC.id:
        return state.get('mini_season')
    run = state.get('mini_seasons', {}).get(str(identifier))
    if run is not None and SEASONS[identifier].tournament and 'country' not in run:
        # From before the tournament had its countries: a season against MLB clubs, which can't go on.
        run = dict({key: run[key] for key in ('squad', 'receipts', 'once_goals') if key in run},
                   results=[], pending=None, country=0)
    return run


def started(run):
    """Whether the season is under way. One that was only looked at still shows its setup."""
    return bool(run.get('started') or run['results'] or run['pending'] is not None)


def selected_season(state, params):
    identifiers = set()
    for field in ('run_id', 'mini_run_id', 'goal_id', 'theme_id'):
        if not (identifier := int(params.get(field, 0) or 0)):
            continue
        catalogue = {'goal_id': CHALLENGES, 'theme_id': THEMES}.get(field, SEASONS)
        if identifier not in catalogue:
            raise DDRequestError('Unknown Mini Seasons challenge.')
        identifiers.add(catalogue[identifier].id)
    if len(identifiers) > 1:
        raise DDRequestError('The requested Mini Seasons IDs differ.')
    return SEASONS[next(iter(identifiers), active_id(state))]


def require_run(state, season):
    run = get_run(state, season.id)
    if run is None:
        raise DDRequestError('Start the Mini Season first.')
    return run


def with_run(state, season, run):
    if season.id == CLASSIC.id:
        return dict(state, mini_season=run)
    return dict(state, mini_seasons={**state.get('mini_seasons', {}), str(season.id): run})


def report_receipt(state, game_uuid):
    classic = state.get('mini_season', {})
    for run in (classic, *state.get('mini_seasons', {}).values()):
        if game_uuid in run.get('receipts', {}):
            return run['receipts'][game_uuid]
    return None


def game_options(dd, params):
    season = selected_season(dd.state, params)
    run = get_run(dd.state, season.id) or {}
    default_length = 9 if params.get('game_type') == 'ARENAMINIS9' else GAME_LENGTH
    requested = params.get('difficulty')
    skill = skill_label(requested) if requested is not None else run.get('skill', 'Rookie')
    if skill is None:
        raise DDRequestError('Unsupported Mini Seasons difficulty.')
    return skill, run.get('game_length', default_length)


def club_identity(slot, season=CLASSIC):
    if season.tournament:
        return dd_wbc.identity(slot)
    location, name, abbreviation = CPU_CLUB_NAMES[slot - 1]
    return dict(location=location, name=name, abbreviation=abbreviation)


def table_team(dd, season, slot, team_id, account_id):
    if slot == 0:
        return dict(dd.state['team'], id=team_id, owner_id=account_id, stadium_index=0)
    club = season.clubs[slot - 1]
    owner, stadium = dd_wbc.owner(slot) if season.tournament else (CPU_OWNERS[slot - 1], CPU_PARKS[slot - 1])
    return dict(dd.clubs[club][0], owner_id=owner, stadium_index=stadium, **club_identity(slot, season))


def summary_team(team):
    owner = team.get('owner_id')
    if owner not in CPU_OWNERS:
        return team
    return dict(team, **club_identity(CPU_OWNERS.index(owner) + 1))


def regular_results(run, season):
    for day, result in enumerate(run.get('results', ())[:len(regular_days(run))]):
        yield result
        for home, away in DAYS[day][1:]:
            # Deterministic results give CPU clubs records without changing any played fixture.
            winner, loser = ((home, away) if (day * 7 + home * 3 + away + season.id) % 5 < 3 else (away, home))
            yield dict(winner=winner, loser=loser)


def rankings(run, season):
    records = [[0, 0] for _ in range(8)]
    for result in regular_results(run, season):
        records[result['winner']][0] += 1
        records[result['loser']][1] += 1
    order = sorted(range(8), key=lambda slot: (-records[slot][0], records[slot][1], slot))
    return records, order


@dataclass(frozen=True)
class Playoffs:
    """A season's playoffs as they stand."""
    phase: str                  # 'semifinal', 'final', 'champion' or 'eliminated'
    fixture: tuple | None       # the user's next game, (home, away)
    reached: frozenset          # milestones
    series: tuple               # the semifinals 1 v 4 and 2 v 3, then the final once it is known: (clubs, their wins)
    own: tuple                  # the user's games in the series at hand, 1 for a win


def fixtures(pair, order, need):
    """A series' games as (home, away), up to the last it can have."""
    better, other = sorted(pair, key=order.index)
    return [(other, better) if away else (better, other) for away in HOME_FIELD[need]]


def playoffs(run, order):
    days, need = len(regular_days(run)), run.get('series_wins', 2)
    results = [int(result['winner'] == 0) for result in run['results']]
    season, left = results[:days], results[days:]
    if 0 not in order[:4]:
        return Playoffs('eliminated', None, frozenset(), (), ())
    first, second, third, fourth = order[:4]
    pairs, series, reached = ((first, fourth), (second, third)), [], {'qualify'}
    for phase in ('semifinal', 'final'):
        reached.add(phase)
        own = []
        while left and need not in (own.count(0), own.count(1)):
            own.append(left.pop(0))
        over = need in (own.count(0), own.count(1))
        for pair in pairs:
            if 0 in pair:
                mine, wins = pair, (own.count(1), own.count(0))
                series.append((pair, wins if pair[0] == 0 else wins[::-1]))
            else:       # the better club wins, game by game with the user's own series
                losses = (sum(season) + sum(pair)) % need
                shown = need + losses if over else min(len(own), need + losses)
                lost = min(shown // 2, losses)
                series.append((pair, (shown - lost, lost)))
        if not over:
            return Playoffs(phase, fixtures(mine, order, need)[len(own)], frozenset(reached), tuple(series), tuple(own))
        winners = tuple(pair[wins[0] < wins[1]] for pair, wins in series[-len(pairs):])
        if own.count(0) == need:
            if phase == 'semifinal':
                series.append((winners, (0, 0)))
            return Playoffs('eliminated', None, frozenset(reached), tuple(series), tuple(own))
        pairs = winners,
    return Playoffs('champion', None, frozenset(reached | {'champion'}), tuple(series), tuple(own))


def stage(run, season):
    """(phase, the user's next game as (home, away), the milestones reached) of a season under way."""
    if season.tournament:
        return dd_wbc.stage(run)
    if len(run['results']) < len(regular_days(run)):
        return 'regular', DAYS[len(run['results'])][0], frozenset()
    state = playoffs(run, rankings(run, season)[1])
    return state.phase, state.fixture, state.reached


def roster(dd, season, run, slot):
    if slot == 0:
        return dd.cards, run['squad']
    if season.tournament:
        return dd_wbc.squads(dd)[slot]
    _, cards, squad = dd.clubs[season.clubs[slot - 1]]
    return cards, squad


def preview(dd, season, run, slot, name, node, parent, *, lineup=True):
    cards, squad = roster(dd, season, run, slot)
    batters = [cards[row[0]] for row in squad['lineup']]
    pitchers = [cards[item] for item in squad['starters']]

    def average(players, index):
        return sum(card.attributes[index] for card in players) // len(players)

    row = node(parent, 'squad', name=name, overall=average(batters + pitchers, 3),
               pitching=average(pitchers, 3), contact=average(batters, 5), power=average(batters, 7),
               speed=average(batters, 15), defense=average(batters, 20))
    if slot:
        stars = sorted(batters + pitchers, key=lambda card: -card.rank)[:3]
        names = [f'{card.first} {card.last}' for card in stars]
        row.set(SQUAD_NOTE, 'Key players include {}, {} and {}.'.format(*names))
    for title, players in (('lineup', batters), ('rotation', pitchers)) if lineup else ():
        group = node(row, title)
        for card in players:
            node(group, 'item', **card.fields(), **card.lineup_text(card.position))
    return row


def show_run(dd, season, run, response, node, team_id, account_id, *, new=False, first=False):
    """The season's pages. `first`: the first look since the last game, for which the title is on its playoffs page if
    that game was one of the playoffs."""
    clubs = range(len(season.clubs) + 1)
    teams = [table_team(dd, season, slot, team_id, account_id) for slot in clubs]
    mini = node(response, 'mini_season', run_id=season.id, guid=season.id, is_new=int(new), name=season.name,
                time_played=run['seconds'], cpu_sim_day=-1, cpu_sim_game=-1, pitcher_energy='',
                theme_id=season.theme_id, game_length=run.get('game_length', GAME_LENGTH),
                season_length=games(run, season))
    previews = node(response, 'squads')
    seen = dd_wbc.opponents(run) if season.tournament else clubs
    squads = [preview(dd, season, run, slot, teams[slot]['name'], node, previews, lineup=slot in seen)
              for slot in clubs]

    def club(slot, results, **values):
        team, pairs = teams[slot], [(result['winner'], result['loser']) for result in results]
        node(mini, 'team', index=slot, name=team['name'], location=team['location'], abbrev=team['abbreviation'],
             overall=squads[slot].get('overall'), teamPlayerId=team['owner_id'], stadiumId=team['stadium_index'],
             known=1, **values,
             **{f'team{other + 1}Record': f'{pairs.count((slot, other))}-{pairs.count((other, slot))}' for other in clubs})

    if season.tournament:
        show_tournament(run, mini, node, teams, squads, club, first)
    else:
        show_league(season, run, mini, node, teams, club, first)
    rows = league(dd, season, run)
    dd_mini_stats.board(node, mini, rows, min(len(run['results']), games(run, season)))
    if season.tournament and mini.get('state') == '6':
        dd_mini_stats.star(node, node(mini, 'wbc_winner'), rows)
    emit_missions(dd, response, node, season, run)


def show_table(rows, club, teams, results, following):
    """The standings, `rows` of (club, wins, losses, wins and losses of the leader)."""
    against = {side: other for home, away in following for side, other in ((home, away), (away, home))}
    for slot, wins, losses, leader_wins, leader_losses in rows:
        club(slot, results, wins=wins, losses=losses, win_percent=f'{wins / max(1, wins + losses):.3f}',
             games_back=f'{((leader_wins - wins) + (losses - leader_losses)) / 2:g}',
             streak=recent_streak(results, slot),
             next_opp=teams[against[slot]]['abbreviation'] if slot in against else '-')


def show_league(season, run, mini, node, teams, club, first):
    days = regular_days(run)
    records, order = rankings(run, season)
    results = tuple(regular_results(run, season)) + tuple(run['results'][len(days):])
    schedule = node(mini, 'schedule')
    post = playoffs(run, order) if len(run['results']) >= len(days) else None
    mini.set('state', str(STATES[post.phase if post else 'regular']))
    if post is None or post.phase == 'eliminated' and not (first and post.series):
        day = len(run['results'])
        mini.set('cur_game', str(day))
        mini.set('results', ','.join(str(int(row['winner'] == 0)) for row in run['results'][:len(days)]))
        show_table([(slot, *records[slot], *records[order[0]]) for slot in order], club, teams, results,
                   days[day] if day < len(days) else ())
        for pairs in days:
            # Without num_games the title finds no opponent and draws the same wrong logo for every club.
            row = node(schedule, 'day', num_games=len(pairs))
            for home, away in pairs:
                node(row, 'game', home_team=home, away_team=away)
        return
    # In the playoffs the title counts the games of the series at hand, and its list of clubs is the bracket: the four
    # of the semifinals by seed, then the two of the final.
    mini.set('cur_game', str(len(post.own)))
    mini.set('results', ','.join(map(str, post.own)))
    mini.set('user_advanced', str(int(first and post.phase == 'final' and not post.own)))
    rows = [(pair[side], wins[side], wins[1 - side]) for pair, wins in post.series for side in (0, 1)]
    for place in (0, 2, 3, 1, 4, 5):
        if place < len(rows):
            slot, wins, losses = rows[place]
            club(slot, results, wins=wins, losses=losses)
        else:
            node(mini, 'team', index=len(teams), name='', wins=0, losses=0, known=0)
    for pair, _ in post.series[2:] or post.series:
        series = node(schedule, 'series')
        for home, away in fixtures(pair, order, run.get('series_wins', 2)):
            node(series, 'game', home_team=home, away_team=away)


def show_tournament(run, mini, node, teams, squads, club, first):
    phase, _, _ = dd_wbc.stage(run)
    rounds, own = dd_wbc.shown_rounds(run), run['results']
    game = next((place for place, pair in enumerate(rounds[-1]) if 0 in pair), 0) if rounds else len(own)
    for key, value in dict(dd_wbc.fields(run), state=4 if phase == 'semifinal' else STATES[phase], cur_game=game,
                           results=','.join(str(int(row['winner'] == 0)) for row in own[:dd_wbc.POOL_GAMES]),
                           user_advanced=int(first and phase in ('semifinal', 'final'))).items():
        mini.set(key, str(value))
    for slot, row in enumerate(squads):
        row.set('special_logo_id', str(dd_wbc.logo(run, slot)))
    results = dd_wbc.results(run)
    for slot, behind in dd_wbc.standings(run):
        club(slot, results, wins=sum(result['winner'] == slot for result in results),
             losses=sum(result['loser'] == slot for result in results), games_back=f'{behind:g}')
    dd_wbc.show(run, teams[0], mini, node)


def league(dd, season, run):
    """The statistics of everyone in the league (dd_mini_stats)."""
    results = dd_wbc.results(run) if season.tournament else regular_results(run, season)
    played = Counter(club for result in results for club in (result['winner'], result['loser']))
    clubs = [(slot, *roster(dd, season, run, slot), played[slot]) for slot in played if slot]
    return dd_mini_stats.league(dd, run, clubs, run.get('game_length', GAME_LENGTH))


def recent_streak(results, slot):
    outcome = ''
    length = 0
    for result in reversed(results):
        current = 'W' if result['winner'] == slot else 'L' if result['loser'] == slot else ''
        if not current:
            continue
        if outcome and current != outcome:
            break
        outcome = current
        length += 1
    return f'{outcome}{length}' if length else '-'


def show_team(dd, season, run, response, params):
    owners = dd_wbc.OWNERS if season.tournament else CPU_OWNERS
    if 'mini_cpu_idx' in params:
        slot = int(params['mini_cpu_idx'])
    elif int(params.get('player_id', 0)) in owners:
        slot = owners.index(int(params['player_id'])) + 1
    else:
        slot = int(params.get('squad_type', 6)) - 6
    if not 0 <= slot <= len(season.clubs):
        raise DDRequestError('Unknown Mini Seasons team.')
    results = dd_wbc.results(run) if season.tournament else tuple(regular_results(run, season))
    record = dict(wins=sum(result['winner'] == slot for result in results),
                  losses=sum(result['loser'] == slot for result in results))
    if slot == 0:
        dd.view_team(response, squad_override=run['squad'], team_overrides=dict(record, mini_cpu=0))
    else:
        cards, squad = roster(dd, season, run, slot)
        dd.view_team(response, season.clubs[slot - 1], squad_override=squad, cards_override=cards,
                     team_overrides=dict(record, mini_cpu=1, **club_identity(slot, season)))


def record_result(dd, report, digest, account_id, account_name, created_at, team_id):
    state = dd.state
    game_uuid = report['game_uuid']
    if str(uuid.UUID(game_uuid)) != game_uuid:
        raise DDRequestError('Invalid Mini Seasons UUID.')
    receipt = report_receipt(state, game_uuid)
    if receipt:
        if receipt['digest'] != digest:
            raise DDRequestError('Conflicting Mini Seasons report.')
        return 'duplicate'
    season = SEASONS[active_id(state)]
    run = deepcopy(require_run(state, season))
    _, matchup, _ = stage(run, season)
    if run['pending'] != len(run['results']) or matchup is None:
        raise DDRequestError('No matching Mini Seasons fixture.')
    slots = dict(zip(('home', 'away'), matchup, strict=True))
    teams = {side: table_team(dd, season, slot, team_id, account_id) for side, slot in slots.items()}
    # The title has a way of its own to dress up a country, so in the tournament only the user's side is checked.
    known = {side: slot for side, slot in slots.items() if slot == 0 or not season.tournament}
    player_ids_match = all(report['players'][side] in ((account_id,) if slot == 0 else (0, teams[side]['owner_id']))
                           for side, slot in known.items())
    lengths = {run.get('game_length', GAME_LENGTH)}
    if season.id == CLASSIC.id:
        # Preview reports used one live inning regardless of the saved setting.
        lengths.add(1)
    if (any(report['teams'][side] != teams[side]['id'] for side in known)
            or not player_ids_match or report['scheduled'] not in lengths
            or report['outcome'] not in ('FINISHED', 'QUIT', 'QUIT_ON')):
        raise DDRequestError('The report does not match the scheduled Mini Seasons game.')
    totals = report['totals']
    if report['outcome'] == 'FINISHED' and totals['home']['runs'] == totals['away']['runs']:
        raise DDRequestError('A finished Mini Seasons game needs a winner.')
    state = with_run(state, season, run)
    side = 'home' if slots['home'] == 0 else 'away'
    from dd import ids
    squad = set(ids(run['squad']))
    # A game that is quit is lost, and the season goes on: 9-0 as a forfeit unless the other club was ahead.
    won = dd_growth.winner(report, side)
    lost = 'away' if won == 'home' else 'home'
    runs = {place: totals[place]['runs'] for place in slots}
    if runs[won] <= runs[lost]:
        runs = {won: 9, lost: 0}
    run['results'].append(dict(winner=slots[won], loser=slots[lost], home=slots['home'], away=slots['away'],
                               runs=[runs['home'], runs['away']]))
    if season.tournament:
        dd_wbc.play_others(dd, run)
    _, _, reached = stage(run, season)
    aggregate = record_goals(dd, run, season, report, side, reached, match_skill(report))
    stats = run.setdefault('stats', {})
    for key in ('hits', 'runs', 'home_runs', 'strikeouts', 'total_bases', 'stolen_bases', 'pitching_outs'):
        stats[key] = stats.get(key, 0) + aggregate.get(key, 0)
    players = run.setdefault('player_stats', {})
    for item, line in report.get('card_stats', {}).get(side, {}).items():
        if int(item) in squad and line.get('stats'):
            row = players.setdefault(str(item), {})
            for key, value in line['stats'].items():
                row[key] = row.get(key, 0) + value
    dd_progression.record_game(state, report, side, mode='Mini Seasons', dd=dd, card_ids=squad)
    awards = grant_goals(dd, state, run, season)
    for place, team in teams.items():
        team['owner_name'] = account_name if slots[place] == 0 else 'CPU'
    skill = dd_quest.reported_skill(report, dd_quest.ROOKIE_SKILL)
    run['receipts'][game_uuid] = dict(digest=digest, teams=teams, created_at=created_at, mode='Mini Seasons',
                                    goal_awards=awards, run_id=season.id, skill_level=skill,
                                    skill_name=dd_quest.DIFFICULTIES[skill - dd_quest.ROOKIE_SKILL],
                                    **{key: report[key] for key in
                                       ('sub_mode', 'outcome', 'totals', 'line_score', 'scheduled')})
    run['pending'] = None
    dd.save(state)
    return 'accepted'


def view_challenges(dd, response, node):
    from dd import ids

    for season in SEASONS.values():
        run = get_run(dd.state, season.id)
        begun = run is not None and started(run)
        now = run if begun else dict(results=[])
        if season.tournament:
            wins, losses, rank = dd_wbc.place(now)
        else:
            records, order = rankings(now, season)
            (wins, losses), rank = records[0], order.index(0) + 1
        totals = reward_totals(dd, season.goals)
        squad = ids(run['squad']) if run else ()
        overall = sum(dd.cards[item].rank for item in squad) // max(1, len(squad))
        length = games(now, season)
        # With start 0 the title shows the season's setup, with 1 it goes on with the season.
        row = node(response, 'challenge', mission_id=season.challenge_id, run_id=season.id if run else 0,
                   start=int(begun), classic=int(season.id == CLASSIC.id), cur_game=wins + losses, max_games=length,
                   wins=wins, losses=losses, rank=rank, seconds_played=now.get('seconds', 0), name=season.name,
                   description=season.description, texture=SEASON_COVERS.get(season.id, 'MINISEASONS_CLASSIC'),
                   time_left='', time_colour=0, theme_id=season.theme_id,
                   game_length=now.get('game_length', GAME_LENGTH), season_length=length, overall=overall,
                   **{f'reward_{kind}': value for kind, value in totals.items()})
        emit_missions(dd, row, node, season, run or {})


def enter(dd, season, response, params, node, team_id, account_id):
    state = dd.state
    prior = active_id(state)
    if prior != season.id and (get_run(state, prior) or {}).get('pending') is not None:
        raise DDRequestError('Finish the pending Mini Seasons fixture before switching seasons.')
    requested = int(params.get('game_length', 0) or 0)
    if requested not in (0, 1, 3, 9):
        raise DDRequestError('Unsupported Mini Seasons game length.')
    season_length = int(params.get('season_length', 0) or 0)
    if season_length not in (0, 7, 28):
        raise DDRequestError('Unsupported Mini Seasons season length.')
    saved = get_run(state, season.id)
    past = saved or {}
    # 0 is a season that is picked, or looked at again. 1 is Start, at the end of its setup, and also Restart ("start
    # this season over?"), after which it is back at its setup. 2 is Yes on "Your current season has ended".
    command = int(params.get('start_new', 0) or 0)
    begun = saved is not None and started(saved)
    again = begun and (command == 1 or command == 2 and stage(saved, season)[1] is None)
    run = saved
    if not begun or again:
        run = dict(squad=past['squad'] if past.get('own_squad') and not again else deepcopy(dd.active_squad()),
                   own_squad=bool(past.get('own_squad') and not again), results=[], pending=None,
                   receipts=past.get('receipts', {}), once_goals=past.get('once_goals', {}),
                   game_length=requested if requested in (3, 9) else past.get('game_length', GAME_LENGTH),
                   season_length=season_length or len(regular_days(past)), series_wins=PLAYOFF_WINS, shown=0,
                   started=command == 2 and again or command == 1 and not again)
        if season.tournament:
            country = int(params.get('team_replace_index', 0) or 0)
            country = country if 0 < country <= len(season.clubs) else past.get('country', 0)
            run.update(country=country if run['started'] else 0, started=run['started'] and country > 0)
        if run['started']:
            run['seed'] = random.randrange(1 << 30)
    if not dd.legal(run['squad'], state, unlocked=dd.unlock_all_cards):
        run = dict(run, squad=deepcopy(dd.active_squad()), own_squad=False)     # "unlock all cards" was turned off
    first = run.get('shown', len(run['results'])) != len(run['results'])
    # The title counts the seconds spent in the season and tells how many are new.
    run = dict(run, shown=len(run['results']), seconds=run.get('seconds', 0) + int(params.get('time_delta', 0) or 0))
    if prior != season.id or run != saved:
        dd.save(with_run(dict(state, mini_active=season.id), season, run))
    show_run(dd, season, run, response, node, team_id, account_id, new=not begun or again, first=first)


def keep_squad(dd, season, run, squad):
    if run['pending'] is not None:
        raise DDRequestError('Finish the pending Mini Seasons fixture before editing the squad.')
    dd.save(with_run(dd.state, season, dict(run, squad=squad, own_squad=True)))


def squad_route(dd, season, run, response, route, params, node):
    method = route.rsplit('.', 1)[-1]
    if method in ('view_lineup', 'generate_lineup', 'view_inventory'):
        squad = dd.best_squad(dd.playable(dd.state)) if method == 'generate_lineup' else None
        if squad is not None:
            keep_squad(dd, season, run, squad)
        dd.lineup(response, squad_override=squad or run['squad'])
        response.find('arena_lineups').set('is_season_squad', '1')
    elif method == 'filter_inventory':
        dd.inventory(response, params, squad_override=run['squad'])
    elif method == 'get_filter':
        dd.squad_filters(response)
    elif method in ('assign_player', 'swap_position', 'swap_player'):
        squad = dd.edit(route, params, squad_override=run['squad'])
        keep_squad(dd, season, run, squad)
        dd.lineup(response, squad_override=squad)
    elif method == 'content_season_check':
        node(response, 'info', current_szn=season.theme_id, is_squad_eligible=1)
    elif method == 'get_loading_screen':
        loading_screen(dd, season, run, response, params)
    else:
        return False
    return True


def loading_screen(dd, season, run, response, params):
    """The cards on the page while a game loads. Both sides carry the user's team ID here, so it's their squad types
    that tell who plays, as in arena_team.view."""
    slots = {side: int(params.get(field, 6)) - 6 for side, field in (('home', 'home_squad_type'),
                                                                     ('away', 'away__squad_type'))}
    if all(0 <= slot <= len(season.clubs) for slot in slots.values()):
        dd.loading_screen(response, {side: roster(dd, season, run, slot) if slot
                                     else (dd.grown_squad(run['squad']), run['squad']) for side, slot in slots.items()})


def reply(dd, response, route, params, node, team_id, account_id):
    method = route.rsplit('.', 1)[-1]
    if method == 'view_challenges':
        view_challenges(dd, response, node)
        return True
    season = selected_season(dd.state, params)
    if method == 'enter':
        enter(dd, season, response, params, node, team_id, account_id)
        return True
    if method == 'start_game' and season.id != active_id(dd.state):
        raise DDRequestError('Open the selected season before starting its game. A different season may be pending.')
    run = require_run(dd.state, season)
    if route == 'arena_team.view':
        show_team(dd, season, run, response, params)
    elif route.startswith('arena_squad.'):
        return squad_route(dd, season, run, response, route, params, node)
    elif method == 'start_game':
        day = len(run['results'])
        if stage(run, season)[1] is None:
            raise DDRequestError('This Mini Season is complete.')
        if run['pending'] != day:
            dd.save(with_run(dd.state, season, dict(run, pending=day)))
        node(response, 'mini_season', run_id=season.id, cur_game=day)
    elif method == 'score_cpu_game':
        node(response, 'cpu_stat', cpu_sim_day=-1, cpu_sim_game=-1)
    elif method == 'view_stats':
        for side in ('home', 'away'):
            node(response, f'{side}_stats')
    elif method == 'awards':
        dd_mini_stats.awards(node, response, league(dd, season, run), min(len(run['results']), games(run, season)))
        emit_missions(dd, response, node, season, run)
    elif method != 'load':
        return False
    return True
