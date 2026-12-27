"""Local DD onboarding, pack catalogue and wallet settlement."""

from bisect import bisect_right
from copy import deepcopy
from dataclasses import dataclass
from math import lcm
from secrets import SystemRandom, choice, randbelow
from uuid import uuid4

import dd_cosmetics
import dd_shop_local as local_shop
from card_import26 import RARITY_THRESHOLDS
from dd_shop_local import CITY_CHOICE, HOLIDAY, PIT_CITY, TEX_CITY, TOPPS_BATS, TURKEY


STARTING_STUBS = 5000
GURRIEL = 116302
GOLD_STARTER = 119829  # Eury Pérez, 81 OVR in the supplied Live Series roster.
LEGACY_STARTER = 510001
SHOW_PACK, DD_STARTER, EQUIPMENT, SILVER, GOLD, CHASE32, BATSKIN, AUDIO = range(510010, 510018)
NOW_LATER, BALLIN, HEADLINERS, LIVE88, LIVE90, CHASE_ANY = range(510020, 510026)
REWIND, FINEST, ULTRA_FINEST = range(510026, 510029)
BELTRAN_OFFER, LOMBARD_OFFER = 510030, 510031
HOME_SHOP_OFFERS = (HOLIDAY, TURKEY, BELTRAN_OFFER, TOPPS_BATS, LOMBARD_OFFER)
HOME_SHOP_PACKS_DESTINATION = 7
# The Home tab's first and last tile, both squares (box_type 1). The pictures ANN_SQUARE_* are only a background, for a
# tile with two cards, each with a line and a text (sub_box_type 2); ANN_FEATURE_* are the whole tile (0). 29 opens the
# XP Reward Path.
HOME_XP_PATH = dict(id=26026, box_type=1, sub_box_type=2, main_title='10th Inning', main_desc='XP Reward Path',
                    background_texture='ANN_SQUARE_INNING_10', destination_index=29)
HOME_STORYLINES = dict(id=26027, box_type=1, sub_box_type=0, main_title='Storylines',
                       background_texture='ANN_FEATURE_STORYLINES', destination_index=42)
CPU_GRADES = ('common', 'bronze', 'silver', 'gold', 'diamond')
CPU_ODDS = {
    'Rookie': (4000, 3799, 2032, 148, 21),
    'Veteran': (2000, 5799, 2032, 148, 21),
    'All-Star': (1000, 5575, 3197, 196, 32),
    'Hall of Fame': (0, 5285, 3579, 1102, 34),
    'Legend': (0, 4285, 4561, 1118, 36),
    'G.O.A.T.': (0, 0, 8890, 910, 200),
}
SHOW_ODDS = ((85, 40), (80, 10), (75, 3))
SHOW_CHASE_DENOMINATOR, SHOW_WITT_DENOMINATOR, CHASE_RANDY_DENOMINATOR = 100, 20, 9
SHOW_DESCRIPTION = ('Four player cards and one assorted item. Bonus draws can yield Chase Pack 32 '
                    'or the Topps Update Bobby Witt Jr. card.')
# FRONTEND.LANG_EN prints this item field (hash 0xf1697e59) on the selected reward button.
ITEM_LABEL_FIELD = 'item_label_aaadeb49z9__'


class DDRequestError(ValueError):
    pass


@dataclass(frozen=True)
class Pack:
    name: str
    texture: str
    odds: tuple = ()
    choices: tuple = ()
    choice_sizes: tuple = ()
    reward_uuid: str = ''
    contents: tuple = ()
    choice_rounds: tuple = ()
    description: str = ''
    tabs: tuple = ()        # a choice pack's rounds: ((tab of the install's own items, how many to offer), ...)

    @property
    def is_choice(self):
        return bool(self.choices or self.choice_sizes or self.choice_rounds)


@dataclass(frozen=True)
class Product:
    name: str
    cost: int
    packs: tuple
    odds: tuple
    limit: int = 0
    no_sell: bool = False
    description: str = ''
    texture: str = ''


