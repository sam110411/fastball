"""Conquest: each map's saved run, its battles, goals and hidden rewards. The rules are in dd_conquest_rules."""

from copy import deepcopy
from uuid import UUID

import dd_growth
import dd_programs as programs
import dd_rewards
import dd_progression
from dd_conquest_catalog import BOARDS, COVERS
from dd_conquest_layouts import GRID, MINE, NEUTRAL
from dd_conquest_rules import (CROWD, ROOKIE, SKILLS, cell, connected, cpu_turn, fight, held, hold, lowest_skill,
                               marching, neighbors, reinforce_clubs, strongholds, take, win_chance)


SUB_MODE = 9
# The phases as the game numbers them; the CPU teams move between the first two.
ATTACK, STEAL, REINFORCE, MOVE, DEFEATED, CONQUERED = 0, 3, 4, 5, 7, 8


def fresh(board):
    return dict(turn=1, phase=ATTACK, revision=0, shown=-1, pool=0, cells={
        str(tile): list(board.opening.get(tile, (NEUTRAL, 0))) for tile in board.coords
    }, pending=None, receipts={}, targets=[goal.target for goal in board.goals], paid=[], notices=[], found=[],
         found_notices=[], laps=0)


def adopt(state):
    """File what earlier versions kept apart with the other runs: Field of Dreams, and a test map since dropped."""
    for key, identifier in (('conquest', 26301), ('conquest_field', 26310)):
        run = state.pop(key, None)
        if run:
            state.setdefault('conquest_local', {}).setdefault(str(identifier), dict(run, pending=None))


def current_run(state, board):
    """The saved run, or None. Where a newer version redrew the board, it starts over and keeps its game receipts.
    Where the goals are others now, those already reached count as paid."""
    run, new = state.get('conquest_local', {}).get(str(board.id)), fresh(board)
    if run and run['pending'] and 'kind' not in run['pending']:
        run = dict(run, pending=None)                   # a battle that an earlier version left open
    if not run or run.get('targets') == new['targets'] and run['cells'].keys() == new['cells'].keys():
        return run
    if run['cells'].keys() != new['cells'].keys():
        return dict(new, receipts=run['receipts'])
    tally = counts(board, run)
    return {**new, **run, 'targets': new['targets'], 'notices': [], 'found_notices': [],
            'paid': [index for index, goal in enumerate(board.goals) if tally[goal.key] >= goal.target],
            'found': [tile for tile in board.hidden if cell(run, tile)[0] == MINE]}


def report_receipt(state, game_uuid):
    return next((run['receipts'][game_uuid] for run in state.get('conquest_local', {}).values()
                 if game_uuid in run['receipts']), None)


def counts(board, run):
    mine = held(run, MINE)
    enemy = sum(tile != board.start for tile in strongholds(board, run, MINE))
    return dict(territories=len(mine), fans=sum(cell(run, tile)[1] for tile in mine), enemy=enemy,
                strongholds=enemy + 1)


# ---- Goals and rewards
def goal_id(board, index):
    return board.id * 100 + index + 1


def emit_found(dd, node, parent, board, run):
    for tile in run['found_notices']:
        reward, quantity = board.hidden[tile][0], len(board.hidden[tile])
        row = node(parent, 'goal', id=goal_id(board, 50 + run['found'].index(tile)), number=len(board.goals) + 1,
                   description='You found a hidden reward!', complete=1, is_repeatable=int(board.repeatable),
                   display_index=len(board.goals), has_progress=0, progress_cur=1, progress_max=1, stubs_amount=0,
                   xp_amount=0, item_id=reward.value, item_quantity=quantity)
        dd_rewards.reward_face(dd, node, row, reward, quantity=quantity, preview=True)


