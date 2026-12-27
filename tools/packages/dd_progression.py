"""The XP Reward Path: its levels and missions, what a game earns on it, and the page after a game."""

from bisect import bisect_right
from copy import deepcopy
from dataclasses import dataclass

import dd_economy as economy
import dd_rewards


XP_PATH = 26026
NAME = '10th Inning XP Path'
# The track's PROGRESS_SUBTITLE query uses this XML key (hash 0x9d6f7654).
TRACK_CURRENCY = 'progress_currency_paap5ap5_j1_'
CURRENCY_XP, CURRENCY_AFFINITY, CURRENCY_STARS = 0, 1, 2

P = lambda product: dd_rewards.Reward('pack', product, False)
C = lambda item: dd_rewards.Reward('catalogue', item, False)
S = lambda amount: dd_rewards.Reward('stubs', amount)

LEVELS = (
    (3000, (P(economy.NOW_LATER),)),
    (7500, (P(economy.BALLIN),)),
    (12500, (P(economy.SHOW_PACK),)),
    (17500, (S(500),)),
    (22500, (P(economy.NOW_LATER),)),
    (27500, (C(68869),)),
    (32500, (S(500),)),
    (37500, (P(economy.SHOW_PACK),)),
    (42500, (P(economy.BALLIN),)),
    (50000, (P(economy.REWIND),)),
    (57500, (P(economy.NOW_LATER),)),
    (65000, (C(68930),)),
    (72500, (S(1000),)),
    (80000, (P(economy.BALLIN),)),
    (87500, (P(economy.FINEST),)),
    (95000, (C(68543),)),
    (102500, (P(economy.NOW_LATER),)),
    (110000, (P(economy.HEADLINERS),)),
    (117500, (P(economy.BALLIN),)),
    (125000, (S(1000),)),
    (132500, (P(economy.LIVE88),)),
    (140000, (C(69709),)),
    (150000, (P(economy.NOW_LATER),)),
    (160000, (S(1000),)),
    (170000, (P(economy.REWIND),)),
    (180000, (P(economy.HEADLINERS),)),
    (190000, (P(economy.BALLIN),)),
    (200000, (S(1500),)),
    (210000, (P(economy.NOW_LATER),)),
    (220000, (P(economy.ULTRA_FINEST),)),
    (230000, (P(economy.BALLIN),)),
    (240000, (C(68853),)),
    (250000, (P(economy.SHOW_PACK),)),
    (260000, (S(2000),)),
    (270000, (P(economy.NOW_LATER),)),
    (280000, (P(economy.HEADLINERS),)),
    (290000, (P(economy.REWIND),)),
    (300000, (S(2500),)),
    (310000, (P(economy.NOW_LATER),)),
    (325000, (C(68858),)),
    (340000, (P(economy.HEADLINERS),)),
    (355000, (P(economy.LIVE90),)),
    (370000, (P(economy.NOW_LATER),)),
    (385000, (P(economy.CHASE_ANY),)),
    (400000, (C(68896),)),
)
ROUTES = frozenset(('arena.active_xp_program', 'mission.view_client', 'program.mission_details',
                    'program.all_progress', 'program.view', 'program.list_filtered', 'program.list',
                    'program.overview', 'program.find_active'))


@dataclass(frozen=True)
class Task:
    key: str
    name: str
    target: int
    credit: int
    group: str
    detail: str
    stat: str
    modes: tuple = ()


GAMEPLAY_XP_DESCRIPTION = ('Play any mode in MLB The Show! Each game you play earns XP '
                           'which progresses this program and unlocks new rewards.')