PACKS = {
    SHOW_PACK: Pack('The Show Pack', 'PACK_THESHOW', SHOW_ODDS, description=SHOW_DESCRIPTION),
    DD_STARTER: Pack('DD Starter Pack', 'PACK_DD_INTROGOLDPITCHER', ((80, 1),)),
    EQUIPMENT: Pack('Equipment Choice Pack', 'CPACK_BATSKINS', choices=(541001, 541002, 541003)),
    SILVER: Pack('Silver Topper', 'PACK_TOPPERS_SILVER', ((85, 50), (80, 10), (75, 1))),
    GOLD: Pack('Gold Topper', 'PACK_TOPPERS_GOLD', ((85, 25), (80, 1))),
    CHASE32: Pack('Chase Pack 32', 'CPACK_CHASE_ANY', ((90, 9), (85, 1))),
    BATSKIN: Pack('Batskin Choice Pack', 'CPACK_BATSKINS', ((85, 1),), local_shop.BATSKIN_CHOICES,
                  description='Pick one of six Diamond bat skins.', tabs=(('Bat', 6),)),
    AUDIO: Pack('Audio Unlockables Choice', 'CPACK_AUDIO_UNLOCKABLES', ((85, 2), (80, 1)),
                choice_rounds=(local_shop.AUDIO_CALLS, local_shop.AUDIO_SOUNDS),
                description='Pick one home run call or no-doubt call, then one stadium sound.',
                tabs=(('Home Run Calls', 3), ('Stadium Sounds', 2))),
    NOW_LATER: Pack('Now & Later The Show Pack', 'PACK_THESHOW_25_LATER', SHOW_ODDS),
    BALLIN: Pack("Ballin' is a Habit Pack", 'PACK_BALLINHABIT', ((80, 1),)),
    HEADLINERS: Pack('Headliners', 'PACK_HEADLINERS_ANY', ((80, 1),)),
    LIVE88: Pack('Live Series 88+', 'PACK_LIVE_DIAMOND_88', ((88, 1),)),
    LIVE90: Pack('Live Series 90+', 'PACK_LIVE_DIAMOND_90', ((90, 1),)),
    CHASE_ANY: Pack('Chase Any', 'PACK_CHASE_ANY_125', ((85, 1),)),
    REWIND: Pack('XP Reward Path Rewind Choice Pack', 'CPACK_DIAMOND_FBLEGEND', choice_sizes=(20, 18)),
    FINEST: Pack('2026 Finest Choice (Packs 1-3)', 'CPACK_DIAMOND_PLAYER', choice_sizes=(3,)),
    ULTRA_FINEST: Pack('Ultra-or-Finest Choice', 'CPACK_RANDOM_ULTRA', choice_sizes=(2,)),
    BELTRAN_OFFER: Pack('All-Star Carlos Beltran', 'PACK_NOWLATER_CARLOS_BELTRAN',
                        reward_uuid='c7cebbe61badeb22540175ae682d8110'),
    LOMBARD_OFFER: Pack('Pipeline George Lombard Jr.', 'PACK_REDEEM_LOMBARDJR',
                        reward_uuid='6cf0039d077f7a54b124292dd4938566'),
    TURKEY: Pack('Turkey Bundle', 'PACK_THANKYOU', reward_uuid=local_shop.TURNER_UUID,
                 contents=local_shop.TURKEY_ITEMS,
                 description='Contains Milestone Trea Turner (99 OVR) plus the Happy Thanksgiving! bat skin, icon and banner.'),
    # Box picture: the recorded bundle box is not in the game files; the Thank You pack stands in.
    HOLIDAY: Pack('Holiday Bundle', 'PACK_THANKYOU', reward_uuid=local_shop.ACUNA_UUID,
                  contents=local_shop.HOLIDAY_ITEMS, description=local_shop.HOLIDAY_DESCRIPTION),
    TOPPS_BATS: Pack('2026 Topps Update Series Baseball Bat Skin Choice Pack', 'CPACK_BATSKINS_TOPPS_UPDATE',
                     choices=local_shop.TOPPS_CHOICES,
                     description='Pick one of three bat skins. No Sell.'),
    PIT_CITY: Pack('Pittsburgh Pirates 2026 Nike City Connect Pack', 'PACK_CITYCONNECT_PIT',
                   contents=local_shop.CITY_SETS['PIT'],
                   description='Pittsburgh uniform, bat skin, icon and banner.'),
    TEX_CITY: Pack('Texas Rangers 2026 Nike City Connect Pack', 'PACK_CITYCONNECT_TEX',
                   contents=local_shop.CITY_SETS['TEX'],
                   description='Texas uniform, bat skin, icon and banner.'),
    CITY_CHOICE: Pack('2026 Nike City Connect Choice Pack', 'CPACK_CITYCONNECT_26',
                      choice_rounds=local_shop.CITY_ROUNDS,
                      description='Pick a uniform, bat skin, icon and banner in four rounds. '
                                  'Choose from six teams each round. No Sell.'),
}
SHOP = {
    HOLIDAY: Product(PACKS[HOLIDAY].name, 0, ((HOLIDAY, 1),), (), limit=1, no_sell=True),
    TURKEY: Product(PACKS[TURKEY].name, 0, ((TURKEY, 1),), (), limit=1, no_sell=True),
    BELTRAN_OFFER: Product('Free Carlos Beltran Pack', 0, ((BELTRAN_OFFER, 1),), (), limit=1),
    TOPPS_BATS: Product(PACKS[TOPPS_BATS].name, 0, ((TOPPS_BATS, 1),), (), limit=1, no_sell=True),
    520050: Product('50 The Show Packs Bundle', 75000, ((SHOW_PACK, 50), (CHASE32, 1)), PACKS[CHASE32].odds,
                    texture='BOX50_THESHOW_SHOP',
                    description='50 The Show Packs and one Chase Pack 32 with an 85+ OVR player. '
                                'The Chase draw can yield Spooky Randy Johnson.'),
    SHOW_PACK: Product(PACKS[SHOW_PACK].name, 1500, ((SHOW_PACK, 1),), SHOW_ODDS),
    520010: Product('10 The Show Packs Bundle', 15000, ((SHOW_PACK, 10), (SILVER, 1)), PACKS[SILVER].odds,
                    texture='BOX10_THESHOW_SHOP',
                    description='10 The Show Packs and one guaranteed 75+ OVR player.'),
    520020: Product('20 The Show Packs Bundle', 30000, ((SHOW_PACK, 20), (GOLD, 1)), PACKS[GOLD].odds,
                    texture='BOX20_THESHOW_SHOP',
                    description='20 The Show Packs and one guaranteed 80+ OVR player.'),
    LOMBARD_OFFER: Product('Free Pipeline George Lombard Jr.', 0, ((LOMBARD_OFFER, 1),), (), limit=1),
    PIT_CITY: Product(PACKS[PIT_CITY].name, 0, ((PIT_CITY, 1),), (), limit=1, no_sell=True),
    TEX_CITY: Product(PACKS[TEX_CITY].name, 0, ((TEX_CITY, 1),), (), limit=1, no_sell=True),
    CITY_CHOICE: Product(PACKS[CITY_CHOICE].name, 0, ((CITY_CHOICE, 1),), (), limit=6, no_sell=True),
    BATSKIN: Product(PACKS[BATSKIN].name, 5000, ((BATSKIN, 1),), PACKS[BATSKIN].odds),
    AUDIO: Product('Audio Unlockables Choice Pack', 5000, ((AUDIO, 1),), PACKS[AUDIO].odds, limit=10),
}

