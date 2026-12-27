"""The exchanges of local Diamond Dynasty."""

from copy import deepcopy
from dataclasses import dataclass
from math import exp

import dd_economy as economy
import dd_programs as programs
import dd_rewards
from dd_collections import VARIANT_VOUCHERS, identifier, locked_ids


BATTLE_ROYALE, PLAYERS, ITEMS = 720002, 720001, 720004
GROUPS = (
    (BATTLE_ROYALE, 'Battle Royale', 'EXCHANGE_BR'),
    (PLAYERS, 'Players', 'EXCHANGE_PLAYERS'),
    (ITEMS, 'Items', 'EXCHANGE_ITEMS'),
)
BRONZE, SILVER, GOLD = (
    dd_rewards.product(f'{label} Exchange Pack', f'Contains 1 {label} player.',
                     texture=f'PACK_EXCHANGE_{label.upper()}', band=band, series='Live')
    for label, band in (('Bronze', (65, 74)), ('Silver', (75, 79)), ('Gold', (80, 84)))
)
VARIANT_PACK = dd_rewards.product('Spooky Variant Voucher Pack', 'Contains 1 Spooky Variant Voucher.',
                                draws=VARIANT_VOUCHERS)
DEGROM = dd_rewards.card('Jacob deGrom', 'Milestone', 99)
COMMON = 721012
STARTER_EXCHANGE = 721013
PAGE_SIZE = 8


@dataclass(frozen=True)
class Exchange:
    id: int
    name: str
    target: int
    reward: dd_rewards.Reward
    ranks: tuple = ()
    series: str = ''
    exact: tuple = ()
    provenance: str = 'local (points target unread)'
    description: str = ''


EXCHANGES = {rule.id: rule for rule in (
    *(Exchange(721001 + i, f'Exchange 85+ OVR Live Series Players for 2026 Finest {name}', 100000,
               dd_rewards.card(name, '2026 Finest', 99), (85, 99), 'Live')
      for i, name in enumerate(('James Wood', 'Brice Turang', 'Yandy Díaz', 'Parker Messick'))),
    Exchange(721005, 'Exchange Red Diamonds for Spooky Variant Voucher Pack', 100000,
             dd_rewards.pack(VARIANT_PACK), (95, 99),
             description='Exchange Red Diamonds and receive a Spooky Variant Voucher Pack. Collect the voucher with the base Spooky player item.'),
    Exchange(721006, 'Exchange Variant Spooky Vouchers for Spooky Variant Voucher Pack', 100,
             dd_rewards.pack(VARIANT_PACK), exact=VARIANT_VOUCHERS),
    Exchange(721007, 'Exchange No-Sell Milestone Jacob deGrom for Sellable Milestone Jacob deGrom', 100,
             DEGROM, exact=(DEGROM,)),
    Exchange(721008, 'Exchange 82+ OVR Players for Cityscapes Robin Yount', 30000,
             dd_rewards.card('Robin Yount', 'Cityscapes'), (82, 99)),
    Exchange(721009, 'Exchange Players for World Baseball Classic Austin Wells', 10000,
             dd_rewards.card('Austin Wells', dd_rewards.WBC_SERIES), (0, 99)),
    Exchange(721010, 'Exchange Silver Players for a Gold Player', 3, dd_rewards.pack(GOLD), (75, 79),
             provenance='local (three cards shown on the hub)'),
    Exchange(721011, 'Exchange Bronze Players for a Silver Player', 10000, dd_rewards.pack(SILVER), (65, 74)),
    Exchange(COMMON, 'Exchange Common Players for a Bronze Player', 2250, dd_rewards.pack(BRONZE), (0, 64),
             provenance='recorded', description='Exchange Common Players and Receive a Bronze Player Pack'),
    Exchange(STARTER_EXCHANGE, 'Exchange Common Live Series Players', 300, dd_rewards.pack(BRONZE), (0, 64), 'Live',
             provenance='local reward; Starter goal is recorded'),
)}

programs.NUMBERS['exchange', 'Common Live Series'] = STARTER_EXCHANGE


def value(ovr):
    if ovr <= 60:
        return 100
    if ovr <= 64:
        return (106, 128, 156, 191)[ovr - 61]
    # Show 23 formula as a local extrapolation for the unread Show 26 bands.
    t = ovr - 75
    return min(100000, max(100, round(exp(7.55991802 + 0.222300533 * t
                                        + 0.00129263993 * t**2 + 0.0000151926318 * t**3))))


def squad_ids(state):
    squad = state.get('squad', {})
    return {item for item, _ in squad.get('lineup', ())} | {
        item for role in ('bench', 'relief', 'starters') for item in squad.get(role, ())}


def eligible(dd, state, rule):
    locked = locked_ids(dd, state)
    base = dd.base_owned(state)
    squad = squad_ids(state)
    no_sell = state.get('no_sell_items', {})
    exact = {identifier(dd, reward) for reward in rule.exact}
    result = {}
    for key, count in state.get('owned_items', {}).items():
        item_id = int(key)
        protected = max(no_sell.get(key, 0), int(item_id in locked | squad and item_id not in base))
        card = dd.cards.get(item_id)
        if exact:
            if item_id not in exact:
                continue
            if rule.id == 721006:
                protected = max(1, protected)  # Spend only duplicates of variant vouchers.
            if rule.id == 721007:
                count, protected = min(count, no_sell.get(key, 0)), int(item_id in locked | squad)
            points, provenance = 100, 'local (flat swap value)'
        else:
            if card is None or not rule.ranks[0] <= card.rank <= rule.ranks[1]:
                continue
            if rule.series and (card.imported or {}).get('series', 'Live') != rule.series:
                continue
            points = 1 if rule.id == 721010 else value(card.rank)
            provenance = ('recorded' if 51 <= card.rank <= 64 and rule.id != 721010
                          else 'local (points extrapolated)')
        if count > protected:
            result[item_id] = (count - protected, points, provenance)
    return result