BOSS_COLLECTION = 'Inning Boss Collection'
FIRST_DROP = '1st Drop Missions'
TASK_GROUPS = (
    (BOSS_COLLECTION, 'Collect the 9th Inning XP Reward Path bosses and the 10th Inning XP Path Voucher.'),
    (FIRST_DROP, 'Complete Missions in Diamond Dynasty games to earn XP in the 10th Inning XP Reward Path.'),
)
# The missions that a collection finishes: its number, which View Collection passes on.
COLLECTIONS = {'ninth_inning_boss_collection': 27600, 'tenth_inning_xp_path_voucher': 27601}
TASKS = (
    Task('runs', '10 Runs', 10, 4000, FIRST_DROP, 'Score 10 runs on any difficulty.', 'RUNS'),
    Task('conquest_strikeouts', '20 Strikeouts in Conquest', 20, 5500, FIRST_DROP,
         'Strike out 20 batters in Conquest on any difficulty.', 'K', ('Conquest',)),
    Task('ranked_xbh', '15 XBH in Ranked', 15, 7500, FIRST_DROP,
         'Tally 15 extra-base hits in Weekend Classic and Solo or Co-op Ranked.',
         'XBH', ('1 vs 1 Ranked', 'Ranked Co-op', 'Weekend Classic')),
    Task('home_runs', '25 Home Runs', 25, 7500, FIRST_DROP, 'Hit 25 home runs on any difficulty.', 'HR'),
    Task('total_bases', '150 Total Bases', 150, 7500, FIRST_DROP,
         'Tally 150 total bases on any difficulty.', 'TB'),
    Task('ninth_inning_boss_collection', '9th Inning Boss Collection', 2, 1000, BOSS_COLLECTION,
         'Collect the two 9th Inning XP Reward Path bosses for a voucher to redeem for 30,000 XP '
         'in the 10th Inning XP Reward Path.', 'collected', ('Collections',)),
    Task('tenth_inning_xp_path_voucher', '10th Inning XP Path Voucher', 1, 30000, BOSS_COLLECTION,
         'Collect the 10th Inning XP Path Voucher for 30,000 XP.', 'collected', ('Collections',)),
)


def current(state):
    return state.get('progression', {'xp': state.get('cpu_progress', {}).get('xp', 0)})


def advance(state, gameplay_xp, increments=None):
    """Update a new save value before the caller atomically saves its verified receipt."""
    mutable_inventory(state)
    before = current(state)
    old, stats, xp = before.get('stats', {}), dict(before.get('stats', {})), before.get('xp', 0)
    for key, count in (increments or {}).items():
        stats[key] = stats.get(key, 0) + count
    earned = gameplay_xp + sum(task.credit for task in TASKS
                               if old.get(task.key, 0) < task.target <= stats.get(task.key, 0))
    state['progression'] = dict(before, xp=xp + earned, stats=stats)
    for threshold, rewards in LEVELS:
        if xp < threshold <= xp + earned:
            for reward in rewards:
                dd_rewards.grant(None, state, reward, source=NAME)
    return earned


def record_game(state, report, side, *, mode='', dd=None, card_ids=None):
    """Credit a game's missions and Parallel XP; its XP comes from the game itself (gameplay_xp). One that was left
    early pays Parallel XP alone: missions need finished games."""
    finished = report['outcome'] == 'FINISHED'
    other = 'home' if side == 'away' else 'away'
    totals = report['totals']
    metrics = report.get('progress_stats', {})
    batting = metrics.get(side, {})
    strikeouts = metrics.get(other, {}).get('batter_strikeouts', 0)
    increments = dict(wins=int(totals[side]['runs'] > totals[other]['runs']),
                      runs=totals[side]['runs'], hits=totals[side]['hits'],
                      strikeouts=strikeouts, home_runs=batting.get('home_runs', 0),
                      pitching_outs=batting.get('pitching_outs', 0), total_bases=batting.get('total_bases', 0))
    if mode == 'Conquest':
        increments['conquest_strikeouts'] = strikeouts
    increments['ranked_xbh'] = batting.get('extra_base_hits', 0)        # nobody plays online here
    tracked = report.get('game_uuid')
    before = current(state).get('xp', 0)
    advance(state, 0, increments if finished else None)
    if tracked:
        import dd_affinity
        import dd_programs
        if dd is not None and card_ids is None:
            from dd import ids
            card_ids = ids(dd.active_squad(state))
        if dd is not None:
            import dd_growth
            dd_growth.record_game(dd, state, report, side, set(card_ids or ()))
        if not finished:
            return current(state)['xp'] - before
        dd_programs.record_game(dd, state, report, side, mode or 'Play vs CPU',
                                extra_programs=dd_affinity.PROGRAMS if dd is not None else (),
                                allowed_items=set(card_ids or ()))
    return current(state)['xp'] - before


