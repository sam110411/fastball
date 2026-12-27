"""The Moments of the programs and of Team Affinity: their menu, the two teams, how they start and what they pay.

The title asks for everything by number. A Moment's is its program's times a hundred and its place there (dd_programs'
moment_id), its set's the same with a zero, and its two teams have ten times the Moment's, and one or two. Nobody's own
squad plays, except against the All-Time Teams: the user gets the card's club, or the country, with the card in it.
"""

import hashlib
import json
import uuid
from copy import deepcopy
from dataclasses import dataclass

import dd_affinity as affinity
import dd_cosmetics as cosmetics
import dd_economy as economy
import dd_moments as moments
import dd_programs as programs
import dd_storylines as storylines
import dd_wbc as wbc
from dd_growth import SKILL_NAMES
from dd_packs import WBC_UNIFORM_KITS
from dd_progression import end_game
from dd_rewards import card_index, normalized, resolve

GROUPS = {              # the kind of program: number, name, picture, SDS's
    programs.THEMED: (26701, 'Themed Programs', 'MOM_THEMED_MENU_BKG'),
    programs.SPOTLIGHT: (26703, 'Spotlight Programs', 'MOM_SPOTLIGHT_BKG'),
    programs.PLAYER: (26702, 'Player Programs', 'MOM_PLAYER_MENU_BKG'),
    affinity.AFFINITY: (26704, 'Team Affinity', 'MOM_TEAMAFFINITY_BKG')}
SET_NAMES = {'WBC Pool A': 'World Baseball Classic Pool A', 'All-Time Teams EXTREME': 'All-Time Teams Extreme',
             'Joshua Báez Program': 'Pipeline Joshua Báez'}
PARKS = {               # what a program's name or a Moment's text says of the park
    'Field of Dreams': 'FIELD_OF_DREAMS', 'Old Yankee': 'YANKEE_STADIUM_OLD', 'Shea Stadium': 'SHEA_STADIUM',
    'Metrodome': 'HUBERT_H_HUMPHREY', 'Old Miami': 'OLD_MIAMI', 'Old Atlanta': 'OLD_ATLANTA', 'Old Texas': 'OLD_TEXAS'}
COUNTRIES = {country.name: number for number, country in enumerate(wbc.COUNTRIES, 1)}
KITS = {club: kit for _, _, club, kit in WBC_UNIFORM_KITS}
RECEIPTS = 20           # results kept to not count one twice
LOCKED = 1


@dataclass(frozen=True)
class Moment:
    program: object
    task: object
    number: int
    set: int
    set_name: str
    group: tuple
    picture: str

    @property
    def scene(self):
        return self.task.scene

    @property
    def rival(self):
        """The number of the club that the other team is, or is made from; a country has none."""
        name = self.scene.rivals[0]
        return None if name in COUNTRIES else {'AL': 0, 'NL': 15, 'MLB': 0}.get(name, affinity.CLUB_IDS.get(name))


def build():
    for program in programs.PROGRAMS.values():
        if program.group not in GROUPS:
            continue
        group = GROUPS[program.group]
        name = f'{program.short} Program' if program.group == programs.PLAYER else program.short
        for task in program.tasks:
            if task.scene:
                yield Moment(program, task, programs.moment_id(program, task), program.id * 100,
                             SET_NAMES.get(name, name), group, program.picture or group[2])
    group = GROUPS[affinity.AFFINITY]
    for role, kind in enumerate(('Hitters', 'Pitchers')):
        for program in affinity.TRACKS:
            division = program.club // 5
            task = [task for task in program.tasks if task.scene][role]
            yield Moment(program, task, programs.moment_id(program, task), 27000 + division * 2 + role,
                         f'Team Affinity: Jolt {kind} - {affinity.DIVISION_KEYS[division]}', group, group[2])


MOMENTS = {moment.number: moment for moment in build()}
SETS = {}
for made in MOMENTS.values():
    SETS.setdefault(made.set, []).append(made)
TEAMS = {number * 10 + side: number for number in MOMENTS for side in (1, 2)}