# IDs and any presentation fields absent from the recorded entitlement are local.
# Type 2 is equipment, 3 sponsorship, and 7 unlockable.
ITEMS = {
    541001: ('DSP Bat Grip', 2, 2, 'COLLECT_EQUIPMENT_BATS', 25, 'RTTS'),
    541002: ('KB17 Pro-Fit Maple Bat', 2, 2, 'COLLECT_EQUIPMENT_BATS', 25, 'RTTS'),
    541003: ('Varo Arc Weight', 2, 2, 'RITUAL_VAROARCWEIGHT', 100, 'RTTS'),
    541004: ('Victus Sponsorship', 3, 2, 'BATSKIN_VICTUSPENCIL', 0, 'Franchise'),
    541006: ('Victus Pencil Bat Skin', 2, 4, 'BATSKIN_VICTUSPENCIL', 0, 'DD'),
    541007: ('Victus Warhawk Bat Skin', 2, 4, 'BATSKIN_VICTUSWARHAWK', 0, 'DD'),
    541008: ('Audio Unlockable 1', 7, 3, 'UNLOCKABLE_HOMERUN', 0, 'DD'),
    541009: ('Audio Unlockable 2', 7, 3, 'UNLOCKABLE_NODOUBT', 0, 'DD'),
    541010: ('Audio Unlockable 3', 7, 4, 'UNLOCKABLE_HOMERUN', 0, 'DD'),
    541011: ('The Lot Banner', 7, 0, '', 0, 'DD'),
    541012: ('Happy Baseball Icon', 7, 0, '', 0, 'DD'),
    541013: ('Topps Bat Skin', 2, 4, 'BATSKIN_TOPPS', 0, 'DD'),
    541014: ('Clock Ticking', 7, 0, 'UNLOCKABLE_STADIUMSOUNDS', 0, 'DD'),
    541015: ('Coach Celebrates Icon', 7, 0, '', 0, 'DD'),
    **local_shop.ITEMS,
}
ITEM_PRESENTATION = {
    **local_shop.PRESENTATION,
    541001: {'slot_type_id': 11, 'slot_type_name': 'Bat Grips'},
    541002: {'slot_type_id': 0, 'slot_type_name': 'Bat'},
    541003: {'slot_type_id': 13, 'slot_type_name': 'Ritual'},
    541006: {'slot_type_id': 0, 'slot_type_name': 'Bat'},
    541007: {'slot_type_id': 0, 'slot_type_name': 'Bat'},
    541008: {'sub_category_id': 10002},
    541009: {'sub_category_id': 10003},
    541010: {'sub_category_id': 10002},
    541011: {'sub_category_id': 10006, 'texture_name_sm': 'PROFILEBANNER_SANDLOT_SM'},
    541012: {'sub_category_id': 10005, 'texture_name_lg': 'ICON_BASEBALLEMOJI_HAPPY_LG'},
    541014: {'sub_category_id': 10001},
    541015: {'sub_category_id': 10005, 'texture_name_lg': 'ICON_COACH_CELEBRATORY_LG'},
}
WELCOME_ITEMS = (541001, 541002, 541003, 541004)
REWARD_CARDS = {
    68869: ('Hyun-Jin Ryu', 'WBC', 99, 'AS_WBC_FA_RYU_HYUNJIN'),
    68930: ('An-Ko Lin', 'WBC', 99, 'AS_WBC_FA_LIN_ANKO'),
    68543: ('Adam Ottavino', 'WBC', 99, 'AS_WBC_FA_OTTAVINO_ADAM'),
    69709: ('Bo-Gyeong Moon', 'WBC', 99, 'AS_WBC_FA_MOON_BOGYEONG'),
    68853: ('James Paxton', 'WBC', 99, 'AS_WBC_FA_PAXTON_JAMES'),
    68858: ('Hyun-Min Ahn', 'WBC', 99, 'AS_WBC_FA_AHN_HYUNMIN'),
    68896: ('Didi Gregorius', 'WBC', 99, 'AS_WBC_FA_GREGORIUS_DIDI'),
    542001: ('Aaron Judge', 'Call-Up', 80, 'AS_JUDGE_AARON_67099'),
    66490: ('Albert Pujols', 'All-Star', 81, 'AS_AS_LAA_PUJOLS_ALBERT'),
    542003: ('Felix Hernandez', 'Prospect', 82, 'AS_AW_SEA_HERNANDEZ_FELIX_66217'),
    542004: ('Troy Tulowitzki', 'All-Star', 83, 'AS_MS_COL_TULOWITZKI_TROY_66211'),
}
WALLET_ROUTES = frozenset(('universal_profile.view_currency', 'universal_profile.update_currency'))
PACK_LIST = frozenset(('inventory.view_packs', 'arena_tutorial.inventory.view_packs'))
PACK_OPEN = frozenset(('inventory.open_pack', 'arena_tutorial.inventory.open_pack'))
ROUTES = WALLET_ROUTES | PACK_LIST | PACK_OPEN | {
    'arena.enter', 'arena_inventory.pack_count',
    'inventory.view', 'inventory.check_for_rewards', 'inventory.draft_pack_open',
    'inventory.draft_pack_submit_picks', 'show_shop_product.view', 'show_shop_product.get_status',
    'show_shop_product.view_platform_products', 'show_shop_product.buy', 'show_shop_product.purchase_complete',
    'show_shop_product.redeem_all', 'show_shop_product.redeem',
    'dynamic_tiles.view', 'dynamic_tiles.view_mobile', 'dynamic_tiles.mark_viewed',
}