def task_row(node, parent, task, index, stats, tag):
    from dd_programs import ANY_MODE

    count = min(task.target, stats.get(task.key, 0))
    modes = task.modes or ANY_MODE
    collection = COLLECTIONS.get(task.key)
    row = node(parent, tag, id=collection or index, name=task.name, description=task.detail, type_tab=0,
               type=4 if collection else 0, tickets=task.credit, mode_name=', '.join(modes), stat=task.stat,
               progress_current=count, progress_max=task.target, is_complete=int(count == task.target))
    node(row, 'items')
    where = node(row, 'where_to_play')
    for mode in modes:
        node(where, 'mode', name=mode)


def mission_rows(stats):
    """The missions for the newer Programs pages (dd_programs.mission_types)."""
    from dd_programs import MISSION_KINDS, MissionRow
    return [MissionRow(MISSION_KINDS['collection'] if task.key in COLLECTIONS else 2, task.name, task.detail,
                       min(task.target, stats.get(task.key, 0)), task.target, task.credit) for task in TASKS]


def detail(dd, node, header, progress):
    from dd_programs import mission_types, reward_path

    maximum, earned, stats = LEVELS[-1][0], progress.get('xp', 0), progress.get('stats', {})
    mission_types(dd, node, header, mission_rows(stats))
    stage = node(node(header, 'stages'), 'stage', stage=0, is_unlocked=1)
    group = lambda name: dd_rewards.local_id('group', f'{XP_PATH}:{name}')
    node(stage, 'goals', id=group('Gameplay XP'), name='Gameplay XP', description=GAMEPLAY_XP_DESCRIPTION,
         mode_name='All modes', type=0, is_group=0, type_tab=0)
    groups = {name: node(stage, 'goals', id=group(name), name=name, description=description, type=2, is_group=1,
                         type_tab=0) for name, description in TASK_GROUPS}
    for index, task in enumerate(TASKS, 1):
        task_row(node, groups[task.group], task, index, stats, 'goal')
    reward_path(dd, node, header, LEVELS, min(earned, maximum),
                {threshold for threshold, _ in LEVELS if threshold <= earned})


def program(dd, node, parent, progress, *, tiers=True):
    import dd_wheel
    from dd_programs import tile_progress

    value, maximum = progress.get('xp', 0), LEVELS[-1][0]
    level, shown = sum(threshold <= value for threshold, _ in LEVELS), min(value, maximum)
    missions = mission_rows(progress.get('stats', {}))
    header = node(parent, 'program', id=XP_PATH, xp_program_id=XP_PATH, name=NAME, name_short=NAME,
                  description='Earn Gameplay XP in every game.', tickets_earned=shown, ticket_earned=shown,
                  xp_earned=value, total_program_tickets=maximum, max_program_tickets=maximum, total_tickets=maximum,
                  xp_to_next_level=LEVELS[min(level, len(LEVELS) - 1)][0] - shown, current_level=level,
                  next_level=min(level + 1, len(LEVELS)), percent_complete=100 * shown // maximum,
                  is_complete=int(shown == maximum), current_stage=0, xp_earned_apao34n_=f'{value:,}',
                  num_rewards_redeemed=level, program_type='XP', ui_type=0, show_timer=1,
                  remaining_time=dd_wheel.seconds_left(), num_missions=len(missions),
                  num_missions_complete=sum(row.done >= row.target for row in missions),
                  **{TRACK_CURRENCY: CURRENCY_XP})
    tile_progress(dd, node, header, LEVELS, value)
    dd_wheel.show(dd, node, header, XP_PATH, value - maximum, progress.get('bonus_claims', 0))
    if tiers:
        detail(dd, node, header, progress)
    return header