# ---- who plays -------------------------------------------------------------------------------------------------------
def actor(dd, scene):
    """The card that the user plays as; without it on the card list his best one for the job. None: a whole team."""
    if scene.actor is None:
        return None
    card = dd.cards.get(resolve(dd, scene.actor))
    if card is None:
        pitcher = programs.goal_mode(scene) == 'pitching'
        key = normalized(scene.actor.name)
        others = [card for card in (*card_index(dd).get(key, ()), *dd.reward_roster.get(key, ()))
                  if (card.position == 0) == pitcher]
        card = max(others, key=lambda card: (card.rank, card.item), default=None)
    return card


def home(dd, moment):
    """The number of the user's club, or the country's name; the rival's where his own squad plays."""
    scene = moment.scene
    if scene.club in COUNTRIES:
        return scene.club
    if scene.club:
        return affinity.CLUB_IDS[scene.club]
    card = actor(dd, scene)
    return card.team if card and card.team in dd.clubs else moment.rival


def roster(dd, team):
    """(cards, squad) of a club or country, to be changed."""
    cards, squad = wbc.squads(dd)[COUNTRIES[team]] if team in COUNTRIES else dd.clubs[team][1:]
    return dict(cards), deepcopy(squad)


def enlist(dd, cards, squad, actor):
    """Put the card into a squad: a hitter bats first, at his position, a pitcher starts. No other card of his stays."""
    everybody = {card.player_id for card in cards.values()} | {actor.player_id}
    if actor.position:
        active = 'lineup'
        slot = next((index for index, (_, position) in enumerate(squad[active]) if position == actor.position),
                    len(squad[active]) - 1)
        starting, position = squad[active][slot]
        squad[active][slot] = [actor.item, position]
    else:
        active, slot = 'starters', 0
        starting = squad[active][slot]
        squad[active][slot] = actor.item
    for role, men in squad.items():
        for index, row in enumerate(men):
            item = row[0] if role == 'lineup' else row
            if (role, index) == (active, slot) or cards[item].player_id != actor.player_id:
                continue
            other = starting
            if role == 'relief':
                spare = max((card for card in dd.local_cards.values() if card.position == 0 and not card.starter
                             and card.player_id not in everybody), key=lambda card: (card.rank, -card.item))
                cards[spare.item], other = spare, spare.item
            men[index] = [other, row[1]] if role == 'lineup' else other
    if active == 'lineup':
        squad[active].insert(0, squad[active].pop(slot))
    cards[actor.item] = actor


def strike(dd, cards, squad, actor):
    """Take the player out of the other team, where the roster still has him after a trade. The next starter or the man
    on the bench for his position takes over, and an ordinary player fills the squad up."""
    place = next(((role, index) for role, men in squad.items() for index, row in enumerate(men)
                  if cards[row[0] if role == 'lineup' else row].player_id == actor.player_id), None)
    if place is None:
        return
    role, index = place
    men, bench = squad[role], squad['bench']
    gone = cards[men[index][0] if role == 'lineup' else men[index]]
    everybody = {card.player_id for card in cards.values()}
    spare = max((card for card in dd.local_cards.values() if card.player_id not in everybody and card.rank <= 75
                 and (card.position, card.starter) == (gone.position, gone.starter)),
                key=lambda card: (card.rank, -card.item))
    cards[spare.item] = spare
    if role == 'lineup':
        other = next((place for place, item in enumerate(bench) if cards[item].position == gone.position), None)
        men[index][0] = spare.item if other is None else bench[other]
        if other is not None:
            bench[other] = spare.item
    else:
        men[index] = spare.item
        if role == 'starters':
            men.append(men.pop(index))


def all_time(dd, names):
    """A team of the best cards of some clubs, on the squad of the first one."""
    clubs = ({'AL': range(15), 'NL': range(15, 30), 'MLB': range(30)}.get(names[0])
             or [affinity.CLUB_IDS[name] for name in names])
    cards, squad = roster(dd, clubs[0])
    best = sorted((card for card in dd.cards.values() if card.team in clubs), key=lambda card: (-card.rank, card.item))
    taken = {cards[row[0] if role == 'lineup' else row].player_id for role, men in squad.items() for row in men}
    for role, men in squad.items():
        for index, row in enumerate(men):
            item, place = row if role == 'lineup' else (row, None)
            before = cards[item]
            taken.discard(before.player_id)
            card = next((card for card in best if card.player_id not in taken and card.rank >= before.rank
                         and (card.position > 0 if place == 9 else card.position == before.position)
                         and card.starter == before.starter), before)
            cards[card.item] = card
            taken.add(card.player_id)
            men[index] = [card.item, place] if role == 'lineup' else card.item
    return cards, squad