def emit_goals(dd, node, parent, board, run, *, notices=False):
    tally = counts(board, run)
    for index, goal in enumerate(board.goals):
        if notices and index not in run['notices']:
            continue
        complete = index in run['paid']
        item = next((reward for reward in goal.rewards if reward.kind not in ('xp', 'stubs')), None)
        quantity = goal.rewards.count(item)
        row = node(parent, 'goal', id=goal_id(board, index), number=index + 1, description=goal.description,
                   complete=int(complete), is_repeatable=int(goal.again), display_index=index, has_progress=1,
                   progress_cur=goal.target if complete else min(tally[goal.key], goal.target),
                   progress_max=goal.target, stubs_amount=sum(r.value for r in goal.rewards if r.kind == 'stubs'),
                   xp_amount=sum(r.value for r in goal.rewards if r.kind == 'xp'),
                   item_id=0, item_quantity=quantity)
        if item:
            row.set('item_id', dd_rewards.reward_face(dd, node, row, item, quantity=quantity, preview=True).get('id'))
        else:
            node(row, 'item', id=0, type_id=0, rarity_id=0, rank=0, name='', texture_name='')


def challenges(dd, node, parent, selected, clear_notice):
    for board in BOARDS.values():
        run = current_run(dd.state, board) or fresh(board)
        row = node(parent, 'challenge', id=board.id, name=board.name,
                   preview_texture=COVERS.get(board.id, 'CONQUEST_BATTERUPONE'),
                   description=board.description, requires_szn=0, timed=0, time_text='')
        goals = node(row, 'goals', num_complete=len(run['paid']))
        emit_goals(dd, node, goals, board, run)
        if clear_notice and board.id == selected and (run['notices'] or run['found_notices']):
            save(dd, board, dict(run, notices=[], found_notices=[]))


def save(dd, board, run, report=None, side='away'):
    """Save the run, with what the game that was played and the board as it is now have earned."""
    state = dict(dd.state, conquest_local={**dd.state.get('conquest_local', {}), str(board.id): run})
    if report:
        from dd import ids
        dd_progression.record_game(state, report, side, mode='Conquest', dd=dd, card_ids=ids(dd.active_squad()))
    tally = counts(board, run)
    earned = []
    for index, goal in enumerate(board.goals):
        if index not in run['paid'] and tally[goal.key] >= goal.target:
            earned += goal.rewards
            run['paid'].append(index)
            run['notices'].append(index)
    for tile, rewards in board.hidden.items():
        if tile not in run['found'] and cell(run, tile)[0] == MINE:
            run['found'].append(tile)
            # Packs hide on the map again when it is played again, icons and the like don't.
            if not run['laps'] or rewards[0].kind == 'pack':
                earned += rewards
                run['found_notices'].append(tile)
    if earned:
        dd_progression.mutable_inventory(state)
    for reward in earned:
        dd_rewards.grant(dd, state, reward, source=board.name)
    if len(run['paid']) == len(board.goals):
        programs.reach(dd, state, 'conquest', board.name)
    dd.save(state)


# ---- The board
def phase_of(board, run):
    if len(held(run, MINE)) == len(board.coords):
        return CONQUERED
    return run['phase'] if strongholds(board, run, MINE) else DEFEATED


def board_view(dd, node, response, board, run, team_id):
    # A battle that waits here is one for the user's Stronghold: the game shows Defend Your Stronghold.
    raid = run['pending'] if run['pending'] and run['pending']['kind'] == 'defend' else {}
    words = [NEUTRAL << 14] * len(GRID)
    for key, (owner, fans) in run['cells'].items():
        tile, home = int(key), int(key) in board.strongholds
        # An enemy Stronghold's number is its garrison, which the fan bar counts, and the fans that can march.
        garrison = 0 if owner == MINE or not home else fans - 1 - (
            marching(board, run, tile) if tile == raid.get('source') else 0)
        words[tile] = (1 << 21) | (home << 20) | (owner << 14) | ((fans - garrison) << 7) | garrison
    tally = counts(board, run)
    outer = node(response, 'quests')
    node(outer, 'quest', chal_id=board.id, turn=run['turn'], phase=phase_of(board, run), start_hex=board.start,
         cap_tally=tally['territories'], fan_tally=tally['fans'], goals_complete=len(run['paid']),
         num_goals=len(board.goals), skip=0, get_story=0, reinforce=run['pool'],
         reinforcements=run['pool'], team_lookup=','.join(map(str, range(31))),
         bits=','.join(map(str, words)))
    container = node(outer, 'container', empty=int(not raid))
    if raid:
        node(container, 'hash', terr_id_them=raid['source'], terr_id_me=raid['target'],
             difficulty=raid['minimum'], difficulty_name=SKILLS[raid['minimum'] - ROOKIE])
    teams = node(outer, 'teams')
    for owner in range(31):
        node(teams, 'team', team_id=team_id if owner == MINE else owner, jersey_team_id=-1)
    completed = node(outer, 'completed_goals')
    emit_goals(dd, node, completed, board, run, notices=True)
    emit_found(dd, node, completed, board, run)