def rarity(rank):
    return bisect_right(RARITY_THRESHOLDS, rank)


def give_packs(state, product, count=1, *, no_sell=False):
    first = state.get('next_pack_id', 610001)
    owned = state.setdefault('packs', {})
    for identifier in range(first, first + count):
        owned[str(identifier)] = {'product': product, 'no_sell': no_sell}
    state['next_pack_id'] = first + count
    return str(first)


def give_item(state, item, *, no_sell=False):
    key = str(item)
    owned = state.setdefault('owned_items', {})
    owned[key] = owned.get(key, 0) + 1
    if no_sell:
        locked = state.setdefault('no_sell_items', {})
        locked[key] = locked.get(key, 0) + 1
    return owned[key]


def new_profile():
    state = dict(version=1, starting_stubs=STARTING_STUBS, welcome_claimed=False)
    give_packs(state, SHOW_PACK, 10)
    give_packs(state, DD_STARTER, no_sell=True)
    return state


def wallet(state):
    return (state.get('starting_stubs', 0) + state.get('cpu_progress', {}).get('stubs', 0)
            + state.get('solo_stubs', 0) + state.get('program_stubs', 0) - state.get('shop_spent', 0))


def sale_mark(no_sell):
    """An item's no_sell as the game's cards take it: the picture they lay over the corner, 0 the red "No Sell" and -1
    none. Its pages offer to sell only what has -1."""
    return 0 if no_sell else -1


def install_item(dd, item):
    """The install's own equipment or unlockable (dd_cosmetics.py) that an item is: itself, or for one that the shop
    numbers the one with its picture. None: it isn't one, or it is for another mode."""
    if item in dd_cosmetics.catalogue(dd.romfs):
        return item
    if item not in ITEMS or ITEMS[item][5] != 'DD':
        return None
    shown = ITEM_PRESENTATION.get(item, {})
    return dd_cosmetics.like(dd.romfs, ITEMS[item][3], shown.get('texture_name_lg'), shown.get('texture_name_sm'),
                             ITEMS[item][0])


def copies(dd, item):
    """How many of an item the player has."""
    state = dd.state or {}
    return int(item in dd.base_owned(state)) + state.get('owned_items', {}).get(str(item), 0)


def item_fields(dd, item):
    card = dd.cards.get(item)
    if card is None and item in local_shop.LOCAL_EDITION_ITEMS:
        card = dd.make_local_edition(local_shop.LOCAL_EDITION_ITEMS[item])
    if card is not None:
        fields = card.fields()
        if card.imported is not None and card.art is None:
            name = f'{card.first} {card.last}' if card.item in local_shop.LOCAL_EDITION_ITEMS else fields['name']
            fields.update(dd.reward_art_fields(name, fields['series'],
                                               fields['team_short_name'], item))
        return fields
    if item in REWARD_CARDS:
        name, series, rank, texture = REWARD_CARDS[item]
        if item < 100000:
            texture = f'{texture}_{item}'
        fields = dict(id=item, item_id=item, item_mlb_player_id=item, name=name, series=series, series_name=series,
                      uuid=f'00000000-0026-4000-8000-{item:012d}', rank=rank, rarity_id=rarity(rank),
                      type_id=0, actionshot_handle='ACTIONGENERIC', actionshot_id=item, border_style=0,
                      texture_name=texture,
                      quick_sell_value=0)
        if texture.startswith('AS_'):
            handle, _, art_id = texture.removeprefix('AS_').rpartition('_')
            if art_id.isdecimal():
                fields.update(actionshot_handle=handle, actionshot_id=int(art_id), border_style=4)
        fields.update(dd.reward_card_fields(item))
        return fields
    own = install_item(dd, item)
    if own is not None:
        return dict(dd_cosmetics.card(own, dd_cosmetics.catalogue(dd.romfs)[own]), id=item, item_id=item)
    # A number that only an older version gave out still shows as something.
    name, kind, grade, texture, value, mode = ITEMS.get(item, ('Item from an older version', 7, 0, '', 0, 'DD'))
    return dict(id=item, item_id=item, uuid=f'00000000-0026-4000-8000-{item:012d}', name=name, captained=-1,
                type_id=kind, rarity_id=grade, texture_name=texture, quick_sell_value=value, game_mode=mode,
                is_live_set=0,
                **ITEM_PRESENTATION.get(item, {}))