def view_team(dd, response, moment, own):
    """One of the two teams, as the title asks for it. The user's own begins the Moment."""
    scene = moment.scene
    fields = dict(id=moment.number * 10 + (1 if own else 2), use_dh='true')
    if own and scene.all_time:
        # The created uniform goes by the team's own number.
        kept = dd.team_attrs()
        fields.update({side: fields['id'] for side in ('home_uniform_team_id', 'away_uniform_team_id')
                       if kept[side] == kept['id']})
        dd.view_team(response, team_overrides=fields)
    else:
        team = home(dd, moment) if own else scene.rivals[0] if moment.rival is None else moment.rival
        cards, squad = all_time(dd, scene.rivals) if scene.all_time else roster(dd, team)
        card = actor(dd, scene)
        if card and own:
            enlist(dd, cards, squad, card)
        elif card and not scene.all_time:
            strike(dd, cards, squad, card)
        if team in COUNTRIES:
            country = wbc.COUNTRIES[COUNTRIES[team] - 1]
            kit = KITS[country.uniform] + (not own)         # the road uniform for the other one
            uniform = country.uniform | kit << 16 | kit << 32 | kit << 48
            fields.update(jersey_team_id=country.uniform, jersey_index=kit, jersey_index_away=kit,
                          home_uniform_team_id=uniform, away_uniform_team_id=uniform, location='Team',
                          name=country.name, abbreviation=country.abbreviation)
            team = 0
        else:
            fields['jersey_team_id'] = team
            if not own:
                fields.pop('id')            # a club keeps its number
        dd.view_team(response, team, squad_override=squad, cards_override=cards, team_overrides=fields)
    if own and ledger(dd).get('pending') != moment.number:
        save(dd, pending=moment.number)


# ---- the rules -------------------------------------------------------------------------------------------------------
def bases(scene):
    """{base: whose place in the order it is}. Who batted last is on the lowest base."""
    goals = dict(scene.goals)
    runners = goals.get('RBI', 0) - ('HR' in goals)
    taken = range(1, runners + 1) if 'HR' in goals else range(4 - runners, 4)
    return {base: 8 - back for back, base in enumerate(taken)} if runners > 0 else {}


def situation(moment):
    """What the title begins with. A late lead is close, and runs that are asked for win the game."""
    scene = moment.scene
    goals, mode = dict(scene.goals), programs.goal_mode(scene)
    behind = goals.get('RBI', 0) - 1 if 'RBI' in goals else goals['RUNS'] - 1 if 1 < goals.get('RUNS', 0) < 5 else -1
    late = scene.inning or (9 if behind >= 0 else 1)
    ahead = (4 if scene.outs else 1) if mode == 'pitching' and late > 6 else 0
    taken = bases(scene)
    return dict(version=1, name=moment.task.name, inning=late, inningIsTop=mode != 'batting',
                scoreCPU=max(0, behind), scoreUser=ahead, userIsHome=True, balls=0, strikes=0, outs=scene.outs,
                runnerOnFirst=1 in taken, runnerOnSecond=2 in taken, runnerOnThird=3 in taken)


