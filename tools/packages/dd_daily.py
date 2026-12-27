"""The daily login: the first start of a day stamps the nine-day card on Online\\ol_DailyLogin, and the ninth stamp is a
pack. SDS doesn't publish its daily rewards, so what each day gives is ours: a player at The Show Pack's odds, and The
Show Pack itself for the full card."""
from calendar import monthrange
from datetime import datetime

import dd_economy as economy
import dd_rewards
from dd_progression import mutable_inventory

STAMPS = 9


def reward(dd, days):
    if days % STAMPS == 0:
        return dd_rewards.pack(economy.SHOW_PACK)
    low, high = economy.draw_range(economy.PACKS[economy.SHOW_PACK].odds)
    return dd_rewards.Reward('item', economy.eligible_player(dd, low, high))


def check(dd, node, response):
    """mlb_login.check_daily. The page closes again by itself when the day has had its login."""
    now = datetime.now()
    days = dd.state.get('logins', [])
    new = not days or days[-1] < now.toordinal()
    row = node(response, 'login_data', is_first_login='false', is_daily_login=str(new).lower())
    if not new:
        return
    days = [*days, now.toordinal()]
    given = reward(dd, len(days))
    state = mutable_inventory(dict(dd.state, logins=days))
    dd_rewards.grant(dd, state, given, no_sell=False)
    dd.save(state)
    left = 24 * 60 - now.hour * 60 - now.minute
    row.attrib.update(login_stamp_index=str((len(days) - 1) % STAMPS), daily_double_tab='0', loyalty_reward_tab='0',
                      time_till_daily_reset=f'{left // 60} h {left % 60} m')
    dd_rewards.reward_face(dd, node, node(response, 'items'), given)


def month(dd, node, parent):
    """The Progress tab's Daily Login box: the days in a row and a bar for each day of the month."""
    now = datetime.now()
    today, days = now.toordinal(), dd.state.get('logins', [])
    streak = 0
    while streak < len(days) and days[-1 - streak] == days[-1] - streak and days[-1] >= today - 1:
        streak += 1
    row = node(node(parent, 'daily_login', month=now.strftime('%B'), streak=streak), 'days')
    packs = set(days[STAMPS - 1::STAMPS])
    coming = today + STAMPS - len(days) % STAMPS - (days[-1:] != [today])       # the next one, played daily
    first = today - now.day + 1
    for day in range(first, first + monthrange(now.year, now.month)[1]):
        node(row, 'day', is_today=int(day == today), logged_in=int(day in days),
             login_reward=int(day in packs or day >= coming and (day - coming) % STAMPS == 0))