def pack_row(node, parent, identifier, definition, count=1):
    product = definition['product']
    pack = PACKS[product]
    if product == DD_STARTER:
        description = 'DD Starter Pack. One Gold Live Series starting pitcher. No Sell.'
    elif definition.get('card_item') in local_shop.LOCAL_EDITION_ITEMS:
        description = local_shop.LOCAL_EDITION_ITEMS[definition['card_item']].description
    else:
        description = pack_description(pack) or odds_text(pack.odds)
    row = node(parent, 'item', id=identifier, item_id=identifier, type_id=6 if pack.is_choice else 4,
               item_draft_pack_id=identifier if pack.is_choice else 0, quantity=count, rarity_id=4,
               name=pack.name, short_description=pack.name, texture_name=pack.texture, description=description,
               no_sell=sale_mark(definition['no_sell']), anim_index=0, odds_valid=int(bool(pack.odds)),
               **{ITEM_LABEL_FIELD: pack.name})
    node(row, 'item_exclusives')
    odds_rows(node, row, pack.odds)
    return row


# The Pack Odds page draws "85+" from a field only known by its hash, 0xf666421a; this name has that hash.
ODDS_RANK = 'min_ovr_pajf0d'


def odds_rows(node, parent, odds):
    """[product.odds[n]]: the shield of the rarity, "85+" and "1:50"."""
    from dd import rarity
    for rank, denominator in odds:
        node(parent, 'odds', rarity_id=rarity(rank), or_better_flag=1, ratio=f'1:{denominator}', item_text='',
             **{ODDS_RANK: rank})


def odds_text(odds, category='OVR'):
    return ', '.join(f'{rank}+ {category} 1:{denominator}' for rank, denominator in odds)


def profile_item(node, parent, fields, quantity, locked, **extra):
    fields = dict(fields, quantity=quantity, no_sell=sale_mark(locked), **extra)
    return node(parent, 'item', **fields)


def welcome(dd, response, node):
    purchases = node(response, 'purchases')
    state = deepcopy(dd.state) if dd.state is not None else new_profile()
    if state.get('welcome_claimed', True):
        return
    purchase = node(purchases, 'purchase', uuid=str(uuid4()), name='Launch Bundle - PlayStation',
                    item_type_id=6)
    items = node(purchase, 'items')
    for item in WELCOME_ITEMS:
        give_item(state, item, no_sell=True)
        profile_item(node, items, item_fields(dd, item), 1, True)
    # The welcome player is already owned as part of the starting lineup.
    profile_item(node, items, item_fields(dd, GURRIEL), 1, True)
    equipment = give_packs(state, EQUIPMENT, no_sell=True)
    pack_row(node, items, equipment, state['packs'][equipment])
    state['welcome_claimed'] = True
    dd.save(state)


def grouped_packs(state, rtts=False):
    groups = {}
    for identifier, pack in state.get('packs', {}).items():
        if (pack['product'] == EQUIPMENT) == rtts:
            groups.setdefault((pack['product'], pack['no_sell']), []).append((identifier, pack))
    return groups.values()


def has_legacy_pack(dd, state):
    return dd.has_team and 'starter_ids' not in state and not state.get('opened')


def pack_count(dd, node, response, state, tag):
    node(response, tag, num_packs=len(grouped_packs(state)) + int(has_legacy_pack(dd, state)))


def list_packs(dd, node, response, state, params):
    items = node(response, 'items')
    rtts = params.get('view_mode') == 'RTTS'
    for group in grouped_packs(state, rtts):
        identifier, pack = group[0]
        row = pack_row(node, items, identifier, pack, len(group))
        definition = PACKS[pack['product']]
        preview = (*definition.choices, *definition.contents,
                   *(item for options in definition.choice_rounds for item in options))
        if pack.get('card_item') in dd.cards:
            preview = (pack['card_item'], *preview)
        for item in preview:
            node(row.find('item_exclusives'), 'item_exclusive', **item_fields(dd, item),
                 no_sell=sale_mark(pack['no_sell']))
    if not rtts and has_legacy_pack(dd, state):
        legacy = node(items, 'item', id=LEGACY_STARTER, item_id=LEGACY_STARTER, type_id=4, quantity=1,
                      rarity_id=4, name='Starter Pack', texture_name='PACK_THESHOW', no_sell=sale_mark(True),
                      description='One Live Series player.', odds_valid=0, anim_index=0)
        node(legacy, 'item_exclusives')


def shop_reward_card(dd, pack):
    card = catalogue_card(dd, pack.reward_uuid)
    edition = local_shop.LOCAL_EDITIONS.get(pack.reward_uuid)
    if card is None and edition is not None:
        card = dd.make_local_edition(edition)
    return card


def catalogue_card(dd, uuid):
    return next((card for card in dd.cards.values()
                 if card.imported is not None and card.imported['uuid'] == uuid), None)


def purchase_usage(state, identifier, product):
    used = state.get('shop_purchase_counts', {}).get(str(identifier), 0)
    remaining = max(0, product.limit - used) if product.limit else 2147483647
    return used, remaining


def pack_description(pack):
    if pack.description:
        return pack.description
    if pack.reward_uuid:
        return f'One player card: {pack.name}.'
    return ''