def park(moment, team):
    said = f'{moment.program.name} {moment.task.description}'
    named = next((art for words, art in PARKS.items() if words in said), None)
    if named:
        return cosmetics.PARKS[f'STADIUM_{named}']
    if team in COUNTRIES:
        pools = {(COUNTRIES[name] - 1) // 5 for name in (team, *moment.scene.rivals)}
        return wbc.PARKS[pools.pop() if len(pools) == 1 else -1]        # the last rounds were in Miami
    return moment.rival if moment.scene.all_time else team


def options(dd, moment):
    scene, team = moment.scene, home(dd, moment)
    data = json.loads(moments.options(moment.number * 10 + 1, situation_id=moment.number))
    game, (unit, count) = data['OptionsList'][0], scene.length
    skill = str(moments.ROOKIE + SKILL_NAMES.index(moment.task.difficulty))
    game['GameplaySetupData'].update(HittingDifficulty=skill, PitchingDifficulty=skill, Stadium=str(park(moment, team)),
                                     NumInnings=count if unit == 'innings' else 9)
    game['OpponentTeamData'] = (dict(TeamType='custom_team', TeamId=moment.number * 10 + 2) if moment.rival is None else
                                dict(TeamType='mlb_team', TeamId=moment.rival))
    game['StartingSituationData'].update({('firstBase', 'secondBase', 'thirdBase')[base - 1]: place
                                          for base, place in bases(scene).items()})
    mode, single = programs.goal_mode(scene), actor(dd, scene) is not None
    if single and (unit, mode) == ('game', 'batting'):
        lock, game['DurationData'] = 0, dict(Type='game', Value=1)
    elif single and (unit, mode) == ('outs', 'pitching') and count > 3:
        lock, game['DurationData'] = 1, dict(Type='innings', Value=count // 3)
    else:
        # A win counts once the game is over, which the last of a number of innings is not. A game for a hitter are the
        # 27 outs of his team.
        lock, game['DurationData'] = None, (dict(Type='game', Value=1) if unit == 'innings' else
                                            dict(Type='outs', Value=27) if unit == 'game' else
                                            dict(Type=unit, Value=count))
    if lock is not None:
        # More than one time at bat or half an inning: the title goes from one of his plays to the next and counts only
        # them, as in Storylines. He is the first in his order, or his club's first starter.
        game['UsersTeamData'].update(isPlayerLock=True, isBaserunningOn='SB' in dict(scene.goals), isFieldingOn=False,
                                     Player=0, PlayerLocation=lock)
    return moments.title_json(data)


def identity(team):
    """(uniform's number, abbreviation, logo) of a club or country."""
    if team in COUNTRIES:
        country = wbc.COUNTRIES[COUNTRIES[team] - 1]
        return country.uniform, country.abbreviation, country.logo
    return team, affinity.CLUBS[team].abbreviation, team


def mission(dd, node, parent, moment, order):
    scene, mode = moment.scene, programs.goal_mode(moment.scene)
    own = identity(home(dd, moment))
    if scene.all_time:
        own = 0, dd.state['team'].get('abbreviation', '') if dd.has_team else '', 0
    other = identity(scene.rivals[0] if moment.rival is None else moment.rival)
    text = moment.task.description or ' '.join(f'{goal}.' for goal in (
        *moments.goal_texts(mode, scene.goals), *moments.goal_texts(mode, scene.limits)))
    node(parent, 'SinglesMission', Id=moment.number, GroupId=moment.group[0], SetsId=moment.set, Name=moment.task.name,
         Description=text, Large_Texture=moment.picture, Order=order, StartDate=0, EndDate=0, Timed='false',
         TimeText='', Repeatable='true', NumGames=1, RewardsXp=0, RewardsStubs=0, RewardsItem=0,
         UnlockCriteriaInitialState=state(dd, moment), UnlockCriteriaType=0, UnlockCriteriaDesc='',
         UnlockCriteriaDetail='{}', WinningCriteriaType=0, WinningCriteriaDetail=moments.goals(mode, scene.goals),
         LosingCriteriaType=0, LosingCriteriaDetail=moments.goals(mode, scene.limits, losing=True),
         PerGameOptions=options(dd, moment), UserJerseyTeamId=own[0], OppJerseyTeamId=other[0],
         UserAbbreviation=own[1], OppAbbreviation=other[1], UserLogoIds=own[2], OppLogoIds=other[2],
         # 1: a World Baseball Classic game. Without it the scoreboard has other countries' logos.
         SpecialTeamType=int(moment.rival is None))


# ---- the results -----------------------------------------------------------------------------------------------------
def ledger(dd):
    return (dd.state or {}).get('moments', {})


def save(dd, state=None, **changes):
    state = state or (dd.state if dd.state is not None else economy.new_profile())
    dd.save(dict(state, moments={**state.get('moments', {}), **changes}))


def pending(dd):
    return MOMENTS.get(ledger(dd).get('pending'))


def won(dd, moment):
    return bool(programs.saved_program(dd.state or {}, moment.program).get('units', {}).get(moment.task.key))


def state(dd, moment):
    if moment.scene.all_time and not dd.has_team:
        return LOCKED
    return moments.COMPLETE if won(dd, moment) else moments.AVAILABLE


def settle(dd, moment, params):
    game, outcome = str(params.get('game_uuid', '')), params.get('game_state')
    if (str(uuid.UUID(game)) != game or int(params.get('game_id', -2)) not in (-1, 0)
            or outcome not in ('FINISHED', 'QUIT', 'QUIT_ON')):
        raise economy.DDRequestError('Invalid Moment result.')
    data = moments.totals(params)
    digest = hashlib.sha256(json.dumps([moment.number, outcome, data], sort_keys=True).encode()).hexdigest()
    kept = ledger(dd).get('receipts', {})
    if game in kept:                        # the title sends a result again when it had no answer
        if kept[game]['digest'] != digest:
            raise economy.DDRequestError('Conflicting Moment result.')
        return kept[game]
    if pending(dd) is not moment:
        raise economy.DDRequestError('Launch this Moment before submitting a result.')
    receipt = dict(digest=digest, data=data, won=outcome == 'FINISHED' and moments.reached(data, moment.scene.goals))
    state = dict(dd.state)
    if receipt['won']:
        programs.credit(dd, state, moment.program, {moment.task.key: 1}, game)
    save(dd, state, pending=None, receipts=dict([*kept.items(), (game, receipt)][-RECEIPTS:]))
    return receipt


# ---- the requests ----------------------------------------------------------------------------------------------------
KEYS = {                # which numbers of a request are ours
    'singles_mission.view_groups': ('group_ids', {group[0] for group in GROUPS.values()}),
    'singles_mission.view_group_progress': ('group_ids', {group[0] for group in GROUPS.values()}),
    'singles_mission.view_sets': ('group_ids', {group[0] for group in GROUPS.values()}),
    'singles_mission.view_set_progress': ('set_ids', SETS), 'singles_mission.view_missions': ('set_ids', SETS),
    'singles_mission.view_missions_by_ids': ('moment_ids', MOMENTS),
    'singles_mission.view_progress': ('mission_ids', MOMENTS),
    'singles_mission.view_situations': ('situation_ids', MOMENTS),
    'arena_tutorial.singles_mission.view_situations': ('situation_ids', MOMENTS),
    'singles_mission.view_teams': ('team_ids', TEAMS), 'singles_mission.score_post': ('mission_id', MOMENTS),
    'singles_mission.reset_mission': ('mission_id', MOMENTS),
}
# These also come without a number.
ALL = {'view_groups', 'view_group_progress', 'view_sets', 'view_set_progress', 'view_progress', 'view_situations'}


def asked(route, params):
    """The numbers of a request, ours and the others."""
    key, ours = KEYS[route]
    text = params.get(key) or params.get('mission_ids' if key == 'moment_ids' else key) or ''
    found = storylines.numbers({key: text}, key, range(1 << 31))
    return [number for number in found if number in ours], [number for number in found if number not in ours]


def scoped(dd, route, params):
    if route == 'singles_mission.get_checksum':
        return True
    if route == 'singles_mission.get_groups_list':
        return str(params.get('raid_groups', '')).lower() not in ('1', 'true')
    if route in ('arena_team.view_by_team', 'arena_team.view'):
        moment = pending(dd)
        return (moment is not None and moment.rival is not None and 'player_id' not in params
                and str(params.get('team_id')) == str(moment.rival))
    if route == 'raids.start_node':
        return not params and pending(dd) is not None
    if route not in KEYS or 'raid_team_id' in params:
        return False
    ours, others = asked(route, params)
    return bool(ours) or not others and route.rpartition('.')[2] in ALL


def checksum(dd):
    """The title keeps what it was told about the Moments until this changes."""
    if not hasattr(dd, '_moment_checksum'):
        content = [(moment, situation(moment), options(dd, moment)) for moment in MOMENTS.values()]
        dd._moment_checksum = hashlib.sha256(repr([moments.WORDS, storylines.rules(), content]).encode()).hexdigest()
    return dd._moment_checksum


def reply(dd, node, response, route, params):
    method = route.rpartition('.')[2]
    if method == 'get_checksum':
        node(response, 'Checksum', value=checksum(dd))
    elif method == 'get_groups_list':
        node(response, 'SinglesMissionGroups', ids=','.join(str(group[0]) for group in GROUPS.values()))
    elif method in ('view_by_team', 'view'):
        view_team(dd, response, pending(dd), False)
    elif method == 'start_node':
        node(response, 'raid', started=1)
    else:
        ours, others = asked(route, params)
        numbered(dd, node, response, method, params, ours, others)


def numbered(dd, node, response, method, params, ours, others):
    chosen = [MOMENTS[number] for number in ours if number in MOMENTS]
    if method == 'view_groups':
        parent = node(response, 'SinglesMissionGroups')
        for order, (number, name, picture) in enumerate(GROUPS.values()):
            if number in (ours or [number]):
                node(parent, 'Group', id=number, name=name, Description=f'Play Moments to earn progress in {name}.',
                     textureLarge=picture, textureSmall=picture, order=order,
                     unlockCriteriaInitialState=moments.AVAILABLE, unlockCriteriaType=0, unlockCriteriaDesc='',
                     unlockCriteriaDetail='{}', TimeText='', EndDate=0)
    elif method == 'view_group_progress':
        parent = node(response, 'SinglesGroupProgress')
        for number, _, _ in GROUPS.values():
            if number in (ours or [number]):
                done = all(won(dd, moment) for moment in MOMENTS.values() if moment.group[0] == number)
                node(parent, 'Group', group_id=number, state=moments.COMPLETE if done else moments.AVAILABLE)
    elif method == 'view_sets':
        parent = node(response, 'SinglesMissionGroup')
        for order, (number, rows) in enumerate(SETS.items()):
            first = rows[0]
            if first.group[0] in (ours or [first.group[0]]):
                node(parent, 'Set', Id=number, GroupId=first.group[0], Name=first.set_name, Description=first.set_name,
                     TextureLarge=first.picture, TextureSmall=first.picture, Order=order, NumGames=len(rows),
                     UnlockCriteriaInitialState=moments.AVAILABLE, UnlockCriteriaType=0, UnlockCriteriaDesc='',
                     UnlockCriteriaDetail='{}', TimeText='', EndDate=0)
    elif method == 'view_set_progress':
        parent = node(response, 'SinglesSetProgress')
        for number in ours or SETS:
            done = all(won(dd, moment) for moment in SETS[number])
            node(parent, 'Set', set_id=number, state=moments.COMPLETE if done else moments.AVAILABLE)
    elif method == 'view_missions':
        dd._moments_shown = [moment for number in ours for moment in SETS[number]]
        for number in ours:
            parent = node(response, 'SinglesMissionSet', set_id=number)
            for order, moment in enumerate(SETS[number]):
                mission(dd, node, parent, moment, order)
    elif method == 'view_missions_by_ids':
        dd._moments_shown = chosen
        parent = node(response, 'SinglesMissionSet', set_id=chosen[0].set)
        for order, moment in enumerate(chosen):
            mission(dd, node, parent, moment, order)
    elif method == 'view_progress':
        parent = node(response, 'SinglesMissionProgress')
        for moment in chosen:
            node(parent, 'Mission', mission_id=moment.number, state=state(dd, moment),
                 games_completed=0, data=moments.title_json(moments.EMPTY_RESULT))          # see moments.result
    elif method == 'view_situations':
        situations(dd, node, response, chosen)
    elif method == 'view_teams':
        for team in ours:
            view_team(dd, response, MOMENTS[TEAMS[team]], team % 10 == 1)
    elif method == 'score_post':
        receipt = settle(dd, chosen[0], params)
        end_game(dd, 'Moments', params['game_uuid'])
        moments.result(node, response, receipt['won'], receipt['data'])
    elif pending(dd) in chosen:             # reset_mission: the Moment was left
        save(dd, pending=None)


def situations(dd, node, response, chosen):
    """The pages also ask for these without a number: then those of the Moments they show, and the Storylines'."""
    if not chosen:
        chosen = [*getattr(dd, '_moments_shown', ())]
        if pending(dd) and pending(dd) not in chosen:
            chosen.append(pending(dd))
        storylines.situations(node, response, storylines.MISSIONS)
    for moment in chosen:
        node(response, 'Situation', id=moment.number, data=moments.title_json(situation(moment)))