# ---- Turns and battles
def reinforce(board, run, stolen=0):
    """On to Reinforce: a fan for every three territories, and the stolen ones."""
    reinforce_clubs(board, run)
    run.update(phase=REINFORCE, pool=len(held(run, MINE)) // 3 + stolen)


def advance(board, run):
    """The next phase. Returns the moves of the CPU teams, for the game to play back."""
    moves, phase, pending = [], run['phase'], run['pending']
    if pending and pending['kind'] == 'defend':
        fight(board, run, pending['source'], pending['target'])
    run.update(pending=None, revision=run['revision'] + 1)
    if phase == ATTACK:
        moves, raid = cpu_turn(board, run)
        run['phase'] = STEAL
        if raid:
            source, target = raid
            run['pending'] = dict(kind='defend', source=source, target=target, club=cell(run, source)[0],
                                  minimum=lowest_skill(cell(run, target)[1], marching(board, run, source)))
    elif phase == STEAL:
        reinforce(board, run)
    elif phase == REINFORCE:
        run.update(phase=MOVE, pool=0)
    else:
        run.update(phase=ATTACK, turn=run['turn'] + 1)
    return moves


def select(board, run, source, target):
    """An attack from one of the user's territories on the next."""
    (owner, own), (club, fans) = cell(run, source), cell(run, target)
    if (run['phase'] != ATTACK or owner != MINE or own < 2 or club == MINE or str(target) not in run['cells']
            or target not in neighbors(board, source)):
        raise ValueError('Select an adjacent territory reachable in Attack.')
    return dict(kind='attack', source=source, target=target, club=club, minimum=lowest_skill(own - 1, fans))


def robbery(board, run, club):
    """The Steal Fans game against a club, or None where it has no fans to spare."""
    tile = max(strongholds(board, run, club), key=lambda entry: cell(run, entry)[1], default=None)
    if run['phase'] != STEAL or run['pending'] and run['pending']['kind'] == 'defend' or cell(run, tile)[1] < 2:
        return None
    return dict(kind='steal', source=-1, target=tile, club=club, minimum=ROOKIE)


def opponent(dd, params):
    """The club whose roster the game asks for before a Conquest game, or None. Nothing else announces a Steal Fans
    game, so that battle starts here."""
    board, club = BOARDS.get(dd.state.get('conquest_active')), int(params.get('team_id', -1))
    run = board and current_run(dd.state, board)
    if not run or club not in dd.clubs:
        return None
    battle = run['pending']
    if not battle or battle['kind'] == 'steal' and battle['club'] != club:
        battle = robbery(board, run, club)
        if battle:
            save(dd, board, dict(run, pending=battle))
    return club if battle and battle['club'] == club else None


def settle(board, run, battle, won, skill):
    """What a game does to the board. Returns the number of fans it stole."""
    source, target = battle['source'], battle['target']
    stolen = 0
    run.update(pending=None, revision=run['revision'] + 1)
    if battle['kind'] == 'steal':
        stolen = min(skill - ROOKIE + 1, cell(run, target)[1] - 1) if won else 0
        cell(run, target)[1] -= stolen
        reinforce(board, run, stolen)
    elif won == (battle['kind'] == 'attack'):
        take(board, run, source, target, marching(board, run, source))
    elif battle['kind'] == 'attack':
        cell(run, source)[1] -= 1               # a lost game costs one fan, a beaten club all that marched
    else:
        hold(board, run, source, target, cell(run, target)[1])
    return stolen


def record_result(dd, report, digest, account_id, account_name, created_at, team_id):
    game_uuid = report['game_uuid']
    known = report_receipt(dd.state, game_uuid)
    if known:
        if known['digest'] != digest:
            raise ValueError('Conflicting Conquest report.')
        return 'duplicate'
    board = BOARDS.get(dd.state.get('conquest_active'))
    run = board and deepcopy(current_run(dd.state, board))
    if not run or str(UUID(game_uuid)) != game_uuid:
        raise ValueError('No Conquest game was selected.')
    side, other = ('home', 'away') if report['teams']['home'] == team_id else ('away', 'home')
    club, battle = report['teams'][other], run['pending']
    if (not battle or battle['club'] != club or report['teams'][side] != team_id
            or (side == 'home') != (battle['kind'] == 'defend')
            or report['players'][side] != account_id or report['players'][other] not in (0, club)
            or report['scheduled'] != 3 or report['outcome'] not in ('FINISHED', 'QUIT', 'QUIT_ON')):
        raise ValueError('The report does not match the selected Conquest game.')
    teams = {side: dict(id=team_id, **{key: dd.state['team'][key] for key in ('name', 'location')},
                        owner_id=account_id, owner_name=account_name),
             other: dict(id=club, **{key: dd.clubs[club][0][key] for key in ('name', 'location')}, owner_id=0,
                         owner_name='CPU')}
    skill = battle.get('skill', battle['minimum'])
    won = dd_growth.winner(report, side) == side
    run['receipts'][game_uuid] = dict(
        digest=digest, created_at=created_at, teams=teams, mode='Conquest', sub_mode=SUB_MODE, kind=battle['kind'],
        turn=run['turn'], won=won, skill_level=skill, skill_name=SKILLS[skill - ROOKIE],
        stolen=settle(board, run, battle, won, skill),
        **{key: report[key] for key in ('outcome', 'scheduled', 'line_score', 'totals')})
    save(dd, board, run, report, side)
    return 'accepted'


def simulate(board, run, battle, attackers, defenders):
    """The game rolls its dice itself and sends the fans that are left: those who move in, or those who held out."""
    source, target = battle['source'], battle['target']
    if (battle['kind'] == 'attack' and target in board.strongholds or bool(attackers) == bool(defenders)
            or not 0 <= attackers <= marching(board, run, source) or not 0 <= defenders <= cell(run, target)[1]):
        raise ValueError('That is not a result of this battle.')
    if defenders:
        hold(board, run, source, target, defenders)
    else:
        take(board, run, source, target, attackers)
    run.update(pending=None, revision=run['revision'] + 1)


# ---- Replies
def reply(dd, response, route, params, node, team_id):
    method = route.rsplit('.', 1)[-1]
    number = lambda name: int(params.get(name, -1))                                                 # noqa: E731
    active, chosen = dd.state.get('conquest_active'), max(0, number('challenge_id'))
    if chosen and chosen not in BOARDS:
        raise ValueError('Unknown Conquest map.')
    if method == 'view_challenges':
        challenges(dd, node, node(response, 'challenges', auto_load=chosen or -1), chosen, 'challenge_id' in params)
        return True
    if chosen and chosen != active and method in ('update_active', 'view'):
        dd.save(dict(dd.state, conquest_active=chosen))
        active = chosen
    if active not in BOARDS:
        raise ValueError('Select a Conquest map first.')
    board = BOARDS[active]
    stored = current_run(dd.state, board)
    run = deepcopy(stored) if stored else fresh(board)
    battle = run['pending']
    if route == 'arena_quests.view':
        if run['shown'] != run['revision']:
            run['shown'] = run['revision']
            save(dd, board, run)
        board_view(dd, node, response, board, run, team_id)
    elif method == 'update_active':
        if stored is None:
            save(dd, board, run)
    elif method == 'skip_phase':
        stories = node(response, 'stories')
        if run['shown'] == run['revision']:             # not twice for one look at the board
            for move in advance(board, run):
                node(stories, 'story', **move)
            save(dd, board, run)
        return True
    elif method == 'restart':
        if run['revision'] != run.get('restarted_at', 0):
            revision = run['revision'] + 1
            # A conquered repeatable map hides its packs again and reopens the goals that pay on every run.
            again = board.repeatable and phase_of(board, run) == CONQUERED
            paid = [index for index in run['paid'] if not (again and board.goals[index].again)]
            run = dict(fresh(board), paid=paid, found=[] if again else run['found'], laps=run['laps'] + int(again),
                       receipts=run['receipts'], revision=revision, restarted_at=revision)
            save(dd, board, run)
    elif method in ('get_connected_capital', 'get_connected_terr', 'move_fans_sources'):
        parent, tag = node(response, 'connected'), 'con'
        if method == 'get_connected_capital':
            tiles = connected(board, run, *strongholds(board, run, MINE))
        elif method == 'get_connected_terr':
            tiles = connected(board, run, number('terr_id')) - {number('terr_id')}
        else:
            tiles, tag = [tile for tile in held(run, MINE) if cell(run, tile)[1] > 1], 'owned'
        for tile in sorted(tiles):
            node(parent, tag, id=tile)
        return True
    elif method == 'steal_fans_view':
        teams = node(node(response, 'steal_fans'), 'teams')
        for tile in board.strongholds:
            club, fans = cell(run, tile)
            if club in dd.clubs:
                row = node(teams, 'team', id=club, team_id=club, team_name=dd.clubs[club][0]['name'], mlb_own_cnt=fans)
                for step, name in enumerate(SKILLS, 1):
                    node(row, 'skill', value=min(step, fans - 1), skill_name=name, terr_id=tile)
        return True
    elif method == 'reinforce':
        tile, amount = number('terr_id'), number('amount')
        owner, fans = cell(run, tile)
        if run['phase'] != REINFORCE or owner != MINE or not 1 <= amount <= min(run['pool'], CROWD - fans):
            raise ValueError('Select a valid reinforcement.')
        cell(run, tile)[1] += amount
        run.update(pool=run['pool'] - amount, revision=run['revision'] + 1)
        save(dd, board, run)
    elif method == 'move':
        source, target, amount = number('terr_from_id'), number('terr_to_id'), number('amount')
        if (run['phase'] != MOVE or source == target or target not in connected(board, run, source)
                or not 1 <= amount <= min(cell(run, source)[1] - 1, CROWD - cell(run, target)[1])):
            raise ValueError('Select a valid fan transfer.')
        cell(run, source)[1] -= amount
        cell(run, target)[1] += amount
        run['revision'] += 1
        save(dd, board, run)
    elif method == 'challenge_team_view':
        source, target = number('terr_id_from'), number('terr_id_to')
        if not battle or (source, target) != (battle['source'], battle['target']):
            battle = select(board, run, source, target)
            save(dd, board, dict(run, pending=battle))
        chance = win_chance(marching(board, run, source) + 1, cell(run, target)[1])
        if battle['kind'] == 'defend':
            chance = 1 - chance
        # The dial of "Simulated win chance" is full at 10.
        row = node(response, 'challenge', bar_pos=round(10 * chance), win_chance_desc=f'{100 * chance:.0f}%')
        for skill, name in enumerate(SKILLS, ROOKIE):
            node(row, 'skill_level', name=name, locked=int(skill < battle['minimum']))
        return True
    elif method == 'attack_empty':
        source, target = number('hex_id_from'), number('hex_id_to')
        if select(board, run, source, target)['club'] != NEUTRAL:
            raise ValueError('Win that territory in a battle.')
        take(board, run, source, target, marching(board, run, source))
        run.update(pending=None, revision=run['revision'] + 1)
        save(dd, board, run)
    elif method == 'sim':
        if battle and (number('attacker_id'), number('defender_id')) == (battle['source'], battle['target']):
            simulate(board, run, battle, number('attacker_score'), number('defender_score'))
            save(dd, board, run)
    elif route == 'game_option.view':
        lowest = battle['minimum'] if battle else ROOKIE
        skill = min(max(number('skill_level'), lowest), ROOKIE + len(SKILLS) - 1)
        if battle:
            save(dd, board, dict(run, pending=dict(battle, skill=skill)))
        name = SKILLS[skill - ROOKIE]
        node(response, 'game_options', innings=3, hitting_difficulty=name, pitching_difficulty=name,
             guess_pitch='Off', quick_counts='Off', strike_zone='On', hot_zones='Off', balks='Off',
             umpire_accuracy='Perfect', umpire_close_plays='Perfect', ejections='Off', injuries='Off',
             presentation_mode='Fast Play', extra_innings_runner='On')
        return True
    elif method != 'fight':             # `fight` follows the report of a game, which has settled it already
        return False
    node(response, 'quest_ack', revision=run['revision'])
    return True