def shelf(dd, node, response, state, params):
    offers = node(response, 'products')
    if params.get('filter', 'PACKS') != 'PACKS':
        return
    requested = int(params.get('filter_id', 0))
    for identifier, product in SHOP.items():
        if requested and identifier != requested:
            continue
        pack = PACKS[product.packs[0][0]]
        featured = shop_reward_card(dd, pack) if pack.reward_uuid else None
        if pack.reward_uuid and featured is None:
            continue
        description = product.description or pack_description(pack) or f'{pack.name}.'
        if featured is not None and featured.item in local_shop.LOCAL_EDITION_ITEMS:
            description = local_shop.LOCAL_EDITION_ITEMS[featured.item].description
        if product.odds:
            category = {BATSKIN: 'Equipment', AUDIO: 'Unlockable'}.get(identifier, 'OVR')
            description += f' Odds: {odds_text(product.odds, category)}.'
        used, remaining = purchase_usage(state, identifier, product)
        offer = node(offers, 'product', id=identifier, name=product.name,
                     texture_name=product.texture or pack.texture,
                     cost=product.cost, display_cost=product.cost, time_remaining=0,
                     description=description, odds_valid=int(bool(product.odds)), item_type_id=6 if pack.is_choice else 4,
                     quantity_remaining=remaining, purchase_limit=product.limit, purchase_limit_used=used,
                     purchase_limit_tab=int(bool(product.limit)))
        previews = node(offer, 'item_exclusives')
        if identifier == 520050:
            featured = catalogue_card(dd, local_shop.RANDY_UUID)
        if featured:
            fields = item_fields(dd, featured.item) if featured.item in dd.cards else featured.fields()
            node(previews, 'item_exclusive', **fields)
        item_previews = pack.contents
        if identifier == TOPPS_BATS:
            item_previews = pack.choices
        elif identifier == CITY_CHOICE:
            item_previews = pack.choice_rounds[0]
        for item in item_previews:
            node(previews, 'item_exclusive', **item_fields(dd, item), no_sell=sale_mark(product.no_sell))
        odds_rows(node, offer, product.odds)


def home_tiles(dd, node, response):
    from dd_progression import LEVELS
    from dd_rewards import reward_face

    tiles = node(response, 'dd')
    path = node(tiles, 'Tiles', **HOME_XP_PATH)
    for threshold, reward in [(threshold, reward) for threshold, rewards in LEVELS for reward in rewards
                              if reward.kind == 'catalogue'][-2:]:          # the path's last two players
        player = reward_face(dd, node, path, reward)
        node(path, 'sub_text', header=player.get('name'), description=f'{threshold:,} XP')
    for identifier in HOME_SHOP_OFFERS:
        product = SHOP[identifier]
        if not purchase_usage(dd.state or {}, identifier, product)[1]:
            continue
        pack_id = product.packs[0][0]
        pack = PACKS[pack_id]
        if pack.reward_uuid and shop_reward_card(dd, pack) is None:
            continue
        tile = node(tiles, 'Tiles', id=identifier, sub_box_type=1, main_title=product.name,
                    destination_index=HOME_SHOP_PACKS_DESTINATION)
        pack_row(node, tile, identifier, {'product': pack_id, 'no_sell': product.no_sell})
    node(tiles, 'Tiles', **HOME_STORYLINES)


def purchase(dd, node, response, route, params):
    state = deepcopy(dd.state) if dd.state is not None else new_profile()
    if route == 'show_shop_product.purchase_complete':
        receipt = params.get('purchase_uuid')
        item_type = state.get('purchases', {}).get(receipt)
        if item_type is None:
            raise DDRequestError('Unknown local purchase.')
    else:
        identifier = int(params.get('product_id', 0))
        product = SHOP.get(identifier)
        if product is None or int(params.get('quantity', 1)) != 1:
            raise DDRequestError('Select one local shop product.')
        used, remaining = purchase_usage(state, identifier, product)
        if not remaining:
            raise DDRequestError('This shop product has reached its purchase limit.')
        if wallet(state) < product.cost:
            raise DDRequestError('Not enough Stubs.')
        new_cards = {}
        for pack_id, count in product.packs:
            pack = PACKS[pack_id]
            if pack.reward_uuid:
                card = shop_reward_card(dd, pack)
                if card is None:
                    raise DDRequestError('The player card for this shop product is unavailable.')
                if card.item not in dd.cards:
                    new_cards[card.item] = card
                first = int(give_packs(state, pack_id, count, no_sell=product.no_sell))
                for item in range(first, first + count):
                    state['packs'][str(item)]['card_item'] = card.item
            else:
                give_packs(state, pack_id, count, no_sell=product.no_sell)
        if product.limit:
            state.setdefault('shop_purchase_counts', {})[str(identifier)] = used + 1
        state['shop_spent'] = state.get('shop_spent', 0) + product.cost
        receipt = str(uuid4())
        item_type = 6 if PACKS[product.packs[0][0]].is_choice else 4
        state.setdefault('purchases', {})[receipt] = item_type
        if new_cards:
            previous = dd.cards
            dd.cards = previous | new_cards
            try:
                dd.save(state)
            except BaseException:
                dd.cards = previous
                raise
        else:
            dd.save(state)
    node(response, 'purchase', uuid=receipt, item_type_id=item_type)


def draw_range(odds):
    scale = lcm(*(denominator for _, denominator in odds))
    roll = randbelow(scale)
    upper = 100
    for minimum, denominator in odds:
        if roll < scale // denominator:
            return minimum, upper
        upper = minimum
    return 0, upper


def eligible_player(dd, low, high, excluded=(), *, live_only=False):
    pool = [item for item in dd.imported_pack_items
            if item not in excluded and low <= dd.cards[item].rank < high
            and (not live_only or dd.cards[item].imported['series'] == 'Live')]
    if not pool:
        pool = [card.item for card in dd.local_cards.values()
                if card.team < 30 and low <= card.rank < high and card.item not in excluded]
    if not pool:
        raise DDRequestError('No local players in the requested rarity band.')
    return choice(pool)


