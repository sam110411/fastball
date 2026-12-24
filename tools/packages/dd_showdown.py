"""Showdown: draft a squad, beat the Mini Bosses for bonus runs, then the Final Boss. Boards in dd_showdown_catalog."""

import json
import uuid
from copy import deepcopy
from dataclasses import replace
from random import SystemRandom

import dd_economy as economy
import dd_programs as programs
from dd_moments import options
from dd_showdown_catalog import BY_ID, BY_MOMENT, FINAL, RAIDS


OFFERS = 4
ROUNDS = 9                              # one hitter for each lineup spot


def cards_for(dd):
    cards = {item: card for _, pool, _ in dd.clubs.values() for item, card in pool.items()}
    cards.update(dd.cards)
    return cards


# ---- the saved run --------------------------------------------------------------------------------------------------
def entry_for(state, raid):
    return (state or {}).get('showdowns', {}).get(str(raid.id), {})


def run_for(state, raid):
    return entry_for(state, raid).get('run')


def saved_offers(state):
    """Cards that saved drafts still show, so dd.save keeps their records."""
    for entry in state.get('showdowns', {}).values():
        for offers in (entry.get('run') or {}).get('offers', ()):
            yield from offers


def ready(run):
    return bool(run and run['paid'] and len(run['picks']) == len(run['offers']))


def status(raid, run):
    """0 none, 1 drafting, 2 playing, 3 won, 4 lost."""
    if run is None:
        return 0
    if len(run['results']) == len(raid.battles):
        return 3 if run['results'][-1] else 4
    return 2 if ready(run) else 1


def same_team(value, run):
    return bool(run and str(value).replace('-', '').lower() == run['id'].replace('-', ''))


def active_raid(state):
    return BY_ID.get(str((state or {}).get('showdown_active')))


def active_battle(state):
    raid = active_raid(state)
    run = run_for(state, raid) if raid else None
    return raid.battles[run['pending']] if run and run['pending'] is not None else None


def save(dd, raid, entry, *, stubs=0, prize=None, credit=''):
    state = dict(dd.state, showdown_active=raid.id,
                 showdowns={**dd.state.get('showdowns', {}), str(raid.id): entry},
                 solo_stubs=dd.state.get('solo_stubs', 0) + stubs)
    if prize is not None:
        state['owned_items'] = dict(state.get('owned_items', {}))
        programs.grant(dd, state, prize)
    if credit and raid.credit:
        program, task = raid.credit
        programs.backfill_program_aggregates(dd, state)
        programs.credit(dd, state, programs.PROGRAMS[program], credit, {task: 1})
    dd.save(state)


# ---- the draft ------------------------------------------------------------------------------------------------------
def pool_cards(dd, raid):
    series, clubs = raid.pool or ((), ())
    return [card for card in dd.cards.values() if card.imported and card.position > 0
            and (not series or card.imported['series'] in series) and (not clubs or card.team in clubs)]


def draw(dd, raid):
    """Four hitters for each lineup spot, no player twice, from the raid's own cards while they last."""
    random = SystemRandom()
    own = pool_cards(dd, raid)
    spare = sorted((card for card in dd.cards.values() if card.position > 0), key=lambda card: -card.rank)[:400]
    random.shuffle(own)
    random.shuffle(spare)
    squad = dd.state['squad']
    cards = cards_for(dd)
    taken = {cards[item].player_id for item in (*squad['bench'], *squad['starters'], *squad['relief'])}
    offers = [[] for _ in range(ROUNDS)]
    positions = [position for _, position in squad['lineup']]

    def fill(source, fits):
        for offer, position in zip(offers, positions, strict=True):
            for card in source:
                if len(offer) == OFFERS:
                    break
                if card.player_id not in taken and fits(card, position):
                    offer.append(card.item)
                    taken.add(card.player_id)

    fill(own, lambda card, position: position in (card.position, 9))
    fill(own, lambda card, position: True)
    fill(spare, lambda card, position: position in (card.position, 9))
    fill(spare, lambda card, position: True)
    return offers