def reply(dd, node, response, route, params):
    progress = current(dd.state or {})
    if route == 'arena.active_xp_program':
        # The bar next to the hub's tabs (dd_TopNav) shows the path's progress.
        maximum = LEVELS[-1][0]
        node(response, 'program', id=XP_PATH, xp_program_id=XP_PATH, tickets_earned=min(progress['xp'], maximum),
             max_tickets=maximum)
        return True
    requested = int(params.get('program_id', 0) or 0)
    if requested not in (0, XP_PATH):
        return False
    stats = progress.get('stats', {})
    if route in ('program.mission_details', 'mission.view_client'):
        if route == 'program.mission_details':
            from dd_programs import mission_types
            mission_types(dd, node, response, mission_rows(stats), detail=int(params.get('mission_type') or -1))
        parent = node(response, 'missions')
        for index, task in enumerate(TASKS, 1):
            task_row(node, parent, task, index, stats, 'mission')
    elif route in ('program.view', 'program.overview'):
        program(dd, node, response, progress)
    elif route == 'program.find_active':
        program(dd, node, response, progress, tiers=False)
    else:
        from dd_programs import list_programs, progress_row

        def xp_path(parent):
            if route != 'program.all_progress':
                program(dd, node, parent, current(dd.state or {}), tiers=False)
                return
            progress_row(node, parent, XP_PATH, NAME, progress.get('xp', 0), LEVELS[-1][0], [
                (COLLECTIONS.get(task.key, index), row.name, row.done, row.target)
                for index, (task, row) in enumerate(zip(TASKS, mission_rows(stats)), 1)])

        return list_programs(dd, node, response, route, params, xp_path)
    return True


# ---- What a game of any mode brings in, for the page after it. The title asks for that page once the game has told its
# last XP, and for program.all_progress both as it loads a game and on that page.
def holdings(state):
    """All that a game can add to, as it is now."""
    return dict(xp=current(state).get('xp', 0), stubs=economy.wallet(state), packs=set(state.get('packs', {})),
                items=dict(state.get('owned_items', {})), no_sell=dict(state.get('no_sell_items', {})))


def begin_game(dd):
    """The title loads a game, or shows the page after one: that page stays as it is, since the reward wheel leads back
    to it, and what comes in from here on belongs to the next."""
    if not dd.page_shown:
        dd.last_game = None
    dd.page_shown = False
    dd.before_game, dd.paid_by, dd.owed_xp, dd.game_xp = holdings(dd.state), {}, 0, 0


def end_game(dd, mode, game):
    """A game was reported. `mode` stands beside the rewards that no program or mission paid."""
    dd.last_game = dict(before=dd.before_game or holdings(dd.state), mode=mode, uuid=game)


def gameplay_xp(dd, points):
    """The XP that the game has counted since it last told, in any mode (profile_state.xp_up). A bad half-inning can
    cost some: the next ones of that game make up for it, the path never goes back."""
    owed = dd.owed_xp + points
    dd.game_xp += points
    state = dict(dd.state)
    if owed > 0:
        advance(state, owed)
    dd.owed_xp = min(owed, 0)
    game = dd.last_game
    receipt = dd.receipt(game['uuid']) if game and 'earnings' not in game else None
    more = current(state).get('xp', 0) - game['before']['xp'] - receipt.get('xp', 0) if receipt else 0
    if more:
        receipt['xp'] = receipt.get('xp', 0) + more             # the box score shows it
        if game['mode'] == 'Diamond Quest':
            run = state['diamond_quest']
            state['diamond_quest'] = dict(run, earned_xp=run.get('earned_xp', 0) + more)
    if more or owed > 0:
        dd.save(state)


