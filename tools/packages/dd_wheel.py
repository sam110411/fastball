"""The bonus wheel: every 30,000 XP past a program's last level is one spin (reward_game.*).

Its page (Online\\ol_RewardGame) draws 49 squares in three colors and six rewards, and stops on the square it is told
to. A spin is paid when it starts and kept until its page is done with it, so asking again shows the same one."""
from random import SystemRandom
import time

import dd_economy as economy
import dd_packs
import dd_programs
import dd_rewards
import dd_progression

ROUTES = {'reward_game.start', 'reward_game.finish', 'reward_game.update_xp', 'reward_game.add_bonus_xp'}
SPIN = 30000
SILVER, GOLD, DIAMOND = range(3)
SQUARES = (SILVER,) * 30 + (GOLD,) * 15 + (DIAMOND,) * 4        # ours: SDS doesn't give its odds
STUBS_PICTURE = 'icon_stub_256x256'
# When the path ends. Its page on SDS's servers said over 4,000 days in November 2026; the day itself isn't known.
END = 2145916800                # 2038-01-01
stubs, pack = dd_rewards.stubs, dd_rewards.pack
# Six rewards each, the first one not drawn on the program's own page. The 10th Inning's wheel has its Rewind Choice
# Pack and the Chase Pack (theshow.com), the multiplayer one has the last five here (recorded); the others are ours.
PRIZES = {
    dd_progression.XP_PATH: (
        (stubs(500), SILVER), (pack(economy.SHOW_PACK), SILVER), (pack(economy.BALLIN), GOLD),
        (pack(economy.HEADLINERS), GOLD), (pack(economy.REWIND), DIAMOND), (pack(economy.CHASE32), DIAMOND)),
    dd_programs.FOREVER: (
        (pack(economy.BALLIN), SILVER), (stubs(500), SILVER), (pack(economy.SHOW_PACK), SILVER),
        (dd_packs.PREMIER_RANDOM, GOLD), (pack(economy.LIVE88), GOLD), (dd_packs.VAULT, DIAMOND)),
}


def progress(state, program):
    """(XP past the program's last level, spins used)."""
    if program == dd_progression.XP_PATH:
        path = dd_progression.current(state)
        return path.get('xp', 0) - dd_progression.LEVELS[-1][0], path.get('bonus_claims', 0)
    entry = dd_programs.PROGRAMS[program]
    saved = dd_programs.saved_program(state, entry)
    return saved.get('points', 0) - entry.levels[-1][0], saved.get('bonus', 0)


def meter(state, program, past, used):
    """The XP on the wheel's bar; a full bar is a spin. (Two of the names only have the right hash.)"""
    ready = past - used * SPIN >= SPIN or state.get('wheel', {}).get('program') == program
    xp = SPIN if ready else max(0, past - used * SPIN)
    return dict(has_unlimited_reward=str(ready), unlimited_tickets_earned=str(xp), max_bonus_tickets=str(SPIN),
                formatted_bonus_pp4a92__=f'{xp:,}', formatted_max_bonus_tickets=f'{SPIN:,}',
                unlimited_currency_dakayr_c='XP')


def seconds_left():
    return max(0, END - int(time.time()))


def show(dd, node, row, program, past, used):
    """What a program's own page and its tile show of the wheel."""
    if program not in PRIZES:
        row.attrib.update(has_unlimited='0', has_unlimited_reward='False', unlimited_tickets_earned='0',
                          max_bonus_tickets='0')
        return
    fields = meter(dd.state or {}, program, past, used)
    row.attrib.update(fields, has_unlimited='1')
    rewards = node(row, 'unlimited_rewards', xp=fields['unlimited_tickets_earned'], xp_max=SPIN,
                   days_remaining_string=f'{seconds_left() // 86400:,} Days')
    for reward, _ in PRIZES[program]:
        node(rewards, 'unlimited_reward', texture_name=picture(reward))


def picture(reward):
    return STUBS_PICTURE if reward.kind == 'stubs' else economy.PACKS[reward.value].texture


def prize_row(node, parent, tag, slot, reward, tier, **fields):
    money = reward.kind == 'stubs'
    row = node(parent, tag, slot_id=slot, item_id=0 if money else reward.value, tier=tier, **fields)
    node(row, 'item', texture_name=picture(reward), reward_type=int(money),
         formatted_stubs=f'{reward.value:,}' if money else '')


def spin(dd, requested):
    """The spin its page shows now: the one under way, or a new one, paid at once."""
    current = dd.state.get('wheel')
    if current:
        return current
    program = next((program for program in dict.fromkeys((requested, *PRIZES)) if program in PRIZES
                    and meter(dd.state, program, *progress(dd.state, program))['has_unlimited_reward'] == 'True'), None)
    if program is None:
        raise economy.DDRequestError('Earn more XP for the next bonus reward.')
    draw = SystemRandom()
    squares = draw.sample(SQUARES, len(SQUARES))
    index = draw.randrange(len(squares))
    slot = draw.choice([slot for slot, (_, tier) in enumerate(PRIZES[program]) if tier == squares[index]])
    state = dict(dd.state)
    dd_progression.mutable_inventory(state)
    past, used = progress(state, program)
    if program == dd_progression.XP_PATH:
        state['progression'] = {**dd_progression.current(state), 'bonus_claims': used + 1}
    else:
        saved = state['dd_programs']
        state['dd_programs'] = {**saved, str(program): {**saved[str(program)], 'bonus': used + 1}}
    # The XP path's rewards can be sold, a program's follow its own rule.
    dd_rewards.grant(dd, state, PRIZES[program][slot][0], no_sell=False if program == dd_progression.XP_PATH else None)
    state['wheel'] = dict(program=program, squares=''.join(map(str, squares)), index=index, slot=slot)
    dd.save(state)
    return state['wheel']


def reply(dd, node, response, route, params):
    if route == 'reward_game.start':
        current = spin(dd, int(params.get('program_id') or 0))
        prizes = PRIZES[current['program']]
        rewards = node(node(response, 'reward_game', program_id=current['program']), 'unlimited_rewards')
        for slot, (reward, tier) in enumerate(prizes):
            prize_row(node, rewards, 'unlimited_reward_possibility', slot, reward, tier)
        for tier in current['squares']:
            node(rewards, 'unlimited_reward', tier=tier)
        reward, tier = prizes[current['slot']]
        prize_row(node, rewards, 'selected_reward', current['slot'], reward, tier, index=current['index'],
                  stubs=reward.value if reward.kind == 'stubs' else 0)
    elif route == 'reward_game.finish':
        if dd.state.get('wheel'):
            dd.save({key: value for key, value in dd.state.items() if key != 'wheel'})
    elif route == 'reward_game.update_xp':
        # The bar after a game. "True" sends the player to the wheel and back.
        path = dd_progression.XP_PATH
        fields = meter(dd.state, path, *progress(dd.state, path))
        node(response, 'program', id=path, tickets_consumed=fields['has_unlimited_reward'].lower(), **fields)
    return True