def create(dd, raid):
    return dict(id=str(uuid.uuid4()), squad=deepcopy(dd.state['squad']), offers=draw(dd, raid), picks=[],
                paid=False, pending=None, results=[], carried=0)


def upgrade(dd, raid, run):
    """The squad upgrade for a Player Boost or a Mini Boss: the best unused card of the pool for the weakest spot."""
    cards = cards_for(dd)
    squad = run['squad']
    used = {cards[item].player_id for item in (*(item for item, _ in squad['lineup']), *squad['bench'],
                                               *squad['starters'], *squad['relief'])}
    slot = min(range(len(squad['lineup'])), key=lambda index: cards[squad['lineup'][index][0]].rank)
    item, position = squad['lineup'][slot]
    better = [card for card in pool_cards(dd, raid) if card.player_id not in used and card.rank > cards[item].rank]
    fitting = [card for card in better if position in (card.position, 9)] or better
    if fitting:
        squad['lineup'][slot] = [max(fitting, key=lambda card: (card.rank, -card.item)).item, position]


def show_offers(dd, node, response, run):
    offers = run['offers'][len(run['picks'])] if run['paid'] and not ready(run) else ()
    rows = node(response, 'arena_cards', count=len(offers), total=len(offers))
    rewards = node(response, 'rewards')
    cards = cards_for(dd)
    for item in offers:
        card = cards[item]
        face = dict(card.fields(), new_position=card.position, pick0=0, pick1=0, captained=0, marketplace_best_buy=0,
                    quick_sell_value=0, **card.lineup_text(card.position))
        node(rows, 'arena_card', **face)
        node(rewards, 'card', **face)


def view_lineup(dd, response, run):
    """The draft screen stays open until draft_state reaches draft_max on this reply (main+0xc3ac64, main+0xc3aff0).
    Without them it waits for a 999th pick, with no cards to choose from."""
    dd.lineup(response, squad_override=run['squad'], cards_override=cards_for(dd))
    response.find('arena_lineups').attrib.update(draft_state=str(len(run['picks'])), draft_max=str(len(run['offers'])))


# ---- what the menus show --------------------------------------------------------------------------------------------
def progress(node, parent, raid, run, account_id):
    state = status(raid, run)
    section = node(parent, 'RaidProgress', State=state, TeamId=run['id'] if run else '',
                   PlayerIds=account_id if run else '', EquippedPerks='')
    node(section, 'items')
    data = node(section, 'Data')
    results = run['results'] if run else ()
    for index in range(len(raid.battles)):
        node(data, 'Node', MomentId=raid.moment(index), State=int(results[index]) if index < len(results)
             else 3 if index == len(results) and state == 2 else 4)


def covers(dd, node, response, account_id, first):
    available, playing = node(response, 'AvailableRaids'), node(response, 'InProgressRaids')
    for raid in RAIDS:
        entry = entry_for(dd.state, raid)
        run = entry.get('run')
        if entry.get('beaten') and not raid.repeatable:
            continue
        going = run and run['paid'] and status(raid, run) < 3
        row = node(playing if going else available, 'Raid', Id=raid.id, Name=raid.name, Subtitle=raid.header,
                   Description=raid.description, CoverTexture=raid.cover, Timed='false', TimeText='',
                   IsCoop='false', EntryPrice=raid.fee, DraftData='{}')
        if str(raid.id) == first:
            parent = playing if going else available
            parent.remove(row)
            parent.insert(0, row)
        for index, battle in enumerate(raid.battles):
            prize = battle.prize if index not in entry.get('prizes', ()) else None
            step = node(row, 'Node', type=battle.kind, MomentId=raid.moment(index), Name=battle.title,
                        name=battle.title, fail=str(battle.kind == FINAL).lower())
            # score_modifier is the panel's bonus runs (main+0x9fd504, main+0xc3ee38).
            rewards = node(step, 'Rewards', stubs=battle.stubs, xp=0, score_modifier=battle.bonus,
                           item_quantity=int(prize is not None))
            items = node(rewards, 'PlayerItems')
            if prize is not None:
                programs.reward_face(dd, node, items, prize, preview=True)
            node(rewards, 'RaidItems')
        if going:
            progress(node, row, raid, run, account_id)