def cpu_reward(dd, state, difficulty):
    roll = randbelow(10000)
    boundaries = (0, *RARITY_THRESHOLDS)
    for index, points in enumerate(CPU_ODDS[difficulty]):
        if roll < points:
            give_item(state, eligible_player(dd, boundaries[index], boundaries[index + 1]))
            return
        roll -= points
    raise AssertionError('CPU reward odds do not cover the full draw.')


def standard_draw(dd, product):
    if product == DD_STARTER:
        return [GOLD_STARTER]
    pack = PACKS[product]
    if not pack.odds or pack.is_choice:
        raise DDRequestError('This reward requires a choice catalogue.')
    low, high = draw_range(pack.odds)
    featured = None
    if product == SHOW_PACK and low == 85:
        featured, chance = catalogue_card(dd, local_shop.WITT_UUID), SHOW_WITT_DENOMINATOR
    elif product == CHASE32 and low == 90:
        featured, chance = catalogue_card(dd, local_shop.RANDY_UUID), CHASE_RANDY_DENOMINATOR
    if featured and randbelow(chance) == 0:
        player = featured.item
    else:
        excluded = (featured.item,) if featured else ()
        player = eligible_player(dd, low, high, excluded, live_only=product in (LIVE88, LIVE90))
    draws = [player]
    if product in (SHOW_PACK, NOW_LATER):
        for _ in range(3):
            draws.append(eligible_player(dd, 0, 75, draws))
    return draws


def assorted_item(dd):
    """The Show Pack's one item that isn't a player: any equipment or unlockable, by the pack's own odds of rarity, but
    no uniform without a picture in the game's files."""
    rarity = next((4 - n for n, (_, chance) in enumerate(SHOW_ODDS[:2]) if randbelow(chance) == 0), 2)
    pool = [item for item, fields in dd_cosmetics.catalogue(dd.romfs).items() if max(2, fields['rarity_id']) == rarity
            and (fields['texture_name'] or fields.get('sub_category_id') != dd_cosmetics.UNIFORM_SUB)]
    return choice(pool or local_shop.SHOW_ASSORTMENT)


def open_pack(dd, node, response, params):
    identifier = str(int(params.get('item_id', params.get('id', 0))))
    items = node(response, 'items')
    if identifier == str(LEGACY_STARTER) and dd.has_team and 'starter_ids' not in dd.state:
        if not dd.state.get('opened'):
            dd.save(dict(dd.state, opened=True))
        profile_item(node, items, item_fields(dd, dd.reward), 1, True, is_new=1)
        return

    state = deepcopy(dd.state) if dd.state is not None else {}
    receipt = state.get('opened_packs', {}).get(identifier)
    if receipt is None:
        pack = state.get('packs', {}).get(identifier)
        if pack is None:
            raise DDRequestError('This pack is unavailable.')
        product = pack['product']
        definition = PACKS[product]
        if definition.is_choice:
            # The native Open Packs screen reads this on <items> before issuing draft_pack_open.
            items.set('item_draft_pack_id', identifier)
            return
        locked = pack['no_sell'] or product == DD_STARTER
        receipt = []
        draws = list(definition.contents)
        if 'card_item' in pack:
            draws.insert(0, pack['card_item'])
        elif definition.reward_uuid:
            card = catalogue_card(dd, definition.reward_uuid)
            if card is None:
                raise DDRequestError('The player card for this pack is unavailable.')
            draws.insert(0, card.item)
        elif not draws:
            draws = standard_draw(dd, product)
        bonus_pack = product == SHOW_PACK and randbelow(SHOW_CHASE_DENOMINATOR) == 0
        if product == SHOW_PACK and not bonus_pack:
            draws.insert(0, assorted_item(dd))
        for item in draws:
            quantity = give_item(state, item, no_sell=locked) + int(dd.has_team and item in dd.base_owned(state))
            receipt.append(dict(item=item, quantity=quantity, no_sell=locked, is_new=int(quantity == 1)))
        if bonus_pack:
            bonus_id = give_packs(state, CHASE32, no_sell=locked)
            receipt.insert(0, dict(pack_id=bonus_id, product=CHASE32, no_sell=locked))
        del state['packs'][identifier]
        state.setdefault('opened_packs', {})[identifier] = receipt
        dd.save(state)
    for grant in receipt:
        if 'pack_id' in grant:
            pack_row(node, items, grant['pack_id'], grant)
        else:
            profile_item(node, items, item_fields(dd, grant['item']), grant['quantity'],
                         grant['no_sell'], is_new=grant['is_new'])


def offers(dd, definition):
    """A choice pack's rounds. One with `tabs` draws them from the install's own items, so that what is picked is there
    to equip; its choices stand in for them without the game's files."""
    rounds = definition.choice_rounds or (definition.choices,)
    pools = [[item for item, fields in dd_cosmetics.catalogue(dd.romfs).items() if dd_cosmetics.SPECIAL[tab](fields)]
             for tab, _ in definition.tabs]
    return [SystemRandom().sample(pools[n], definition.tabs[n][1]) if pools and len(pools[n]) >= definition.tabs[n][1]
            else list(options) for n, options in enumerate(rounds)]