def item_selection(params, quantities=False):
    try:
        raw_ids = str(params.get('item_ids', ''))
        if len(raw_ids) > 13000:
            raise ValueError
        item_ids = [int(part) for part in raw_ids.removesuffix(',').split(',')]
        if not 1 <= len(item_ids) <= 1000 or len(item_ids) != len(set(item_ids)) or min(item_ids) <= 0:
            raise ValueError
        if not quantities:
            return sorted(item_ids)
        raw_amounts = str(params.get('item_qtys', ''))
        if len(raw_amounts) > 5000:
            raise ValueError
        amounts = [int(part) for part in raw_amounts.removesuffix(',').split(',')]
        if len(item_ids) != len(amounts) or not all(0 < amount <= 999 for amount in amounts):
            raise ValueError
        return sorted([item_id, amount] for item_id, amount in zip(item_ids, amounts))
    except ValueError as exc:
        raise economy.DDRequestError('Invalid item selection.') from exc


def exchange_advance(dd, rule, selection):
    """Hand the chosen cards in. What they are worth stays in the exchange's points bar until that is full, which gives
    the reward and empties it. -> whether it did"""
    state = deepcopy(dd.state)
    holdings = eligible(dd, state, rule)
    if not all(item in holdings and count <= holdings[item][0] for item, count in selection):
        return False        # an old list: the page asks for it again
    for item, count in selection:
        for owned in (state['owned_items'], *((state['no_sell_items'],) if rule.id == 721007 else ())):
            owned[str(item)] -= count
            if not owned[str(item)]:
                del owned[str(item)]
    progress = state.setdefault('dd_exchanges', {}).setdefault('progress', {})
    points = progress.pop(str(rule.id), 0) + sum(holdings[item][1] * count for item, count in selection)
    complete = points >= rule.target
    if complete:
        dd_rewards.grant(dd, state, rule.reward, no_sell=False)
    else:
        progress[str(rule.id)] = points
    common = sum(holdings[item][1] * count for item, count in selection
                 if item in dd.cards and dd.cards[item].rank < 65
                 and (dd.cards[item].imported or {}).get('series', 'Live') == 'Live')
    if common:
        programs.reach(dd, state, 'exchange', 'Common Live Series', common)
    dd.save(state)
    return complete


def exchange_reply(dd, node, response, route, params):
    if route == 'mission.view_groups' and str(params.get('mission_group_category', '')).lower() == 'exchange':
        parent = node(response, 'mission_groups')
        for group, name, texture in GROUPS:
            node(parent, 'mission_group', id=group, name=name, texture_name=texture)
        return True
    if route == 'mission.view_group':
        group = int(params.get('mission_group_id', 0) or 0)
        if group not in {row[0] for row in GROUPS}:
            return False
        parent = node(response, 'missions')
        if group == PLAYERS:
            for entry in EXCHANGES.values():
                if entry.id == STARTER_EXCHANGE:
                    continue
                row = node(parent, 'mission', id=entry.id, name=entry.name,
                           description=entry.description or entry.name, criteria_id=2, is_complete='false',
                           time_remaining=0, repeatable_tab=0, provenance=entry.provenance)
                reward = node(row, 'reward', display_index=0)
                dd_rewards.reward_face(dd, node, reward, entry.reward)
                node(reward, 'extras')
        return True
    if route not in ('mission.view_exchange', 'mission.advance'):
        return False
    mission_id = int(params.get('mission_id', 0) or 0)
    rule = EXCHANGES.get(mission_id)
    if rule is None:
        return False
    if route == 'mission.advance':
        complete = exchange_advance(dd, rule, item_selection(params, quantities=True))
        # 1 says that the exchange is complete; after anything else the page asks for the list again. It needs the row
        # either way: without one it reads the last answer's, which is gone by then.
        node(response, 'advancement_results', state_id=int(complete))
        return True
    options = eligible(dd, dd.state, rule)
    ordered = sorted(options, key=lambda item: (options[item][1], item))
    pages = max(1, -(-len(ordered) // PAGE_SIZE))
    page = min(pages, max(1, int(params.get('page', 1))))
    visible = ordered[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
    feed = node(response, 'feed', page=page, total_pages=pages)
    description = rule.description or rule.name
    node(feed, 'mission', id=mission_id, display_type=0, max_progress=rule.target,
         current_progress=dd.state.get('dd_exchanges', {}).get('progress', {}).get(str(mission_id), 0),
         description=description, description_aaaa819e____=description, provenance=rule.provenance)
    rows = node(feed, 'items', count=len(visible), total=len(ordered))
    for item_id in visible:
        count, points, provenance = options[item_id]
        economy.profile_item(node, rows, economy.item_fields(dd, item_id), count, False,
                             feed_value=points, show_feed_value_aaadajazg_x_=1, is_feed=0,
                             provenance=provenance)
    return True