def runs_needed(raid, index, run):
    """The final boss's target, less the runs brought from the Mini Bosses."""
    battle = raid.battles[index]
    return max(1, battle.runs - (run['carried'] if run and battle.kind == FINAL else 0))


def definitions(dd, node, response, team_id, requested):
    parent = response.find('SinglesMissionSet')
    if parent is None:
        parent = node(response, 'SinglesMissionSet')
    for identifier, (raid, index) in BY_MOMENT.items():
        if identifier not in requested:
            continue
        battle = raid.battles[index]
        runs = runs_needed(raid, index, run_for(dd.state, raid))
        plural = 'run' if runs == 1 else 'runs'
        data = json.loads(options(team_id, team_type='user_dd_team', situation_id=int(identifier)))
        game = data['OptionsList'][0]
        game['OpponentTeamData']['TeamId'] = battle.club
        game['GameplaySetupData'].update(Stadium=str(battle.club), HittingDifficulty=str(battle.skill),
                                         PitchingDifficulty=str(battle.skill))
        game['DurationData']['Value'] = battle.outs
        # outs_remaining is only the Final Showdown panel's "0 OUTS" (main+0xa72b3c, main+0x9fae2c). The step read last
        # sets it, so every step names the final boss's.
        goal = json.dumps(dict(stat_binder=0, outs_remaining=raid.battles[-1].outs, stat_conditions=[
            dict(mode='batting', field='R', condition='>=', value=runs, id=-1, pre='Score ', post=' runs',
                 post_singular=' run')]))
        text = f'Score {runs} {plural} before making {battle.outs} outs.'
        if battle.bonus:
            text += f' Win to take {battle.bonus} bonus runs to the Final Boss.'
        node(parent, 'SinglesMission', Id=identifier, GroupId=raid.id, SetsId=raid.id, Name=battle.title,
             Description=text, Large_Texture='BKG_SHOWDOWN_BOSS', Order=index, StartDate=0, EndDate=0,
             Timed='false', Repeatable='false', RewardsXp=0, RewardsStubs=battle.stubs, RewardsItem=0, NumGames=1,
             UnlockCriteriaInitialState=2 if index == 0 else 4, UnlockCriteriaType=0, UnlockCriteriaDesc='',
             UnlockCriteriaDetail='{}', WinningCriteriaType=0, WinningCriteriaDetail=goal, LosingCriteriaType=0,
             LosingCriteriaDetail='{}', PerGameOptions=json.dumps(data), UserJerseyTeamId=0,
             OppJerseyTeamId=battle.club, UserAbbreviation=dd.state['team']['abbreviation'], OppAbbreviation='CPU')


def situations(node, response, params, raid, run):
    if not ready(run):
        return False
    chosen = values(params, 'situation_ids') if params.get('situation_ids') else {
        str(raid.moment(run['pending'] if run['pending'] is not None else len(run['results'])))}
    for identifier, (owner, index) in BY_MOMENT.items():
        if identifier in chosen and owner == raid:
            battle = raid.battles[index]
            carried = min(run['carried'], battle.runs - 1) if battle.kind == FINAL else 0
            node(response, 'Situation', id=identifier, data=json.dumps(dict(
                version=1, name=battle.title, inning=1, inningIsTop=False, scoreCPU=battle.runs - 1,
                scoreUser=carried, userIsHome=True, balls=0, strikes=0, outs=0, runnerOnFirst=False,
                runnerOnSecond=False, runnerOnThird=False)))
    return True