def earnings(dd, game):
    """What came in since a game began; final once it was asked for."""
    if 'earnings' not in game:
        state, before = dd.state, game['before']
        items = []
        for item, total in state.get('owned_items', {}).items():
            had = before['items'].get(item, 0)
            locked = state.get('no_sell_items', {}).get(item, 0) - before['no_sell'].get(item, 0)
            for count, no_sell in ((total - had - locked, False), (locked, True)):
                if count > 0:
                    items.append(dict(id=int(item), count=count, no_sell=no_sell, source=dd.paid_by.get(item),
                                      is_new=int(not had and int(item) not in dd.base_owned(state))))
        game['earnings'] = dict(
            xp=current(state).get('xp', 0) - before['xp'], gameplay_xp=dd.game_xp,
            stubs=economy.wallet(state) - before['stubs'], items=items,
            packs={identifier: dict(pack, source=dd.paid_by.get(identifier))
                   for identifier, pack in state.get('packs', {}).items() if identifier not in before['packs']})
    return game['earnings']


def label(reward):
    if reward.kind == 'pack':
        return economy.PACKS[reward.value].name
    if reward.kind == 'stubs':
        return f'{reward.value:,} Stubs'
    name, series, rank, _ = economy.REWARD_CARDS[reward.value]
    return f'{rank} {name} ({series})'


def level_starts(before, xp):
    """Where each level begins, from 0, for the bar of the page after a game. The title fills it from `before` to `xp`
    and tells each new level on the way, but it counts them from the first start above `before` and so misses one: the
    starts of the levels reached so far move down by one for it."""
    starts = [0, *(threshold for threshold, _ in LEVELS)]
    was, now = (bisect_right(starts, value) - 1 for value in (before, xp))
    if was < now:
        starts[:now] = starts[1:now + 1] if was > 0 else [before, *starts[1:now]]
    return starts


def post_game(dd, node, response):
    if dd.last_game is None:                    # a game of another mode, or one that couldn't be read
        end_game(dd, 'Diamond Dynasty', None)
    dd.page_shown, game = True, dd.last_game
    earned, progress = earnings(dd, game), current(dd.state)
    xp = progress.get('xp', 0)
    post = node(response, 'post_game', earned_tickets=earned['xp'], earned_stubs=earned['stubs'])
    rewards = node(post, 'rewards')
    for item in earned['items']:
        economy.profile_item(node, rewards, economy.item_fields(dd, item['id']), item['count'], item['no_sell'],
                             is_new=item['is_new'], source_name=item['source'] or game['mode']).tag = 'reward'
    for identifier, pack in earned['packs'].items():
        row = economy.pack_row(node, rewards, identifier, pack)
        row.tag = 'reward'
        row.set('source_name', pack['source'] or game['mode'])
    header = program(dd, node, post, progress, tiers=False)
    # Past the last level the page fills the wheel's bar too (reward_game.update_xp).
    header.attrib.update(is_featured_program='True',
                         just_completed_program=str(xp - earned['xp'] < LEVELS[-1][0] <= xp))
    for level, start in enumerate(level_starts(xp - earned['gameplay_xp'], xp)):
        node(header, 'reward_data', level=level, tickets_required=start)
    # The next levels' rewards, as many as the page has columns for. Without any it says that the path is complete.
    ahead = [(level, threshold, reward) for level, (threshold, (reward, *_)) in enumerate(LEVELS, 1) if threshold > xp]
    for level, threshold, reward in ahead[:8]:
        row = node(header, 'xp_reward', level=level, name=label(reward), tickets_required=threshold)
        if reward.kind == 'stubs':
            node(node(row, 'extra_reward'), 'reward', amount=reward.value, type_index=1, label='Stubs')
        else:
            item = node(row, 'reward')
            if reward.kind == 'pack':
                economy.pack_row(node, item, reward.value, {'product': reward.value, 'no_sell': False})
            else:
                economy.profile_item(node, item, economy.item_fields(dd, reward.value), 1, False)


def mutable_inventory(state):
    """Copy the nested maps that progression may update on a pending receipt."""
    for key in ('packs', 'owned_items', 'no_sell_items'):
        if key in state:
            state[key] = deepcopy(state[key])
    return state