def option_row(dd, node, parent, item, no_sell):
    """One card on offer. Its quantity is how many the player has: none reads "New"."""
    row = profile_item(node, parent, item_fields(dd, item), copies(dd, item), no_sell, pick_index=0)
    node(row, 'item_exclusives')
    return row


def choice_pack(dd, node, response, route, params):
    identifier = str(int(params.get('item_draft_pack_id', params.get('item_id', 0))))
    state = deepcopy(dd.state) if dd.state is not None else {}
    drafts = state.setdefault('choice_packs', {})
    draft = drafts.get(identifier)
    is_submit = route == 'inventory.draft_pack_submit_picks'
    if draft is None:
        pack = state.get('packs', {}).get(identifier)
        if not is_submit and pack is not None and PACKS[pack['product']].choice_sizes:
            raise DDRequestError('The recorded player pool for this reward is unavailable locally.')
        if is_submit or pack is None or not PACKS[pack['product']].is_choice:
            raise DDRequestError('Open an owned choice pack first.')
        draft = dict(rounds=offers(dd, PACKS[pack['product']]), selections=[], no_sell=pack['no_sell'])
        drafts[identifier] = draft
        dd.save(state)
    elif 'options' in draft:
        # Preserve the single round and rolled options saved by older versions.
        selections = []
        if draft['pick'] is not None:
            selections.append({'item': draft['pick'], 'quantity': draft['quantity']})
        draft = dict(rounds=[draft['options']], selections=selections, no_sell=draft['no_sell'])
        drafts[identifier] = draft

    selections = draft['selections']
    rounds = draft['rounds']
    if is_submit:
        pick = int(str(params.get('item_pick_ids', '0')).removesuffix(','))
        index = int(params.get('current_round', 0))
        if not 0 <= index < len(rounds) or index > len(selections) or pick not in rounds[index]:
            raise DDRequestError('Select one offered item for this round.')
        if index < len(selections):
            if pick != selections[index]['item']:
                raise DDRequestError('This choice round was already submitted.')
        else:
            quantity = give_item(state, pick, no_sell=draft['no_sell'])
            selections.append(dict(item=pick, quantity=quantity))
            if len(selections) == len(rounds):
                del state['packs'][identifier]
            dd.save(state)

    complete = len(selections) == len(rounds)
    section = node(response, 'draft', round_current=min(len(selections) + 1, len(rounds)),
                   round_total=len(rounds), picks_total=int(not complete))
    current = node(section, 'picks_current')
    previous = node(section, 'picks_previous')
    if not complete:
        for item in rounds[len(selections)]:
            option_row(dd, node, current, item, draft['no_sell'])
    for selection in selections:
        profile_item(node, previous, item_fields(dd, selection['item']), selection['quantity'],
                     draft['no_sell'], pick_index=1)


def reply(dd, node, response, route, params):
    state = dd.state if dd.state is not None else new_profile()
    if route in WALLET_ROUTES:
        stubs = wallet(state)
        earned = stubs + state.get('shop_spent', 0)
        node(response, 'wallet', currency=stubs, currency_earned=earned, currency_platform=0, currency_other=0,
             faction_tickets=0, client_currency_wallet_purchased=0, client_currency_wallet_earned=stubs,
             client_faction_tickets=0, stub_cap_reached=0)
    elif route in ('arena.enter', 'arena_inventory.pack_count'):
        pack_count(dd, node, response, state, 'inventory' if route == 'arena.enter' else 'packs')
    elif route in PACK_LIST:
        list_packs(dd, node, response, state, params)
    elif route in PACK_OPEN:
        open_pack(dd, node, response, params)
    elif route == 'inventory.view':
        items = node(response, 'items')
        owned = state.get('owned_items', {})
        locked = state.get('no_sell_items', {})
        inventory = dd.base_owned(state)
        for item in sorted(inventory | {int(item) for item in owned}):
            key = str(item)
            included = item in inventory
            profile_item(node, items, item_fields(dd, item), owned.get(key, 0) + int(included),
                         included or locked.get(key, 0) > 0)
    elif route == 'inventory.check_for_rewards':
        node(response, 'items')
    elif route in ('inventory.draft_pack_open', 'inventory.draft_pack_submit_picks'):
        choice_pack(dd, node, response, route, params)
    elif route == 'show_shop_product.view':
        shelf(dd, node, response, state, params)
    elif route == 'show_shop_product.view_platform_products':
        node(response, 'products')
        node(response, 'redeemables')
    elif route == 'show_shop_product.get_status':
        node(response, 'status', enabled=1)
        # The tag on the hub's Shop button (dd_TopNav), 0 SALE or 1 FREE: while a free offer is left.
        free = any(purchase_usage(state, number, product)[1] for number, product in SHOP.items() if not product.cost)
        node(response, 'products', free_or_sale=1, show_tag=int(free))
    elif route in ('show_shop_product.buy', 'show_shop_product.purchase_complete'):
        purchase(dd, node, response, route, params)
    elif route == 'show_shop_product.redeem_all':
        welcome(dd, response, node)
    elif route in ('dynamic_tiles.view', 'dynamic_tiles.view_mobile', 'dynamic_tiles.mark_viewed'):
        if route == 'dynamic_tiles.view_mobile':
            node(response, 'dd')
        else:
            # Marking tiles viewed also replaces the client's cached tile response.
            home_tiles(dd, node, response)
        node(response, 'general', new_tile_ids='')
    else:
        raise DDRequestError('Use the local welcome grant for onboarding items.')