def boss_roster(dd, response, club):
    """The opponent's lineup with the boss as its starting pitcher."""
    battle = active_battle(dd.state)
    if battle is None or club != battle.club or battle.boss is None and not battle.name:
        return False
    _, cards, squad = dd.clubs[club]
    boss = dd.cards.get(programs.resolve(dd, battle.boss.value)) if battle.boss else None
    if boss is None:
        # No card or roster row: the club's own starter plays under the boss's name.
        first, last = (battle.name or battle.boss.value.name).split(' ', 1)
        starter = cards[squad['starters'][0]]
        profile = bytearray(starter.profile)
        profile[34:38] = bytes(4)
        boss = replace(starter, first=first, last=last, profile=bytes(profile))
    dd.view_team(response, club, squad_override=dict(squad, starters=[boss.item, *squad['starters'][1:]]),
                 cards_override={**cards, boss.item: boss})
    return True


# ---- results --------------------------------------------------------------------------------------------------------
def settle(dd, raid, entry, run, params, account_id, report):
    index = int(params.get('node_index', -1))
    if int(params.get('player_id', -1)) != account_id or not 0 <= index < len(raid.battles):
        raise ValueError('Result does not match this Showdown.')
    flag = params.get('raid_success')
    if type(flag) not in (bool, int, str) or flag not in (0, 1, '0', '1', 'true', 'false'):
        raise ValueError('Invalid Showdown result.')
    won = flag in (1, '1', 'true')
    if report is False or (report is not None and (report['outcome'] not in ('FINISHED', 'QUIT', 'QUIT_ON')
                                                   or won and report['outcome'] != 'FINISHED')):
        raise ValueError('Showdown report outcome disagrees with the posted result.')
    team = str(params.get('team_id', '')).replace('-', '').lower()
    receipts = entry.setdefault('receipts', {})
    # A Mini Boss that is played again has the same team and step, so each try has its own receipt.
    tries = run['tries'].get(str(index), 0) if run and 'tries' in run else 0
    key = f'{team}:{index}:{tries}'
    if not same_team(team, run) or status(raid, run) != 2 or run['pending'] != index:
        if any(receipt.startswith(f'{team}:{index}:') for receipt in receipts):
            return                                          # the game posts a result again after a lost connection
        raise ValueError('Start the drafted Showdown step before posting its result.')
    battle = raid.battles[index]
    final = battle.kind == FINAL
    receipts[key] = won
    run['pending'] = None
    run.setdefault('tries', {})[str(index)] = tries + 1
    if not final:
        scored = report['totals']['home']['runs'] if report else battle.runs if won else 0
        run['carried'] += scored + (battle.bonus if won else 0)
    if won or final or not raid.retry:
        run['results'].append(won)
    prizes = entry.setdefault('prizes', [])
    prize = battle.prize if won and index not in prizes else None
    if prize is not None:
        prizes.append(index)
    if won and not final:
        upgrade(dd, raid, run)
    if won and final:
        entry['beaten'] = True
    save(dd, raid, entry, stubs=battle.stubs if won else 0, prize=prize,
         credit=f'showdown-{key}' if won and final else '')


# ---- requests -------------------------------------------------------------------------------------------------------
def values(params, field):
    raw = params.get(field, '')
    return set(map(str, raw if isinstance(raw, list) else str(raw).split(',')))


def select_raid(state, route, params):
    if 'raid_id' in params:
        return BY_ID.get(str(params['raid_id']))
    if route.endswith('.view_situations'):
        if params.get('situation_ids'):
            wanted = values(params, 'situation_ids')
            return next((raid for identifier, (raid, _) in BY_MOMENT.items() if identifier in wanted), None)
        raid = active_raid(state)
        run = run_for(state, raid) if raid else None
        playing = ready(run) and (run['pending'] is not None
                                  or route.startswith('arena_tutorial.') and status(raid, run) == 2)
        return raid if playing else None
    if not (route.startswith('raids.') or route == 'singles_mission.view_teams'):
        return None
    team = params.get('raid_team_id', params.get('team_id'))
    if team:
        return next((raid for raid in RAIDS if same_team(team, run_for(state, raid))), None)
    if route == 'singles_mission.view_teams' and not active_battle(state):
        return None
    return active_raid(state)


def handles(route, params, state):
    if route == 'singles_mission.view_missions_by_ids':
        return bool(values(params, 'moment_ids') & BY_MOMENT.keys())
    return select_raid(state, route, params) is not None


def reply(dd, response, route, params, node, team_id, account_id, report=None):
    if route == 'singles_mission.view_missions_by_ids':
        definitions(dd, node, response, team_id, values(params, 'moment_ids'))
        return True
    if route == 'raids.enter':
        covers(dd, node, response, account_id, str(params.get('raid_id')))
        return True
    raid = select_raid(dd.state, route, params)
    if raid is None or route == 'raids.start_node' and 'team_id' not in params:
        return False
    entry = deepcopy(entry_for(dd.state, raid))
    run = entry.get('run')
    if route.endswith('.view_situations'):
        return situations(node, response, params, raid, run)
    if route == 'raids.create_team':
        if status(raid, run) in (0, 3, 4):
            run = entry['run'] = create(dd, raid)
        save(dd, raid, entry)
        node(response, 'TeamId').text = run['id']
        return True
    if route == 'raids.update_progress':
        settle(dd, raid, entry, run, params, account_id, report)
        rewards = node(response, 'NodeRewards')
        node(rewards, 'PlayerItems')
        node(rewards, 'RaidItems')
        progress(node, response, raid, run, account_id)
        return True
    team = params.get('raid_team_id', params.get('team_id'))
    if team and not same_team(team, run):
        raise ValueError('Team does not match this Showdown.')
    if route == 'raids.get_progress':
        progress(node, response, raid, run, account_id)
    elif route == 'raids.check_for_draft':
        node(response, 'raid', needs_draft=int(bool(run and run['paid'] and not ready(run))))
    elif run is None:
        return False
    elif route == 'raids.join_team':
        if active_raid(dd.state) != raid:
            save(dd, raid, entry)
        node(response, 'TeamId').text = run['id']
        progress(node, response, raid, run, account_id)
    elif route == 'raids.pay_entry_fees':
        if not run['paid']:
            if raid.fee and economy.wallet(dd.state) < raid.fee:
                raise economy.DDRequestError('Not enough Stubs for this Showdown.')
            run['paid'] = True
            save(dd, raid, entry, stubs=-raid.fee)
        node(response, 'StateId').text = '1'
    elif route == 'raids.get_picks':
        show_offers(dd, node, response, run)
    elif route == 'raids.pick_card':
        item = int(params.get('item_mlb_player_id', 0))
        accepted = run['paid'] and not ready(run) and item in run['offers'][len(run['picks'])]
        if accepted:
            slot = len(run['picks'])
            run['picks'].append(item)
            run['squad']['lineup'][slot] = [item, run['squad']['lineup'][slot][1]]
            save(dd, raid, entry)
        node(response, 'raid', pick_accepted=int(accepted or item in run['picks']))
    elif route in ('raids.view_team', 'singles_mission.view_teams'):
        if not ready(run):
            return False
        dd.view_team(response, squad_override=run['squad'], cards_override=cards_for(dd),
                     team_overrides=dict(use_dh='true', jersey_team_id=0))
    elif route == 'raids.view_lineup':
        view_lineup(dd, response, run)
    elif route == 'raids.start_node':
        index = int(params.get('node_index', -1))
        if status(raid, run) != 2 or not len(run['results']) <= index < len(raid.battles):
            raise ValueError('Select the next step of this Showdown.')
        if run['pending'] != index or active_raid(dd.state) != raid:
            run['results'] += [False] * (index - len(run['results']))       # Mini Bosses that were passed by
            run['pending'] = index
            save(dd, raid, entry)
        node(response, 'raid', started=1)
    elif route == 'raids.abandon':
        entry['run'] = None
        save(dd, raid, entry)
        node(response, 'raid', abandoned=1)
    elif route == 'raids.captain_info':
        node(response, 'captain', active=0, enabled=0)
    elif route not in ('raids.generate_lineup', 'raids.rarity_counts'):
        return False
    return True
