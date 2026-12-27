"""Small dump-backed roster and transactional local Diamond Dynasty profile."""

import json
import os
import re
import struct
import tempfile
import unicodedata
import uuid
import xml.etree.ElementTree as ET
from collections import defaultdict
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from card_import26 import CARD_ROOT, ITEMS_FILE, RARITIES
import dd_affinity
import dd_collections
import dd_conquest
import dd_daily
import dd_economy
import dd_exchanges
import dd_growth
import dd_handbook
import dd_hub
import dd_mini
import dd_moments_catalog
import dd_newcomers
import dd_packs
import dd_programs
import dd_progression
import dd_quest
import dd_rewards
import dd_showdown
import dd_storylines
import dd_wheel
from dd_economy import DDRequestError, GURRIEL, rarity
from dd_shop_local import LOCAL_EDITION_ITEMS, WBC_REWARDS

TEAM_ID = 10001
VIEW_COLLECTION_LIMIT = 500   # cards in one inventory.view_collection reply (Switch reply size limit)
# Fastball port: a publisher card's ui_anim_index (All-Star 99s, Finest, Pipeline, Ranked 1000...) makes the game
# play that card's animation, which needs art layers the website doesn't have: on the flat picture it shows a
# zoomed, shifted crop. Off unless dd-settings.json has "card_animations": true (ddbridge sets this).
CARD_ANIMATIONS = False
# Fastball port: a Diamond Dynasty player built from the reply's appearance and attribute text has no equipment;
# only the game's roster player has his own bat, gloves and shoes. The disc's Live cards are the roster players
# themselves, so they go out with use_online_db (game_fields). dd-settings.json "player_equipment": false turns it
# off (ddbridge). (D_PLAYER_ACC's accessories text is read only for league players, main+0x8e1298, not here.)
PLAYER_EQUIPMENT = [False]
LOCAL_ACCOUNT_ID = TEAM_ID     # login.ACCOUNT's id; the title knows the player's own club by it
# The steps of Diamond Dynasty's tutorial (main+0x8c5040). The title takes the player's step from every arena_team too,
# and as long as it isn't the last one, Open Packs knows the tutorial's packs alone: a choice pack hangs it.
TUTORIAL_STEPS = 5
POSITIONS = ('P', 'C', '1B', '2B', '3B', 'SS', 'LF', 'CF', 'RF', 'DH')
GROUPS = ('lineup', 'bench', 'starters', 'relief')
RATINGS = {
    'contact_left': 4, 'contact_right': 5, 'power_left': 6, 'power_right': 7,
    'batting_clutch': 8, 'bunting_ability': 9, 'drag_bunting_ability': 10,
    'plate_vision': 11, 'plate_discipline': 12, 'potential': 13,
    'hitting_durability': 14, 'fielding_durability': 14, 'speed': 15,
    'baserunning_ability': 16, 'baserunning_aggression': 17, 'arm_strength': 18,
    'arm_accuracy': 19, 'fielding_ability': 20, 'reaction_time': 21, 'blocking': 25,
    'stamina': 40, 'pitching_clutch': 41, 'hits_per_bf': 42, 'hr_per_bf': 44,
    'k_per_bf': 46, 'bb_per_bf': 47, 'pitch_control': 48, 'pitch_velocity': 54,
    'pitch_movement': 60,
}
APPEARANCE_NAMES = (
    'PACKED_U32', 'FACE_HAIR_STYLE', 'SKIN_U', 'SKIN_V', 'WEIGHT_ADJUST',
    'HEAD_SCALE', 'NECK_SCALE', 'SHOULDERS_SCALE', 'SLEEVES_SCALE', 'SPINE_SCALE',
    'COLLARBONE_SCALE', 'HIPS_SCALE', 'THIGHS_SCALE', 'GLUTES_SCALE', 'ARMS_SCALE',
    'BROW_COLOR_U', 'BROW_COLOR_V', 'FACIAL_H_COLOR_U', 'FACIAL_H_COLOR_V', 'HAIR_COLOR_U',
    'HAIR_COLOR_V', 'COLOR_CONTRAST', 'HAIR_ROUGHNESS', 'HEAD_SHAPE', 'HAIR_STYLE',
    'PIMPLES', 'MOLES', 'HC_STRAND_U', 'HC_STRAND_V', 'HC_STRAND_TYPE', 'HC_STRAND_SLIDER',
    'HC_STRAND_ALPHA', 'APPEAR_VALUES', 'CURR_SKIN_EFF', 'ACCESSORIES',
)
# Fastball port: each player's equipment (D_PLAYER_ACC: bat, batting gloves, wristbands, sleeves, shoes, socks...),
# by roster player id. The arena player loader (main+0x8df840) looks for a group named ACCESSORIES in
# appearance_names / player_appearances and reads it, as JSON, into the player's equipment with the equipment
# column list (main+0x99a1cc): see ACCESSORY_FIELDS. Bat, bat grip, glasses, fielding glove and shoes are not in
# that list, so those stay whatever the game's own player slot had.
# show26-pc leaves it out, so every Diamond Dynasty player wore default gear (no batting gloves, no Stance socks).
# For a pitcher (position 0) the game itself then clears some of it (main+0x8ccba4..0x8cce34).
ACCESSORIES = {}
DEFAULT_ACCESSORIES = bytes(86)
# Fastball port: the ACCESSORIES group is read by the game's equipment column list (built at main+0x985698, read
# with main+0x99a1cc), not by the D_PLAYER_ACC names: one JSON number per named gear field, each a bit field or
# byte of the 86-byte D_PLAYER_ACC row, plus AccessoryColor as a list of the 60 colour bytes. Every field is read,
# and one that is missing reads as 0, so all of them go out. (name, row offset, size of the word read, first bit,
# bits), from each column's own getter (main+0x99a770..0x99ad88).
ACCESSORY_FIELDS = (
    ('ArmBandNumbers', 0, 'I', 29, 2), ('LeftArmBandStyle', 0, 'I', 13, 2), ('RightArmBandStyle', 0, 'I', 15, 2),
    ('BaserunningWristGuard', 8, 'I', 14, 5), ('BaserunningWristGuardHands', 8, 'I', 26, 2),
    ('BatGripPattern', 0, 'Q', 50, 2), ('BatTapeStyle', 0, 'Q', 52, 2), ('BatTarAmount', 0, 'Q', 54, 2),
    ('BattingGloveHands', 0, 'Q', 38, 2), ('BattingGloves', 75, 'B', 0, 8), ('TurtleNeck', 0, 'Q', 8, 1),
    ('GloveFingerOut', 0, 'Q', 56, 1), ('CapBrimType', 0, 'Q', 57, 2), ('ChestProtector', 78, 'B', 0, 8),
    ('CatcherMask', 76, 'B', 0, 8), ('CatcherShinGuard', 77, 'B', 0, 8), ('ChinGuard', 8, 'I', 19, 2),
    ('CompSleeves', 79, 'B', 0, 8), ('CompSleeveLeft', 8, 'I', 0, 3), ('CompSleeveRight', 8, 'I', 3, 3),
    ('ElbowGuard', 80, 'B', 0, 8), ('FeatureEyeBlack', 8, 'I', 21, 3), ('GlassesOnCap', 0, 'Q', 61, 2),
    ('GlassesUse', 0, 'Q', 45, 2), ('GlovePattern', 0, 'I', 25, 2), ('GlovesInPocket', 0, 'I', 27, 2),
    ('GloveWebStyle', 0, 'Q', 42, 3), ('HelmetFlaps', 8, 'I', 7, 2), ('HelmetStyle', 8, 'I', 9, 3),
    ('HelmetTarAmount', 5, 'I', 0, 2), ('NecklaceType', 8, 'I', 12, 2), ('PantsType', 0, 'I', 1, 3),
    ('CompSleevesPattern', 11, 'B', 0, 2), ('ElbowGuardPattern', 0, 'I', 9, 2), ('ShinGuardPattern', 0, 'I', 5, 2),
    ('WristBracesPattern', 0, 'I', 11, 2), ('ShinGuard', 84, 'B', 0, 8), ('ShinGuardType', 6, 'I', 0, 2),
    ('LeftSleeveStyle', 0, 'Q', 34, 2), ('RightSleeveStyle', 0, 'Q', 36, 2), ('SockBrand', 0, 'Q', 63, 1),
    ('WristBandNumbers', 4, 'I', 0, 2), ('LeftWristBandStyle', 0, 'I', 17, 2), ('RightWristBandStyle', 0, 'I', 19, 2),
    ('WristBraces', 85, 'B', 0, 8), ('WristTapeLeft', 0, 'I', 21, 2), ('WristTapeRight', 0, 'I', 23, 2),
    ('BatGloveOnGloveHand', 8, 'I', 6, 1), ('KneeSavers', 0, 'Q', 47, 1), ('WristBraceLeft', 0, 'Q', 59, 1),
    ('WristBraceRight', 0, 'Q', 60, 1),
)


def accessories_json(row):
    """The ACCESSORIES group: the player's D_PLAYER_ACC row as the equipment column list's named fields (tests 44
    and 45 sent the D_PLAYER_ACC column names, which match none of them, so every field read as 0: no gear)."""
    row = bytes(row).ljust(96, b'\0')
    fields = {}
    for name, offset, size, first, bits in ACCESSORY_FIELDS:
        word = struct.unpack_from('<' + size, row, offset)[0]
        fields[name] = (word >> first) & ((1 << bits) - 1)
    fields['AccessoryColor'] = list(row[14:74])
    return json.dumps(fields, separators=(',', ':'))


DIVISIONS = ('AL East', 'AL Central', 'AL West', 'NL East', 'NL Central', 'NL West')
NATIVE_ATTRIBUTES = (
    'BAT_PRC_FLY_GB', 'BAT_PRC_L_FIELD', 'BAT_PRC_R_FIELD', 'RANK', 'CONTACT_LEFT',
    'CONTACT_RIGHT', 'POWER_LEFT', 'POWER_RIGHT', 'BATTING_CLUTCH', 'BUNTING_ABILITY',
    'DRG_BUNTING_ABLT', 'PLATE_VISION', 'PLATE_DISCIPLINE', 'POTENTIAL', 'DURABILITY',
    'SPEED', 'BASE_STEALING', 'BASERUNNING_AGG', 'ARM_STRENGTH', 'ARM_ACCURACY',
    'FIELDING_ABILITY', 'REACTION_TIME', 'REACTION_RIGHT', 'REACTION_FORWARD',
    'REACTION_BACK', 'BLOCKING', 'POP_TIME', 'WAR_MOD_RANK', 'hit_zones', 'STAMINA',
    'PITCHING_CLUTCH', 'HITS_PER_BF', 'HITS_PER_BF_RGHT', 'HR_PER_BF',
    'K_PER_BF_LEFT', 'K_PER_BF_RIGHT', 'BB_PER_BF',
    *(f'{name}_{i}' for name in ('CCONTROL', 'VELOCITY', 'PITCH_MOVEMENT',
                                 'PITCH_USAGE', 'PITCH_TYPE') for i in range(6)),
)
PITCH_TYPES = {
    name: index for index, name in enumerate((
        '4-Seam Fastball', 'Sinker', 'Curveball', 'Slider', 'Slurve', 'Splitter',
        'Changeup', 'Knuckle', '2-Seam Fastball', 'Cutter', 'Circle Change',
        'Palmball', 'Forkball', 'Knuckle-curve', 'Screwball', '12-6 Curve',
        'Sweeping Curve', 'Sweeper', 'Vulcan Change',
    ))
}
# A hitter's `role`. The squad editor compares two cards as pitchers when it is above -1 (FRONTEND.NSW); elsewhere the
# game keeps three bits of it, so -1 is the 7 its rosters hold.
HITTER_ROLE = -1
# The game's quirk bits in order (its own field list, main+0x1808a00), under theshow.com's names as name_key has them.
QUIRKS = ('homebody', 'roadwarrior', 'firstpitchhitter', 'deadred', 'breakingballhitter', 'unfazed', 'fighter',
          'pickoffartist', 'rallymonkey', 'stopper', 'badballhitter', 'situationalhitter', 'pinchhitter',
          'dayplayer', 'nightplayer', 'outlieri', 'outlierii', 'breakoutlier', 'tablesetter')
TEAM_ALIASES = {'ARI': 'AZ', 'OAK': 'ATH', 'WAS': 'WSH'}
PITCH_POSITIONS = ('SP', 'RP', 'CP')


@dataclass(frozen=True)
class Card:
    player_id: int
    team: int
    first: str
    last: str
    position: int
    attributes: bytes
    looks: bytes
    profile: bytes
    imported: dict | None = None
    art: tuple[str, int, int] | None = None
    growth: dd_growth.Growth | None = None        # Parallels, Mods and Captain boosts

    @property
    def item(self):
        if self.imported is not None:
            return 0x40000000 | (int(self.imported['uuid'][:8], 16) & 0x3fffffff)
        return self.player_id + 100000

    @property
    def rank(self):
        return self.attributes[3]

    @property
    def starter(self):
        if self.imported is not None:
            return self.imported['display_position'] == 'SP'
        return self.position == 0 and self.attributes[40] >= 60

    @property
    def birthplace(self):
        """The roster's number of the place he was born in: 0 to 50 are the American states and Washington."""
        return struct.unpack_from('<I', self.profile, 24)[0] >> 14 & 127

    def fields(self):
        ratings = {name: self.attributes[index] for name, index in RATINGS.items()}
        fields = dict(ratings, **dd_affinity.club_fields(self.team),
                    id=self.item, item_id=self.item, item_mlb_player_id=self.item,
                    uuid=str(uuid.uuid5(uuid.NAMESPACE_URL, f'PPSA30630/LE90/{self.player_id}')),
                    roster_player_id=self.player_id, rarity_id=rarity(self.rank),
                    rank=self.rank, original_rank=self.rank, new_rank=self.rank,
                    first_name=self.first, last_name=self.last, name=f'{self.first} {self.last}',
                    display_position=POSITIONS[self.position] if self.position else 'SP' if self.starter else 'RP',
                    position=self.position, role=int(not self.starter) if self.position == 0 else HITTER_ROLE,
                    series='Live', series_name='Live Series', series_year=2026, type_id=0,
                    quantity=1, actionshot_handle='ACTIONGENERIC', actionshot_id=self.item,
                    is_live_set=1, quick_sell_value=dd_growth.price(self.rank, self.imported is None
                                                                    or self.imported['series'] == 'Live'),
                    # The menus draw a Parallel's frame when has_seq is 1. For captained 0 means that a captain raises
                    # him (My Squad's script, and the arrow on the card), and -1 that none does.
                    has_seq=0, seq_level=0, captained=-1, **self.hands())
        if self.imported is not None:
            source = self.imported
            fields.update({name: source[name] for name in RATINGS if name in source})
            fields.update(uuid=source['uuid'], name=source['name'], rarity_id=RARITIES.index(source['rarity']),
                          display_position=source['display_position'], series=source['series'],
                          series_name=source['series'], series_id=source['series_id'],
                          series_year=source.get('series_year') or 2026,
                          series_texture_name=source.get('series_texture_name') or '',
                          set_name=source.get('set_name') or '', is_live_set=int(source['series'] == 'Live'),
                          team=source['team'], team_short_name=source['team_short_name'],
                          display_secondary_positions=', '.join(source.get('secondary_positions', ())),
                          ui_anim_index=(source.get('ui_anim_index') or 0) if CARD_ANIMATIONS else 0)
        # Fastball port: the theshow.com card fields the squad compare panel reads (hitter or pitcher layout,
        # split H/9 and K/9, the four reaction times, stealing, pop time), as the site gives them; for disc cards
        # from the single ratings.
        source = self.imported or {}
        base_stealing = source.get('base_stealing', fields['baserunning_aggression'])
        fields.update(
            is_hitter=int(source['is_hitter']) if 'is_hitter' in source else int(self.position > 0),
            hits_per_bf_left=source.get('hits_per_bf_left', fields['hits_per_bf']),
            hits_per_bf_right=source.get('hits_per_bf_right', fields['hits_per_bf']),
            k_per_bf_left=source.get('k_per_bf_left', fields['k_per_bf']),
            k_per_bf_right=source.get('k_per_bf_right', fields['k_per_bf']),
            reaction_time_left=source.get('reaction_left', fields['reaction_time']),
            reaction_time_right=source.get('reaction_right', fields['reaction_time']),
            reaction_time_forward=source.get('reaction_forward', fields['reaction_time']),
            reaction_time_back=source.get('reaction_back', fields['reaction_time']),
            base_stealing=base_stealing, stealing=base_stealing, pop_time=source.get('pop_time') or 0)
        if self.art is not None:
            handle, identifier, border = self.art
            fields.update(actionshot_handle=handle, actionshot_id=identifier, border_style=border)
        if self.growth is not None:
            self.growth.fields(fields)
        return fields

    def hands(self):
        """How he bats and throws, in the letters that the menus print on a card."""
        source = self.imported or {}
        body, = struct.unpack_from('<I', self.profile)
        team, = struct.unpack_from('<I', self.profile, 28)
        return dict(bat_hand=source.get('bat_hand') or 'RLSR'[body >> 23 & 3],
                    throw_hand=source.get('throw_hand') or 'RLRR'[team >> 30 & 3])

    def lineup_text(self, slot):
        label = POSITIONS[slot] if slot else ('SP' if self.starter else 'RP')
        if not slot and self.imported is not None:
            label = self.imported['display_position']
        return dict(display_new_position=label)

    def gear(self):
        """The D_PLAYER_ACC row. A card that isn't a roster player may bring its own, as hex, in `imported`."""
        own = (self.imported or {}).get('gear')
        try:
            own = bytes.fromhex(own) if own else b''
        except (TypeError, ValueError):
            own = b''
        return own if len(own) == len(DEFAULT_ACCESSORIES) else ACCESSORIES.get(self.player_id, DEFAULT_ACCESSORIES)

    def game_fields(self):
        ratings = attribute_text(self.growth.attributes(self.attributes) if self.growth else self.attributes)
        looks = (struct.unpack_from('<3I', self.looks), self.looks[12:16],
                 *((value,) for value in self.looks[16:46]), self.looks[46:240], self.looks[240:])
        gear = accessories_json(self.gear())
        join = lambda groups: '|'.join(','.join(map(str, group)) for group in groups)
        extra = {'player_attributes_orig': attribute_text(self.attributes)} if self.growth else {}
        if PLAYER_EQUIPMENT[0] and self.imported is None:
            # The disc's own Live card is the roster player himself: use_online_db makes the game take him from its
            # roster (main+0x8cce40), with his own bat, gloves and shoes, instead of building him from the
            # appearance and attribute text, which has no equipment (main+0x8dfad4).
            extra['use_online_db'] = 1
        fields = self.fields()
        return dict(fields, ovr=fields['rank'], is_active='true', player_attributes=ratings,
                    player_appearances=join(looks) + '|' + gear, player_stats='255', **extra, **self.biography())

    def game_marks(self, captain):
        """The marks on a card during a game, which the announcers go by, too. The game's own reader takes "true" for
        yes, not 1. For a has_augment that is missing it takes what lies on the stack, and every card glows as if he
        were Supercharged (main+0x8ddd70)."""
        marks = {'has_augment': False, 'is_live_set': self.fields()['is_live_set'], 'captain': captain,
                 'captained': self.growth is not None and self.growth.captained}
        marks = {name: str(bool(value)).lower() for name, value in marks.items()}
        if self.growth is not None and self.growth.level:
            marks.update(my_seq_order=1, total_seq=1)       # "1/1" on the frame, see Growth.fields()
        if self.art is not None and self.art[1] != self.item:
            # A disc Live card borrows the picture of the site's Live card. The game looks for one with this card's
            # number, finds none, and shows the player's standard photo. That one needs the frame which the game draws.
            marks['border_style'] = 0
        return marks

    def secondary(self, pos):
        """Fastball port: whether the card lists POSITIONS[pos] (C .. RF) as a secondary position."""
        if not 1 <= pos <= 8 or pos == self.position:
            return False
        name = POSITIONS[pos]
        if self.imported is not None:
            return name in self.imported.get('secondary_positions', ())
        uniform = struct.unpack_from('<QQQII', self.profile)[2]
        return bool(uniform & (1 << (21 + pos - 1)))

    def secondary_flags(self):
        """Fastball port: the secondary_pos_* flags biography() gives, alone, for the cards of the position
        screen (without them every card on its Secondary tab showed as Out Of Position)."""
        return {key: value for key, value in self.biography().items() if key.startswith('secondary_pos_')}

    def quirks(self):
        """1 or 0 for each of QUIRKS: the card's own from theshow.com, or else the roster player's (D_QUIRKS)."""
        named = (self.imported or {}).get('quirks')
        if named is None:
            bits, = struct.unpack_from('<I', self.profile, 225)
            return [bits >> index & 1 for index in range(len(QUIRKS))]
        named = {name_key(name) for name in named}
        return [int(name in named) for name in QUIRKS]

    def biography(self):
        body, tenure, uniform, _, team = struct.unpack_from('<QQQII', self.profile)
        first_id, last_id = struct.unpack_from('<HH', self.profile, 34)
        batting_style, home_run_celeb, pitching_style, home_run_left, home_run_right = (
            struct.unpack_from('<HHHBB', self.profile, 140))
        # The in-game reader requires the full field set before it writes the primary position.
        fields = dict(first_name_id=first_id, last_name_id=last_id, age=(body >> 16) & 127,
                      height=(body >> 9) & 127, weight=body & 511, bat_hand=(body >> 23) & 3,
                      throw_hand=team >> 30, ethnicity=(body >> 25) & 7,
                      jersey_number=uniform & 127, original_jersey_number=(uniform >> 7) & 127,
                      player_icon=(tenure >> 37) & 31, has_actionshot='false',
                      birthplace=self.birthplace, anim_follow_through=(tenure >> 13) & 15,
                      anim_batting_style=batting_style, anim_home_run_celeb=home_run_celeb,
                      anim_pitching_style=pitching_style, anim_homerun_left=home_run_left,
                      anim_homerun_right=home_run_right, years_pro=(tenure >> 26) & 63,
                      mlb_service_years=(body >> 42) & 63, mlb_service_days=self.profile[77],
                      i_am_legend='false',
                      # D_PLYR_FLAGS. Bit 2 marks a face built from the sliders (no face scan). The game clears it
                      # when this is missing (main+0x8dd1cc) and shows the placeholder head. It sets bit 1 itself.
                      player_flags=struct.unpack_from('<I', self.profile, 201)[0] | 2,
                      quirks=','.join(map(str, self.quirks())))
        for index, name in enumerate(('walkup', 'take_pitch_strike', 'practice_swing',
                                      'stride', 'take_pitch', 'miss')):
            fields[f'anim_{name}'] = (uniform >> (32 + 4 * index)) & 15
        for first_bit, names in ((21, POSITIONS[1:9]), (56, PITCH_POSITIONS)):
            for index, name in enumerate(names):
                enabled = (name in self.imported.get('secondary_positions', ()) if self.imported is not None
                           else uniform & (1 << (first_bit + index)))
                fields[f'secondary_pos_{name.lower()}'] = 'true' if enabled else 'false'
        return fields


def table(data, offset, name, width, expected=None):
    actual, count = struct.unpack_from('<16sI', data, offset)
    if actual.rstrip(b'\0') != name or (expected is not None and count != expected):
        raise ValueError(f'unexpected LE90 table {name!r}')
    start = offset + 20
    end = start + count * width
    if end > len(data):
        raise ValueError(f'truncated LE90 table {name!r}')
    return start, end, count


def load_players(source, *, include_non_mlb=False):
    data = (source / 'PLAYERS_LIVE.BIN').read_bytes()
    marker = 8 + struct.unpack_from('<I', data, 4)[0]
    if data[:4] != b'LE90' or data[8:14] != b'[DESC]' or data[marker:marker + 6] != b'[DATA]':
        raise ValueError('expected LE90 player data')
    profile, tail, count = table(data, marker + 6, b'PLR_PROFS', 261)
    acc, tail, _ = table(data, tail, b'D_PLAYER_ACC', 86, count)
    looks, tail, _ = table(data, tail, b'D_PLAYER_APP', 241, count)
    attrs, tail, _ = table(data, tail, b'PLR_ATT', 78, count)
    table(data, tail, b'D_COACH_PROF', 0)
    players = {}
    for index in range(count):
        raw = data[profile + index * 261:profile + (index + 1) * 261]
        player_id = struct.unpack_from('<H', raw, 32)[0]
        team = struct.unpack_from('<I', raw, 28)[0] & 511
        position = raw[88]
        first, last = (raw[offset:offset + 16].split(b'\0', 1)[0].decode('latin-1').strip()
                       for offset in (38, 54))
        if 0 < player_id < 65535:
            ACCESSORIES.setdefault(player_id, data[acc + index * 86:acc + (index + 1) * 86])
        if (0 < player_id < 65535 and (include_non_mlb or team < 30 or player_id + 100000 == GURRIEL)
                and position < 10 and first and last):
            card = Card(player_id, team, first, last, position,
                        data[attrs + index * 78:attrs + (index + 1) * 78],
                        data[looks + index * 241:looks + (index + 1) * 241], raw)
            players.setdefault(card.item, card)
    return players


def name_key(name):
    return ''.join(char for char in unicodedata.normalize('NFKD', name.casefold()) if char.isalnum())


def name_without_initials_or_suffix(name):
    return name_key(' '.join(part for index, part in enumerate(name.split())
                             if index == 0 or (len(name_key(part)) > 1
                                               and name_key(part) not in ('jr', 'sr', 'ii', 'iii', 'iv'))))


def choose_roster_card(source, candidates, team):
    if not candidates:
        return None, 'no LE90 name match'
    position = source['display_position']
    height = re.fullmatch(r"(\d+)'(\d+)\"", str(source.get('height')))
    inches = 12 * int(height[1]) + int(height[2]) if height else None
    plausible = [(card, card.biography()) for card in candidates]
    plausible = [(card, bio) for card, bio in plausible
                 if inches is None or abs(inches - bio['height']) <= 3]
    if not plausible:
        return None, 'conflicting LE90 height'
    if len(candidates) == 1:
        return plausible[0][0], None

    weight = str(source.get('weight') or '').partition(' ')[0]
    weight = int(weight) if weight.isdecimal() else None
    age = source.get('age')
    scored = []
    for card, bio in plausible:
        if any(source.get(hand) in ('R', 'L', 'S') and source[hand] != native for hand, native in card.hands().items()):
            continue
        score = (4 if card.team == team and team != 511 else 0)
        score += 3 if card.lineup_text(card.position)['display_new_position'] == position else 0
        score += 3 if inches == bio['height'] else 0
        score += 2 if weight is not None and abs(weight - bio['weight']) <= 5 else 0
        score += 1 if str(source.get('jersey_number')) == str(bio['jersey_number']) else 0
        age_distance = abs(age - bio['age']) if type(age) is int else 0
        scored.append(((score, -age_distance), card))
    if not scored:
        return None, 'conflicting LE90 handedness'
    best = max(score for score, _ in scored)
    winners = [card for score, card in scored if score == best]
    if len({(card.birthplace, card.biography()['height']) for card in winners}) == 1:
        return max(winners, key=lambda card: card.rank), None       # one man, whom the roster has in several years
    return None, 'ambiguous LE90 name'


def attribute_text(a):
    zones = ','.join(map(str, struct.unpack_from('<3I', a, 28)))
    return '|'.join(map(str, (a[3], *a[:28], zones, *a[40:], max(0, 100 - a[1] - a[2]))))


def imported_attributes(card, source):
    attributes = bytearray(card.attributes if card is not None else bytes(78))
    attributes[3] = source['ovr']
    ratings = RATINGS | {
        'base_stealing': 16, 'reaction_left': 21, 'reaction_right': 22,
        'reaction_forward': 23, 'reaction_back': 24, 'pop_time': 26,
        'hits_per_bf_left': 42, 'hits_per_bf_right': 43, 'k_per_bf_left': 45, 'k_per_bf_right': 46,
    }
    for field, index in ratings.items():
        if field in source:
            attributes[index] = source[field]
    if 'hitting_durability' in source:
        attributes[14] = source['hitting_durability']
    pitches = source.get('pitches')
    if isinstance(pitches, dict) and isinstance(pitches.get('pitches'), list):
        repertoire = pitches['pitches']
        if (0 < len(repertoire) <= 6 and all(isinstance(pitch, dict) and pitch.get('name') in PITCH_TYPES and
                all(type(pitch.get(key)) is int and 0 <= pitch[key] <= 255
                    for key in ('control', 'velocity', 'movement', 'usage')) for pitch in repertoire)):
            spare = min(99, source.get('bb_per_bf', 0))         # his control on the cards that come without one
            for offset, key in ((48, 'control'), (54, 'velocity'), (60, 'movement'), (66, 'usage')):
                values = [pitch[key] or spare * (key == 'control') for pitch in repertoire]
                attributes[offset:offset + 6] = bytes(values + [0] * (6 - len(repertoire)))
            attributes[72:78] = bytes([PITCH_TYPES[pitch['name']] for pitch in repertoire] + [255] * (6 - len(repertoire)))
    return bytes(attributes)


def map_imported_cards(source, records):
    by_name, by_alias = defaultdict(list), defaultdict(list)
    players = load_players(source, include_non_mlb=True)
    for card in players.values():
        name = f'{card.first} {card.last}'
        by_name[name_key(name)].append(card)
        by_alias[name_without_initials_or_suffix(name)].append(card)
    clubs = {club['abbreviation']: team for team, club in load_club_metadata(source).items()}
    imported, missed = {}, {}
    for record in records:
        name = record['name']
        candidates = by_name.get(name_key(name)) or by_alias.get(name_without_initials_or_suffix(name), [])
        abbreviation = record['team_short_name']
        team = clubs.get(TEAM_ALIASES.get(abbreviation, abbreviation), 511)
        native, reason = choose_roster_card(record, candidates, team)
        if native is None:
            missed[record['uuid']] = reason
            continue
        position = record['display_position']
        card = replace(native, team=team, position=0 if position in PITCH_POSITIONS else POSITIONS.index(position),
                       attributes=imported_attributes(native, record), imported=record)
        if card.item in imported:
            raise ValueError(f'local card ID collision for {name}: {record["uuid"]}')
        imported[card.item] = card
    # Fastball port: those of people that the roster doesn't have play too.
    imported.update(dd_newcomers.cards([record for record in records if record['uuid'] in missed], imported,
                                       tuple(players.values()), clubs, Path(source).resolve().parents[1]))
    return imported, missed


def load_card_records(path=CARD_ROOT / ITEMS_FILE):
    try:
        return json.loads(Path(path).read_bytes())
    except FileNotFoundError:
        return []


def load_catalogue(source, *, players=None, imported_path=CARD_ROOT / ITEMS_FILE, records=None):
    cards, squad, reward = starter_catalogue((load_players(source) if players is None else players).values())
    records = load_card_records(imported_path) if records is None else records
    if not records:
        return cards, squad, reward
    imported, _ = map_imported_cards(source, records)
    return cards | imported, squad, reward


def starter_catalogue(players, club=None):
    players = tuple(players)
    if club is not None:
        return club_catalogue((card for card in players if card.team < 30), club)
    cards = {card.item: card for card in players}
    gurriel = cards[GURRIEL]
    cards[GURRIEL] = replace(gurriel, attributes=gurriel.attributes[:3] + bytes((75,)) + gurriel.attributes[4:])
    selected = {GURRIEL}
    candidates = [card for card in cards.values() if card.item != GURRIEL and 59 <= card.rank < 75]

    def take(target, predicate):
        card = min((card for card in candidates if card.item not in selected and predicate(card)),
                   key=lambda card: (abs(card.rank - target), card.rank, card.player_id))
        selected.add(card.item)
        return card.item

    lineup = [[GURRIEL if position == 6 else take(68, lambda card: card.position == position), position]
              for position in range(1, 9)]
    lineup.append([take(68, lambda card: card.position > 0), 9])
    bench = [take(rank, lambda card: card.position > 0) for rank in (61, 63, 65, 67)]
    starters = [take(rank, lambda card: card.starter) for rank in (64, 65, 67, 68, 69)]
    relief = [take(rank, lambda card: card.position == 0 and not card.starter)
              for rank in (64, 65, 66, 67, 68, 68, 69, 70)]
    legacy_reward = max((card for card in players if card.position == 1),
                        key=lambda card: (card.rank, -card.player_id)).item
    return cards, dict(lineup=lineup, bench=bench, starters=starters, relief=relief), legacy_reward


def club_catalogue(players, club=None):
    pool = sorted(players, key=lambda card: (club is not None and card.team != club, -card.rank, card.player_id))
    reward = next(card for card in pool if card.position == 1) if club is None else None
    picked = {reward.item: reward} if reward else {}

    def eligible(card):
        return club is not None or card.rank <= 85

    def take(predicate, count):
        fits = [card for card in pool if card.item not in picked and eligible(card) and predicate(card)]
        if len(fits) < count:
            raise ValueError('LE90 catalogue lacks enough players for the starter squad')
        choices = fits[:count]
        picked.update((card.item, card) for card in choices)
        return [card.item for card in choices]

    lineup = [[take(lambda card: card.position == position, 1)[0], position]
              for position in range(1, 9)]
    lineup.append([take(lambda card: card.position > 0, 1)[0], 9])
    bench = take(lambda card: card.position > 0, 4)
    starters = take(lambda card: card.starter, 5)
    relief = take(lambda card: card.position == 0 and not card.starter, 8)
    return picked, dict(lineup=lineup, bench=bench, starters=starters, relief=relief), reward.item if reward else None


def load_club_metadata(source):
    data = (source / 'ROSTERS_LIVE.BIN').read_bytes()
    marker = 8 + struct.unpack_from('<I', data, 4)[0]
    if data[:4] != b'LE90' or data[8:14] != b'[DESC]' or data[marker:marker + 6] != b'[DATA]':
        raise ValueError('expected LE90 club data')
    begin, _, count = table(data, marker + 6, b'D_TEAM_PROF', 96)
    if count < 30:
        raise ValueError('missing MLB clubs in LE90')
    clubs = {}
    for index in range(30):
        row = data[begin + 96 * index:begin + 96 * (index + 1)]
        team_id = struct.unpack_from('<I', row, 47)[0]
        if team_id != index or row[46] >= len(DIVISIONS):
            raise ValueError('unexpected LE90 MLB club ordering')
        location, name, abbreviation = (part.split(b'\0', 1)[0].decode('latin-1')
                                        for part in (row[:20], row[20:40], row[40:45]))
        clubs[index] = dict(id=index, name=name, location=location, abbreviation=abbreviation,
                            division=DIVISIONS[row[46]])
    return clubs


def load_clubs(source, players):
    clubs = {}
    for index, metadata in load_club_metadata(source).items():
        cards, squad, _ = starter_catalogue(players.values(), club=index)
        clubs[index] = metadata, cards, squad
    return clubs


def node(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {key: str(value) for key, value in attrs.items()})


def ids(squad):
    return [row[0] for row in squad['lineup']] + [item for group in GROUPS[1:] for item in squad[group]]


def read_unlock_setting(path):
    """Read the Show 23 profile flag once at the start of Play."""
    if path is None:
        return False
    try:
        with path.open('rb') as file:
            raw = file.read(4097)
        if len(raw) > 4096:
            return False
        setting = json.loads(raw.decode('utf-8'), object_pairs_hook=tuple)
    except (OSError, ValueError, RecursionError):
        return False
    return (isinstance(setting, tuple) and len(setting) == 1
            and setting[0][0] == 'unlock_all_cards' and setting[0][1] is True)


class DiamondDynasty:
    def __init__(self, path, catalogue, clubs=None, *, unlock_setting=None, unlock_all_cards=None, read_only=False):
        self.path = path
        self.read_only = read_only
        self.cards, self.initial, self.reward = catalogue
        self.reward_catalogue = defaultdict(list)
        self.reward_roster = defaultdict(list)
        self.reward_art = {}
        self.mounted_reward_art = None
        self.unlock_all_cards = (read_unlock_setting(unlock_setting) if unlock_all_cards is None
                                 else unlock_all_cards)
        self.unlocked_squad = None
        self.local_cards = {item: card for item, card in self.cards.items() if card.imported is None}
        self.imported_pack_items = tuple(card.item for card in self.cards.values() if card.imported is not None
                                         and 'THE SHOW PACK' in (card.imported.get('locations') or ()))
        self.clubs = clubs or {}
        self.looks = {}         # the player's icon and banner for the Post Game Summary (ddbridge.route)
        self.romfs = None       # the install's game files (ddbridge.init): its equipment and unlockables
        # For the page after a game (dd_progression.begin_game): what the player had as the last one began, who paid
        # what since, XP that a bad half-inning still takes off, all XP that the game told, the game that was reported,
        # and whether its page was just shown.
        self.before_game, self.paid_by, self.owed_xp, self.game_xp = None, {}, 0, 0
        self.last_game, self.page_shown = None, False
        self.programs_asked = False         # View Squad on a program's page: its next view of the squad names programs
        self.state = None
        if path.exists():
            self.state = json.loads(path.read_text(encoding='utf-8'))
            if self.state['version'] != 1:
                raise ValueError('unknown local Diamond Dynasty save version')
            dd_conquest.adopt(self.state)
            dd_programs.adopt(self.state)
            self.cards = self.cards.copy()
            for item, saved in self.state.get('imported_cards', {}).items():
                item = int(item)
                current = self.cards.get(item)
                if current is not None and (current.imported is None or
                        current.imported['uuid'] != saved['imported']['uuid']):
                    raise ValueError(f'different cards share item ID {item} in catalogue and saved inventory')
                if current is None or current.imported is None or current.position != saved['position'] or (
                        current.imported['display_position'] != saved['imported']['display_position']):
                    restored = dict(saved)
                    for field in ('attributes', 'looks', 'profile'):
                        restored[field] = bytes.fromhex(saved[field])
                    card = Card(**restored)
                    if card.item != item:
                        raise ValueError('invalid imported card ID in local Diamond Dynasty save')
                    self.cards[item] = card
            if self.has_team and 'starter_ids' not in self.state:
                _, self.initial, _ = club_catalogue(card for card in self.local_cards.values() if card.team < 30)
            if self.has_team and not self.legal(self.state['squad'], self.state):
                # Fastball port: loading the publisher card list can move a card to another listed position, which
                # makes an older squad ineligible. Fall back to the starter squad rather than refusing the save.
                if not self.legal(self.initial, self.state):
                    raise ValueError('invalid local Diamond Dynasty save')
                self.state = dict(self.state, squad=deepcopy(self.initial), unlocked_squad=None)
            # Fastball port: the unlock_all_cards squad is kept in the save too (show26-pc held it in memory only).
            loaned = self.state.get('unlocked_squad')
            if self.has_team and loaned and all(item in self.cards for item in ids(loaned)) and \
                    self.legal(loaned, self.state, unlocked=True):
                self.unlocked_squad = loaned

    def bind_card_art(self, bindings, roster_bindings=None):
        roster_bindings = roster_bindings or {}
        for item, card in self.cards.items():
            if card.imported is None or card.item in LOCAL_EDITION_ITEMS:
                binding = roster_bindings.get(card.player_id)
            else:
                binding = bindings.get(card.imported['uuid'])
            if binding is not None:
                self.cards[item] = replace(card, art=(binding.handle, binding.id or card.item, binding.border_style))

    def with_local_edition_art(self, card):
        if self.mounted_reward_art:
            binding = self.mounted_reward_art.binding(f'{card.first} {card.last}', card.imported['series'],
                                                      card.imported['team_short_name'], exact=True)
            if binding:
                return replace(card, art=(binding.handle, binding.id or card.item, binding.border_style))
        return card

    def make_local_edition(self, edition):
        roster_item, record = edition.roster_item, edition.record
        existing = self.cards.get(edition.item)
        if existing is not None:
            return existing if existing.imported and existing.imported['uuid'] == record['uuid'] else None
        native = self.cards.get(roster_item)
        if native is None:
            # Some WBC players are in the full LE90 roster but outside MLB clubs.
            identities = self.reward_roster.get(dd_rewards.normalized(record['name']), ())
            native = next((row for row in identities if row.item == roster_item), None)
        if native is None or native.imported is not None:
            return None
        card = replace(native, imported=record, attributes=imported_attributes(native, record))
        return self.with_local_edition_art(card)

    def bind_reward_metadata(self, records, identities, roster_bindings, display_bindings, *, mounted_art=None):
        self.reward_art = display_bindings
        self.mounted_reward_art = mounted_art
        # Restored editions already received their roster fallback in bind_card_art.
        for item in LOCAL_EDITION_ITEMS.keys() & self.cards.keys():
            self.cards[item] = self.with_local_edition_art(self.cards[item])
        for row in records:
            self.reward_catalogue[dd_rewards.normalized(row['name'])].append(row)
        for card in identities:
            binding = roster_bindings.get(card.player_id)
            if binding is not None:
                card = replace(card, art=(binding.handle, binding.id or card.item, binding.border_style))
            self.reward_roster[dd_rewards.normalized(f'{card.first} {card.last}')].append(card)

    def reward_card_fields(self, item):
        spec = dd_rewards.STANDIN_CARDS.get(item)
        if spec is not None:
            return dd_rewards.standin_fields(self, spec)
        # Original XP path reward faces have their club in the authored texture stem.
        texture = dd_economy.REWARD_CARDS[item][3]
        prefix = texture.split('_')
        club = 'NYY' if item == 542001 else prefix[2]
        team = dd_affinity.CLUB_IDS.get(club, 511)
        return dict(dd_affinity.club_fields(team), team_short_name=club if team < 30 else 'FA')

    def reward_art_fields(self, name, series, club, item):
        binding = self.mounted_reward_art.binding(name, series, club) if self.mounted_reward_art else None
        return (dict(actionshot_handle=binding.handle, actionshot_id=binding.id or item,
                     border_style=binding.border_style) if binding else {})

    @property
    def has_team(self):
        return self.state is not None and 'team' in self.state

    def save(self, state):
        existing = state.get('imported_cards', {})
        saved = existing.copy()
        referenced = set(map(int, state.get('owned_items', ())))
        referenced.update(pack['card_item'] for pack in state.get('packs', {}).values() if 'card_item' in pack)
        referenced.update(dd_showdown.saved_offers(state))
        for item in sorted(referenced):
            card = self.cards.get(item)
            if card is None or card.imported is None or str(item) in saved:
                continue
            snapshot = asdict(card)
            snapshot.pop('art')
            snapshot.pop('growth')
            for field in ('attributes', 'looks', 'profile'):
                snapshot[field] = snapshot[field].hex()
            saved[str(item)] = snapshot
        if len(saved) != len(existing):
            state = dict(state, imported_cards=saved)
        if 'sources' in state:
            self.paid_by = {**self.paid_by, **state['sources']}
            state = {key: value for key, value in state.items() if key != 'sources'}
        state = dd_hub.stamp(self, self.state, state)
        if self.read_only:
            self.state = state
            return
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent,
                                         prefix='.dd-state-', delete=False) as file:
            scratch = file.name
            try:
                json.dump(state, file, indent=2)
                file.flush()
                os.fsync(file.fileno())
            except BaseException:
                file.close()
                os.unlink(scratch)
                raise
        try:
            os.replace(scratch, self.path)
        finally:
            if os.path.exists(scratch):
                os.unlink(scratch)
        self.state = state

    def team_state(self, response):
        flags = dict(has_team=int(self.has_team), needs_draft=0, season_locked=0,
                     new_season=0, has_rewards=0, onramp_done=int(self.has_team), show_content_szn_intro=0)
        flags.update({name.upper(): value for name, value in list(flags.items())})
        flags = {key: str(value) for key, value in flags.items()}
        response.attrib.update(flags)
        node(node(response, 'container', **flags), 'hash', **flags)
        node(response, 'hash', **flags)

    def team_attrs(self):
        attrs = dict(self.state['team'], id=TEAM_ID, is_logo_approved='true', has_dh=1,
                     onramp_step=TUTORIAL_STEPS, is_competent=1, wins=0, losses=0,
                     # Switch 1.0.20 (main+0x8c6758): a uniform team id equal to the team's own id means the
                     # created team's uniform (the game stores 10000); 0 is Baltimore's.
                     home_uniform_team_id=TEAM_ID, away_uniform_team_id=TEAM_ID, **self.team_item_slots())
        attrs.update(self.picked_uniform_teams())
        return attrs

    def picked_uniform_teams(self):
        """The uniforms picked on the Uniform Selection screen. arena_team.update_uniform_id sends home/away_uniform_id
        as a 64-bit value: a team slot alone (that team's own kit) or four 16-bit fields, low first, team slot and the
        MLBUNIS ids of jersey, pants and cap (trace 20261217-155430: Akron 71, Copa 1340/1340/1340). The arena_team
        reader (main+0x8c6758) takes <side>_uniform_team_id as that same 64-bit value; the team's own id becomes 10000,
        the created uniform."""
        out = {}
        for side in ('home', 'away'):
            uid = self.state['team'].get(f'{side}_uniform_id')
            if isinstance(uid, int) and 0 <= uid != 10000:
                out[f'{side}_uniform_team_id'] = uid
        return out

    def team_item_slots(self):
        """Fastball port: the team's equipped bat skin and socks. The game setup reader (arena_team.view_by_team,
        main+0x9174e0) takes <arena_team item_slot_0> (bat, given to every hitter) and item_slot_14 (socks) as item
        ids and looks them up in the game's item catalog (INVENTORYDATA.XML / INV_DATA.DAT)."""
        slots = {}
        for fields in self.state.get('team_equipment', []):
            if fields.get('slot_type_id') in (0, 14):
                slots[f'item_slot_{fields["slot_type_id"]}'] = fields['id']
        return slots

    TEAM_TEXT = {'name': 24, 'location': 24, 'abbreviation': 4}
    TEAM_NUMBERS = ('primary_hue', 'primary_saturation', 'primary_brightness', 'secondary_hue',
                    'secondary_saturation', 'secondary_brightness', 'tertiary_hue', 'tertiary_saturation',
                    'tertiary_brightness', 'audio_comm_location', 'audio_comm_name')

    def edit_team(self, response, params):
        """Fastball port: Name and Details (arena_team.edit_team): name, abbreviation, location, the three colours
        and the announcer's Location / Name audio (ids from arena_audio.view)."""
        state = deepcopy(self.state)
        team = state['team']
        for key, limit in self.TEAM_TEXT.items():
            value = params.get(key)
            if isinstance(value, str) and 0 < len(value.strip()) <= limit and all(ord(ch) >= 32 for ch in value):
                team[key] = value.strip()
        for key in self.TEAM_NUMBERS:
            try:
                team[key] = max(0, int(params[key]))
            except (KeyError, TypeError, ValueError):
                pass
        if state != self.state:
            self.save(state)
        node(response, 'arena_team', **self.team_attrs())

    def update_uniform(self, response, params):
        state = deepcopy(self.state)
        team = state['team']
        for key, value in params.items():
            if key in ('home_uniform_id', 'away_uniform_id'):
                if int(value) >= 0:
                    team[key] = int(value)
            elif key.startswith('uniform_') and re.fullmatch(r'[a-z_0-9]{1,80}', key):
                if isinstance(value, list):
                    value = ','.join(str(part) for part in value)
                if type(value) in (int, str) and len(str(value)) <= 1500:
                    team[key] = value
        if state != self.state:
            self.save(state)
        node(response, 'arena_team', id=TEAM_ID)
        node(response, 'uniforms', home_uniform_id=team.get('home_uniform_id', TEAM_ID),
             away_uniform_id=team.get('away_uniform_id', TEAM_ID))

    def create(self, response, params):
        if not self.has_team:
            team = {key: value for key, value in params.items()
                    if re.fullmatch(r'[a-z][a-z_0-9]{0,80}', key) and type(value) in (str, int, float)
                    and len(str(value)) <= 400 and all(ord(ch) >= 32 for ch in str(value))}
            for key, default in [('name', 'Diamond Dynasty'), ('location', 'My Team'), ('abbreviation', 'DD')]:
                team[key] = str(team.get(key) or default)
            state = self.state if self.state is not None else dd_economy.new_profile()
            self.save(dict(state, team=team, squad=deepcopy(self.initial), starter_ids=ids(self.initial)))
        node(response, 'arena_team', id=TEAM_ID)

    def base_owned(self, state):
        initial = ids(self.initial) if 'team' in state else ()
        owned = set(state.get('starter_ids', initial))
        if state.get('opened'):
            owned.add(self.reward)
        if state.get('welcome_claimed'):
            owned.add(GURRIEL)
        return owned

    def owned(self, state):
        return self.base_owned(state) | {int(item) for item, count in state.get('owned_items', {}).items()
                                         if count > 0 and int(item) in self.cards}

    def playable(self, state):
        return self.cards.keys() if self.unlock_all_cards else self.owned(state)

    def active_squad(self, state=None):
        state = self.state if state is None else state
        return self.unlocked_squad if self.unlock_all_cards and self.unlocked_squad is not None else state['squad']

    def legal(self, squad, state, *, unlocked=False, available=None):
        cards = ids(squad)
        if available is None:
            available = self.playable(state) if unlocked else self.owned(state)
        if len(cards) != 26 or len(set(cards)) != 26 or not set(cards) <= available:
            return False
        if len({self.cards[item].player_id for item in cards}) != 26:
            return False
        if [len(squad[group]) for group in GROUPS] != [9, 4, 5, 8]:
            return False
        if sorted(position for _, position in squad['lineup']) != list(range(1, 10)):
            return False
        # Fastball port: any position player may take any lineup spot, as in the game (secondary positions, and out
        # of position with the game's own fielding penalty). show26-pc only took the card's own position, so moving a
        # player into his secondary spot answered "ineligible" and the game dropped back to the main menu.
        return all(self.cards[item].position > 0 for item, pos in squad['lineup']) and all(self.cards[item].position > 0 for item in squad['bench']) and all(
                   self.cards[item].starter for item in squad['starters']) and all(
                   self.cards[item].position == 0 and not self.cards[item].starter for item in squad['relief'])

    def grown(self, card, captain=None):
        """The card with its Parallel, Mod and captain's boosts."""
        return replace(card, growth=dd_growth.growth(self.state, card, captain))

    def grown_squad(self, squad):
        captain = dd_growth.captain_boosts(self, squad)
        return {item: self.grown(self.cards[item], captain.get(item)) for item in ids(squad)}

    def lineup(self, response, *, squad_override=None, cards_override=None):
        squad = self.active_squad() if squad_override is None else squad_override
        cards = self.grown_squad(squad) if cards_override is None else cards_override
        captains = {side: 0 if cards_override is not None else dd_growth.assigned(squad, side)
                    for side in dd_growth.SIDES}
        parent = node(response, 'arena_lineups', name=self.state['team']['name'], is_dd=1,
                      is_season_squad=0, has_dh=1, curr_season_eligible=1,
                      capt_pos=captains['hitter'], capt_pit=captains['pitcher'],
                      coachs_run_eligible=1)
        node(parent, 'season', name='Live Series', short_name='1')
        hitters = [cards[item] for item, _ in squad['lineup']]
        pitchers = [cards[item] for group in ('starters', 'relief') for item in squad[group]]

        def average_attributes(*ratings):
            total = sum(card.attributes[RATINGS[rating]] for card in hitters for rating in ratings)
            return total // (len(hitters) * len(ratings))

        node(parent, 'stats', ovr=sum(cards[item].rank for item in ids(squad)) // 26,
             con=average_attributes('contact_left', 'contact_right'),
             pwr=average_attributes('power_left', 'power_right'),
             spd=average_attributes('speed'), pit=sum(card.rank for card in pitchers) // len(pitchers),
             **{'def': average_attributes('fielding_ability')})
        for group in GROUPS:
            container = node(parent, group)
            for index, row in enumerate(squad[group]):
                item, pos = row if group == 'lineup' else (row, cards[row].position)
                card = cards[item]
                # Fastball port: the lineup rows carry the same secondary-position flags and is_oop as the position
                # screen's cards, so a player at one of his secondary positions isn't shown Out Of Position.
                oop = dict(card.secondary_flags(), sec_positions=','.join(str(p) for p in range(1, 9)
                                                                          if card.secondary(p)),
                           is_oop=int(0 < pos < 9 and card.position != pos and not card.secondary(pos)))
                node(container, 'position', **cards[item].fields(), **oop, new_position=pos, group=group,
                     order=index + 1, display_order=index + 1, out_of_season=0, in_squad=1,
                     captain=int(item in captains.values()), **cards[item].lineup_text(pos))

    def edit(self, route, params, *, squad_override=None, available=None):
        """Move players in the squad in use, or in another one made of the cards it may hold (`available`)."""
        state = self.state
        squad = deepcopy(self.active_squad() if squad_override is None else squad_override)

        def slot(group, index):
            index = int(index)
            if group not in GROUPS or not 0 <= index < len(squad[group]):
                raise DDRequestError('Invalid squad slot.')
            return squad[group], index

        def get(group, row):
            return row[0] if group == 'lineup' else row

        def replace(group, target, index, item):
            target[index] = [item, target[index][1]] if group == 'lineup' else item

        if route.endswith('assign_player'):
            item = int(params.get('item_mlb_player_id', 0))
            if item not in (available or self.playable(state)):
                raise DDRequestError('Player is not owned.')
        if route.endswith('assign_player') and 'type' not in params and int(params.get('slot', -1)) < 0:
            squad = dd_growth.seat(self, squad, self.cards[item])       # picked from the list of Captains
        elif route.endswith('assign_player'):
            group = params.get('type', 'lineup')
            rows, ix = slot(group, params.get('slot', -1))
            old = get(group, rows[ix])
            for current in GROUPS:
                for index, row in enumerate(squad[current]):
                    if get(current, row) == item:
                        replace(current, squad[current], index, old)
            replace(group, rows, ix, item)
        else:
            first = params.get('type1', 'lineup')
            second = params.get('type2', first)
            left, first_index = slot(first, params.get('slot_from', -1))
            right, second_index = slot(second, params.get('slot_to', -1))
            if route.endswith('swap_position'):     # Move on the field: the two change places, not their turns at bat
                a, b = left[first_index], right[second_index]
                left[first_index], right[second_index] = [a[0], b[1]], [b[0], a[1]]
            elif first == second == 'lineup':
                left[first_index], right[second_index] = right[second_index], left[first_index]
            else:
                a, b = get(first, left[first_index]), get(second, right[second_index])
                replace(first, left, first_index, b)
                replace(second, right, second_index, a)
        if not self.legal(squad, state, unlocked=self.unlock_all_cards, available=available):
            raise DDRequestError('This edit would make the squad ineligible.')
        if squad_override is not None:
            return squad
        self.keep_squad(squad)

    def keep_squad(self, squad):
        """Save the squad in use: the account's own, or the one lent by "unlock all cards"."""
        key = 'squad'
        if self.unlock_all_cards:
            key, self.unlocked_squad = 'unlocked_squad', squad
        if squad != self.state.get(key):
            self.save(dict(self.state, **{key: squad}))

    def generate_best(self):
        """Fastball port: Squad Options' Generate Best Squad (arena_squad.generate_lineup). The squad is kept as it was
        when the cards don't make a legal one."""
        squad = self.best_squad(self.playable(self.state))
        if squad is not None:
            self.keep_squad(squad)
        return squad is not None

    def best_squad(self, available):
        """The best card of every position, one card per player, then DH, bench, rotation and bullpen."""
        pool = sorted((self.cards[item] for item in available if item in self.cards),
                      key=lambda card: (-card.rank, card.player_id, card.item))
        players = set()

        def take(predicate, count):
            chosen = []
            for card in pool:
                if len(chosen) == count:
                    break
                if card.player_id not in players and predicate(card):
                    chosen.append(card.item)
                    players.add(card.player_id)
            if len(chosen) < count:
                raise ValueError('not enough cards')
            return chosen

        try:
            lineup = [[take(lambda card, p=position: card.position == p, 1)[0], position] for position in range(1, 9)]
            lineup.append([take(lambda card: card.position > 0, 1)[0], 9])
            squad = dict(lineup=lineup, bench=take(lambda card: card.position > 0, 4),
                         starters=take(lambda card: card.starter, 5),
                         relief=take(lambda card: card.position == 0 and not card.starter, 8))
        except ValueError:
            return None
        return squad if self.legal(squad, self.state, available=available) else None

    def count_rarities(self, response, items):
        """The squad editor's table of the cards at hand, by position and rarity (RARITY_COUNTS)."""
        table = [[0] * 6 for _ in range(10)]
        for item in items:
            if item in self.cards:
                card = self.cards[item]
                table[min(card.position, 9)][min(rarity(card.rank), 5)] += 1
        counts = node(response, 'counts')
        for position, row in enumerate(table):
            parent = node(counts, 'position', id=position)
            for number, amount in enumerate(row):
                node(parent, 'rarity', id=number, amount=amount)

    def view_team(self, response, club=None, *, squad_override=None, cards_override=None, team_overrides=None):
        if club is None:
            team, cards, squad = self.team_attrs(), self.cards, self.active_squad()
        else:
            team, cards, squad = self.clubs[club]
            team = dict(team, has_dh=1, home_uniform_team_id=club, away_uniform_team_id=club)
        if squad_override is not None:
            squad = squad_override
        captains = {}
        if cards_override is not None:
            cards = cards_override
        elif club is None and 'id' not in (team_overrides or {}):      # a Moment's squad plays with its printed ratings
            cards = self.grown_squad(squad)
            captains = {side: dd_growth.assigned(squad, side) for side in dd_growth.SIDES}
        # The native reader requires audio, HSV, and record fields before it
        # installs the team identity and uniforms into the matchup.
        fields = dict(wins=0, losses=0, rating=0, rating_coop=0, draft_state=0, logo_version=0,
                      is_logo_approved='true', audio_comm_location=0, audio_comm_name=0,
                      primary_hue=0, primary_saturation=0, primary_brightness=60,
                      secondary_hue=0, secondary_saturation=0, secondary_brightness=255,
                      tertiary_hue=0, tertiary_saturation=0, tertiary_brightness=0)
        fields.update(team)
        fields.update(team_overrides or {})
        # SDS's rule, in the game itself: the hitting captain stays in for two thirds of the innings (main+0xf5ab5c).
        fields.update(capt_pos=captains.get('hitter', 0), capt_pit=captains.get('pitcher', 0))
        node(response, 'arena_team', **fields)
        players = node(response, 'arena_players', total=26, appearance_names='|'.join(APPEARANCE_NAMES),
                       attribute_names='|'.join(('ovr', *NATIVE_ATTRIBUTES, 'bat_prc_c_field')),
                       stat_names='ENERGY')
        batting_without_dh = 0
        for group in GROUPS:
            for index, row in enumerate(squad[group]):
                item, pos = row if group == 'lineup' else (row, cards[row].position)
                fields = cards[item].game_fields()
                fields.update(cards[item].game_marks(item in captains.values()), pitching_role=0, pitching_position=0)
                if group == 'lineup':
                    fields.update(rwdh_pos=pos, rwdh_ord=index, lwdh_pos=pos, lwdh_ord=index)
                    if pos != 9:
                        fields.update(rwodh_pos=pos, rwodh_ord=batting_without_dh,
                                      lwodh_pos=pos, lwodh_ord=batting_without_dh)
                        batting_without_dh += 1
                elif group == 'starters':
                    fields.update(pitching_role=1, pitching_position=index)
                    if index == 0:
                        fields.update(rwodh_pos=0, rwodh_ord=8, lwodh_pos=0, lwodh_ord=8)
                elif group == 'relief':
                    role, place = ((2, 0), (3, 0), (3, 1), (4, 0), (4, 1), (4, 2), (4, 3), (5, 0))[index]
                    fields.update(pitching_role=role, pitching_position=place)
                node(players, 'arena_player', **fields)

    def view_cpu_teams(self, response):
        parent = node(response, 'vscpu_value')
        for difficulty, weights in dd_economy.CPU_ODDS.items():
            level = node(parent, 'skill_level', name=difficulty)
            odds = {name: f'{points / 100:.2f}' for name, points in zip(dd_economy.CPU_GRADES, weights, strict=True)}
            for club, (team, cards, squad) in self.clubs.items():
                batting = [cards[item] for item, _ in squad['lineup']]
                pitchers = [cards[item] for group in ('starters', 'relief') for item in squad[group]]
                avg = lambda pool, attr: sum(c.attributes[attr] for c in pool) // len(pool)
                node(level, 'team', team_id=club, division=team['division'],
                     ovr_val=avg(batting + pitchers, 3), con_val=avg(batting, 5), pwr_val=avg(batting, 7),
                     pit_val=avg(pitchers, 3), def_val=avg(batting, 20), spd_val=avg(batting, 15),
                     record='0-0', team_avg='.000', team_era='0.00', **odds)

    def cpu_loading_screen(self, response, params):
        if 'home_team_id' not in params or 'away_team_id' not in params:
            return
        teams = {side: int(params[f'{side}_team_id']) for side in ('home', 'away')}
        if TEAM_ID not in teams.values() or not any(club in self.clubs for club in teams.values()):
            return
        squad = self.active_squad()
        if self.state.get('cpu_setup') != teams or self.state.get('cpu_setup_cards') != ids(squad):
            self.save(dict(self.state, cpu_setup=teams, cpu_setup_cards=ids(squad)))
        self.loading_screen(response, {side: (self.grown_squad(squad), squad) if club == TEAM_ID
                                       else dd_quest.boss_squad(self, club) or self.clubs[club][1:]
                                       for side, club in teams.items()})

    def loading_screen(self, response, sides):
        """The page while a game loads, from each side's cards and squad: the starters' cards and the captains."""
        node(response, 'tourncheck', home=0, away=0)
        rows = node(response, 'cards')
        # The title looks for its starters by roster ID and takes the first row that fits, from either side: so everyone
        # who can start comes before the benches and bullpens.
        for groups in (('lineup', 'starters'), ('bench', 'relief')):
            for cards, squad in sides.values():
                captains = [dd_growth.assigned(squad, kind) for kind in dd_growth.SIDES]
                for item in dd_growth.squad_items(squad, groups):
                    card = cards[item]
                    if card.art is None and item in self.cards:
                        card = replace(card, art=self.cards[item].art)
                    node(rows, 'player', **card.fields(), captain=int(item in captains))
        for side, (_, squad) in sides.items():
            dd_growth.loading_captains(self, node, response, side, squad)

    def record_cpu_report(self, report, *args):
        if self.state is None:
            raise ValueError('no local Diamond Dynasty team')
        outcome, game = self.record_report(report, *args), report['game_uuid']
        if outcome == 'accepted':
            dd_progression.end_game(self, self.receipt(game).get('mode', 'Play vs. CPU'), game)
        return outcome

    def receipt(self, game):
        """What was kept of a game, whichever mode it was played in, or None."""
        state = self.state
        return (state.get('cpu_receipts', {}).get(game) or dd_quest.report_receipt(state, game)
                or state.get('diamond_quest_moment_receipts', {}).get(game)
                or dd_conquest.report_receipt(state, game) or dd_mini.report_receipt(state, game))

    def record_report(self, report, digest, account_id, account_name, created_at):
        if (report['game_type'], report['sub_mode']) == ('ARENA', dd_quest.SUB_MODE):
            return dd_quest.record_result(self, report, digest, account_id, account_name, created_at, TEAM_ID)
        if (report['game_type'], report['sub_mode']) == ('ARENA', dd_conquest.SUB_MODE):
            return dd_conquest.record_result(self, report, digest, account_id, account_name, created_at, TEAM_ID)
        if report['game_type'] == 'ARENA' and report['sub_mode'] in dd_mini.SUB_MODES:
            return dd_mini.record_result(self, report, digest, account_id, account_name, created_at, TEAM_ID)
        if (report['game_type'], report['sub_mode']) != ('ARENA', 3):
            raise ValueError('report is outside Play vs CPU')
        if report['outcome'] not in ('FINISHED', 'QUIT', 'QUIT_ON'):
            raise ValueError('unknown CPU outcome')
        game_uuid = report['game_uuid']
        if str(uuid.UUID(game_uuid)) != game_uuid:
            raise ValueError('invalid CPU game UUID')
        receipts = self.state.get('cpu_receipts', {})
        if game_uuid in receipts:
            if receipts[game_uuid]['digest'] != digest:
                raise ValueError('conflicting CPU report for a recorded UUID')
            return 'duplicate'
        if report['teams'] != self.state.get('cpu_setup'):
            raise ValueError('report does not match the selected CPU matchup')
        teams = {}
        for side, team_id in report['teams'].items():
            if team_id == TEAM_ID:
                team = self.team_attrs()
                owner_id, owner_name = account_id, account_name
                player_ids = (account_id,)
            else:
                team = self.clubs[team_id][0]
                owner_id, owner_name = 0, 'CPU'
                # The v12 report can use the CPU club ID as its participant ID.
                player_ids = (0, team_id)
            if report['players'][side] not in player_ids:
                raise ValueError('report player does not match the selected team')
            teams[side] = dict(id=team_id, name=team['name'], location=team['location'],
                               owner_id=owner_id, owner_name=owner_name)
        retained = {key: report[key] for key in ('outcome', 'scheduled', 'totals', 'line_score')}
        skill = dd_quest.reported_skill(report, dd_quest.ROOKIE_SKILL)
        difficulty = dd_quest.DIFFICULTIES[skill - dd_quest.ROOKIE_SKILL]
        receipt = dict(retained, digest=digest, teams=teams, created_at=created_at, skill_level=skill,
                       skill_name=difficulty)
        state = dict(self.state, cpu_receipts={**receipts, game_uuid: receipt}, cpu_setup=None)
        side = 'home' if report['teams']['home'] == TEAM_ID else 'away'
        dd_progression.record_game(state, report, side, dd=self,
                                   card_ids=self.state.get('cpu_setup_cards', ids(state['squad'])))
        if report['outcome'] == 'FINISHED' and dd_growth.winner(report, side) == side:
            dd_economy.cpu_reward(self, state, difficulty)
        self.save(state)
        return 'accepted'

    def cpu_summary(self, response, game_uuid):
        record = self.receipt(game_uuid)
        if record is None or 'totals' not in record:
            return
        totals = record['totals']
        teams = record['teams']
        mode = record.get('mode', 'Play vs. CPU')
        if mode == 'Mini Seasons':
            teams = {side: dd_mini.summary_team(team) for side, team in teams.items()}
        scores = record['line_score']
        side = 'home' if teams['home']['id'] == TEAM_ID else 'away'
        winner = dd_growth.winner(record, side)
        won = winner == side
        fallback_innings = record.get('scheduled', 0) if record['outcome'] == 'FINISHED' else 1
        innings = max((int(n) for line in scores.values() for n in line), default=fallback_innings)
        if record['outcome'] != 'FINISHED':
            mode += ' (Quit)'
        sub_mode = record.get('sub_mode', 3)
        summary = node(response, 'arena_game_summary', uuid=game_uuid, game_type=mode,
                       created_at=dd_hub.date(record), sub_mode=sub_mode, sub_mode_id=sub_mode,
                       is_ai_game='true', is_winning_team=str(won).lower(), home_won=int(winner == 'home'),
                       winning_team=teams[winner]['name'] if winner else '', wins=int(won),
                       losses=int(bool(winner and not won)), skill_level_name=record.get('skill_name', 'Rookie'),
                       skill_level_id=record.get('skill_level', dd_quest.ROOKIE_SKILL) - dd_quest.ROOKIE_SKILL,
                       tickets_earned=record.get('xp', 0), display_index=0, cum_wins=int(won),
                       outcome=record['outcome'])
        # A text without a character is drawn as "0".
        stats = dict(innings=innings, display_pitcher_info=self.state.get('decisions', {}).get(game_uuid, ' '))
        for inning in range(1, max(9, innings) + 1):
            stats[f'inning_{inning}'] = inning
        for place, team in teams.items():
            stats.update({f'{place}_name': team['name'], f'{place}_full_id': team['owner_name'],
                          f'{place}_player_id': team['owner_id']})
            stats.update({f'{place}_{stat}': value for stat, value in totals[place].items()})
            stats.update({f'{place}_runs_{i}': scores[place].get(str(i), '-')
                          for i in range(1, max(9, innings) + 1)})
            ratings = {f'rating_{part}{suffix}': 0 for suffix in ('', '2', '3')
                       for part in ('init', 'change', 'end')}
            node(summary, f'{place}_team', **team, **ratings, **(self.looks if team['owner_id'] else {}))
        node(summary, 'game', **stats)

    def inventory(self, response, params, *, squad_override=None, available=None):
        squad = self.active_squad() if squad_override is None else squad_override
        lent = available is not None        # a Showdown's players: with their printed ratings
        players = available if lent else self.playable(self.state)
        pos = int(params.get('filt_pos', -1))
        keep = self.squad_filter_match(self.squad_filter_values(params))
        available = [item for item in players - set(ids(squad)) if keep(self.cards[item])]
        tab = int(params.get('filt_type') or 0)
        if pos >= 0 and 1 <= pos <= 8 and tab in (1, 2):
            # Fastball port: the position screen's tabs send filt_type 0 (that position), 1 (secondary: cards
            # that list it as a secondary position) and 2 (out of position: any other position player).
            if tab == 1:
                available = [item for item in available if self.cards[item].secondary(pos)]
            else:
                available = [item for item in available if self.cards[item].position not in (0, pos)
                             and not self.cards[item].secondary(pos)]
        elif pos >= 0:
            available = [item for item in available if self.cards[item].position == pos or
                         (pos == 9 and self.cards[item].position > 0)]
        role = int(params.get('filt_role', -1))
        if pos == 0 and role in (0, 1):     # the game asks for starters or for relievers
            available = [item for item in available if self.cards[item].starter == (role == 0)]
        captains = int(params.get('captain_mode') or 0)
        if captains:        # "View My Hitting Captains" asks for position -1, "View My Pitching Captains" for 0
            available = [item for item in available if dd_growth.captain_of(self.cards[item])
                         and (self.cards[item].position == 0) == (pos == 0)]
        available.sort(key=lambda item: (-self.cards[item].rank, dd_growth.plain(self.cards[item].last), item))
        # The picker's cursor stops at the seventh card, so everything behind it needs a page of its own.
        per_page = 7
        pages = max(1, (len(available) + per_page - 1) // per_page)
        page = max(0, min(int(params.get('page') or 0), pages - 1))
        total = len(available)
        start = page * per_page
        available = available[start:start + per_page]
        cards = node(response, 'arena_cards', count=len(available), total=total)
        for index, item in enumerate(available, start + 1):
            card = self.cards[item] if lent else self.grown(self.cards[item])
            # Fastball port: the position screen reads is_oop (the Out Of Position badge) and sec_positions (the
            # card's secondary position codes, comma-separated) from each card (main+0x9376d4).
            extra = dict(card.secondary_flags(), sec_positions=','.join(str(p) for p in range(1, 9)
                                                                         if card.secondary(p)))
            if pos >= 0:
                extra['is_oop'] = int(0 < pos < 9 and card.position != pos and not card.secondary(pos))
            node(cards, 'arena_card', **card.fields(), **extra,
                 new_position=max(0, pos),
                 order=index, display_order=index, out_of_season=0, in_squad=0,
                 **self.cards[item].lineup_text(self.cards[item].position if pos < 0 else pos))
        if captains:        # what each of them can boost, for the lower half of that screen
            rows = node(response, 'arena_captains')
            for item in available:
                dd_growth.captain_row(self, node, rows, self.cards[item], squad)
        node(response, 'page_stats', cur_page=page + 1, max_page=pages, total=total, per_page=per_page)

    # Fastball port: the Build screen's filter panel (arena_squad.get_filter). The game's handler
    # (main+0xb147c8) reads <player_filters> into PLAYER_FILTER and <category_filters> into CATEGORY_FILTER,
    # each a list of <search_filter/> rows like inventory.get_filter's. The chosen values come back on
    # arena_squad.filter_inventory.
    SQUAD_FILTER_ANY = {'filter_series': 'All Series', 'filter_rarity': 'All Rarities', 'filter_team': 'All Teams',
                        'filter_bats': 'Any', 'filter_throws': 'Any', 'filter_min_ovr': 'Any'}

    def card_tags(self, card):
        source = card.imported
        if source is not None:
            return dict(filter_series=source['series'], filter_rarity=source['rarity'], filter_team=source['team'],
                        filter_bats=source.get('bat_hand') or 'R', filter_throws=source.get('throw_hand') or 'R')
        hands = card.hands()
        return dict(filter_series='Live', filter_rarity=RARITIES[rarity(card.rank)],
                    filter_team=self.team_names().get(card.team, ''), filter_bats=hands['bat_hand'],
                    filter_throws=hands['throw_hand'])

    def team_names(self):
        names = getattr(self, '_team_names', None)
        if names is None:
            votes = defaultdict(lambda: defaultdict(int))
            for card in self.cards.values():
                if card.imported is not None and card.imported['team'] != 'Free Agents':
                    votes[card.team][card.imported['team']] += 1
            names = self._team_names = {team: max(count, key=count.get) for team, count in votes.items()}
        return names

    def birthplaces(self):
        """player_id -> where he was born, from his cards on the site (a disc card doesn't say)."""
        places = getattr(self, '_birthplaces', None)
        if places is None:
            places = self._birthplaces = {card.player_id: card.imported.get('born') or '' for card in self.cards.values()
                                          if card.imported is not None}
        return places

    def squad_filter_options(self):
        series = ['All Series', 'Live Series', *sorted({card.imported['series'] for card in self.cards.values()
                  if card.imported is not None and card.imported['series'] != 'Live'})]
        teams = sorted({tags['filter_team'] for tags in map(self.card_tags, self.cards.values())} - {''})
        return dict(filter_rarity=('Rarity', ['All Rarities', *reversed(RARITIES)]),
                    filter_team=('Team', ['All Teams', *teams]),
                    filter_bats=('Bats', ['Any', 'L', 'R', 'S']),
                    filter_throws=('Throws', ['Any', 'L', 'R']),
                    filter_min_ovr=('Minimum Overall', ['Any', '70+', '75+', '80+', '85+', '90+', '95+', '99']),
                    filter_series=('Series', series))

    def squad_filter_values(self, params):
        options = self.squad_filter_options()
        ticked = {}
        for name, (_, values) in options.items():
            value = params.get(name)
            if value is None:
                continue
            value = str(value)
            if value not in values and value.lstrip('-').isdigit() and 0 <= int(value) < len(values):
                value = values[int(value)]
            if value in values:
                ticked[name] = value
        # Every request, page changes included, carries the ticked rows only (main+0x8bf2b0), and the game unticks them
        # all when the panel loads (main+0xb1482c). So a row that isn't sent is off. The last values only fill the panel.
        saved = dict(self.SQUAD_FILTER_ANY, **self.state.get('squad_filters', {}))
        if dict(saved, **ticked) != saved:
            self.save(dict(self.state, squad_filters=dict(saved, **ticked)))
        return dict(self.SQUAD_FILTER_ANY, **ticked)

    def squad_filters(self, response):
        options = self.squad_filter_options()
        chosen = dict(self.SQUAD_FILTER_ANY, **self.state.get('squad_filters', {}))
        players = node(response, 'player_filters')
        for name in ('filter_rarity', 'filter_team', 'filter_bats', 'filter_throws', 'filter_min_ovr'):
            label, values = options[name]
            self.card_filter(players, 'search_filter', name, label, values,
                             chosen[name] if chosen[name] in values else values[0])
        label, values = options['filter_series']
        self.card_filter(node(response, 'category_filters'), 'search_filter', 'filter_series', label, values,
                         chosen['filter_series'] if chosen['filter_series'] in values else values[0])

    def squad_filter_match(self, chosen):
        def keep(card):
            tags = self.card_tags(card)
            for name, value in chosen.items():
                if value == self.SQUAD_FILTER_ANY.get(name):
                    continue
                if name == 'filter_min_ovr':
                    if card.rank < int(value.rstrip('+')):
                        return False
                elif name == 'filter_series':
                    if tags[name] != ('Live' if value == 'Live Series' else value):
                        return False
                elif tags.get(name) != value:
                    return False
            return True
        return keep

    @staticmethod
    def card_filter(parent, tag, name, label, values, selected, *, read_only=False):
        options = ','.join(values)
        node(parent, tag, opt_type='enum', name=name, display_name=label, values=options,
             display_values=options, default_value=selected, tool_tip='', min_length=0, max_length=0,
             step=1, read_only=str(read_only).lower())

    def card_inventory(self, response, params, route):
        if params.get('filter_type', 'Mlb Player') != 'Mlb Player':
            return
        series = ['All Series', 'Live Series', *sorted({card.imported['series']
                  for card in self.cards.values() if card.imported is not None and card.imported['series'] != 'Live'})]
        if route == 'inventory.get_filter':
            self.card_filter(node(response, 'search_filters'), 'search_filter', 'filter_series',
                             'Series', series, 'All Series')
            return
        search = route == 'inventory.search_collection'
        default = 'All Series' if search else 'Live Series'
        selected = params.get('filter_series') or default
        if selected == 'Default Series':
            selected = default
        if selected not in series and isinstance(selected, str) and selected.endswith(' Series'):
            selected = selected[:-7]
        wanted = 'Live' if selected == 'Live Series' else selected
        pool = [card for card in self.cards.values() if wanted == 'All Series' or
                (card.imported['series'] if card.imported else 'Live') == wanted]
        playable = self.playable(self.state)
        cards = sorted((card for card in pool if card.item in playable),
                       key=lambda card: (-card.rank, card.last, card.first, card.item))
        collected = len(cards)
        page, pages = 0, 1
        if search:
            pages = max(1, (collected + 24) // 25)
            page = max(0, min(int(params.get('page') or 0), pages - 1))
            cards = cards[page * 25:(page + 1) * 25]
            node(response, 'page_stats', cur_page=page + 1, max_page=pages, total=collected, per_page=25)
        elif collected > VIEW_COLLECTION_LIMIT:
            # Fastball port: with the publisher card list the whole collection is ~3 MB of XML, more than the
            # Switch's reply parser has room for (access violation in main+0xa638a0). The best cards first;
            # the screen's search pages (inventory.search_collection, 25 a page) reach the rest.
            pages = (collected + VIEW_COLLECTION_LIMIT - 1) // VIEW_COLLECTION_LIMIT
            page = max(0, min(int(params.get('page') or 0), pages - 1))
            cards = cards[page * VIEW_COLLECTION_LIMIT:(page + 1) * VIEW_COLLECTION_LIMIT]
            node(response, 'page_stats', cur_page=page + 1, max_page=pages, total=collected,
                 per_page=VIEW_COLLECTION_LIMIT)
        items = node(response, 'items', count=len(cards), total=collected, page=page + 1, pages=pages,
                     items_collected=collected, items_total=len(pool))
        base, squad = self.base_owned(self.state), self.active_squad()
        for index, card in enumerate(cards, 1):
            fields = self.grown(card).fields()
            fields.update(self.card_ownership(card.item, base), order=index,
                          captain=dd_growth.is_captain(squad, card.item))
            node(items, 'item', **fields)
        if not search and selected in series:
            filters = node(response, 'dynamic_filters')
            self.card_filter(filters, 'filter_special', 'filter_special', 'Special', ['All Players'],
                             'All Players', read_only=True)
            self.card_filter(filters, 'filter_type', 'filter_type', 'Type', ['Mlb Player'],
                             'Mlb Player', read_only=True)
            self.card_filter(filters, 'filter_series', 'filter_series', 'Series', series, selected)

    def card_ownership(self, item, base):
        key = str(item)
        quantity = int(item in base) + self.state.get('owned_items', {}).get(key, 0)
        no_sell = item in base or self.state.get('no_sell_items', {}).get(key, 0) > 0
        return dict(quantity=max(quantity, int(self.unlock_all_cards)), no_sell=dd_economy.sale_mark(no_sell))

    def standin_detail(self, spec, rank):
        key = dd_rewards.normalized(spec.name)
        key = dd_rewards.NAME_ALIASES.get(key, key)
        donor = next(iter(dd_rewards.card_index(self).get(key, ())), None)
        if donor is None:
            donor = next(iter(self.reward_roster.get(key, ())), None)
        if donor is not None:
            biography = donor.biography()
            appearances = donor.game_fields()['player_appearances']
        else:
            biography = dict(
                first_name_id=0, last_name_id=0, age=0, height=0, weight=0, bat_hand=0,
                throw_hand=0, ethnicity=0, jersey_number=0, original_jersey_number=0,
                player_icon=0, has_actionshot='false', birthplace=0, anim_follow_through=0,
                anim_batting_style=0, anim_home_run_celeb=0, anim_pitching_style=0,
                anim_homerun_left=0, anim_homerun_right=0, years_pro=0, mlb_service_years=0,
                mlb_service_days=0, i_am_legend='false',
                **{f'anim_{name}': 0 for name in ('walkup', 'take_pitch_strike', 'practice_swing',
                                                  'stride', 'take_pitch', 'miss')},
                **{f'secondary_pos_{name.lower()}': 'false'
                   for name in POSITIONS[1:9] + PITCH_POSITIONS})
            appearances = '|'.join(','.join('0' for _ in range(size))
                                  for size in (3, 4, *(1,) * 30, 194, 1))
        if spec.position in PITCH_POSITIONS:
            position = dict(display_position=spec.position, position=0,
                            role=PITCH_POSITIONS.index(spec.position))
        elif spec.position in POSITIONS:
            position = dict(display_position=spec.position, position=POSITIONS.index(spec.position),
                            role=HITTER_ROLE)
        elif donor is not None:
            donor_fields = donor.fields()
            position = {name: donor_fields[name] for name in ('display_position', 'position', 'role')
                        if name in donor_fields}
        else:
            position = {}
        first, _, last = spec.name.partition(' ')
        attributes = '|'.join((str(rank), *(('0',) * 28), '0,0,0', *(('0',) * 38), '0'))
        if record := WBC_REWARDS.get(spec.catalogue_uuid):
            attributes = attribute_text(imported_attributes(None, record))
            biography.update(jersey_number=record['jersey_number'], original_jersey_number=record['jersey_number'],
                             bat_hand='RLS'.index(record['bat_hand']), throw_hand='RL'.index(record['throw_hand']))
            for secondary in record['secondary_positions']:
                biography[f'secondary_pos_{secondary.lower()}'] = 'true'
        # The biography reader checks roster_player_id before reading either name.
        return dict(roster_player_id=donor.player_id if donor is not None else 0,
                    first_name=first, last_name=last, name=spec.name, **position,
                    player_attributes=attributes, player_appearances=appearances,
                    player_stats='255', **biography)

    def card_detail(self, response, params):
        item = int(params.get('item_id', 0))
        card = self.cards.get(item)
        if card is None and item in LOCAL_EDITION_ITEMS:
            edition = LOCAL_EDITION_ITEMS[item]
            card = self.make_local_edition(edition)
        if card is None:
            if item in dd_rewards.STANDIN_CARDS:
                fields = dd_economy.item_fields(self, item)
                fields.setdefault('series_id', 0)
                fields.update(self.standin_detail(dd_rewards.STANDIN_CARDS[item], fields['rank']),
                              ovr=fields['rank'])
                fields.update(self.card_ownership(item, self.base_owned(self.state)))
                fields.update(appearance_names='|'.join(APPEARANCE_NAMES),
                              attribute_names='|'.join(('ovr', *NATIVE_ATTRIBUTES, 'bat_prc_c_field')),
                              stat_names='ENERGY', remaining_time=0)
                node(response, 'player', **fields)
            return
        card = self.grown(card)
        fields = card.game_fields()
        if card.imported is not None and card.art is None:
            name = f'{card.first} {card.last}' if card.item in LOCAL_EDITION_ITEMS else fields['name']
            fields.update(self.reward_art_fields(name, fields['series'],
                                                 fields['team_short_name'], item))
        fields.setdefault('series_id', 0)
        fields.update(self.card_ownership(card.item, self.base_owned(self.state)))
        fields.update(appearance_names='|'.join(APPEARANCE_NAMES),
                      attribute_names='|'.join(('ovr', *NATIVE_ATTRIBUTES, 'bat_prc_c_field')),
                      stat_names='ENERGY', remaining_time=0)
        fields['captain'] = dd_growth.is_captain(self.active_squad(), item)
        dd_growth.detail(self, node, response, node(response, 'player', **fields), card)

    def reply(self, route, params, *, report=None):
        response = ET.Element('response')
        if route == 'arena_team.check_arena_state':
            self.team_state(response)
        elif route == 'arena_team.create':
            self.create(response, params)
        elif route in dd_economy.ROUTES:
            if not dd_packs.pack_route(self, node, response, route, params):
                dd_economy.reply(self, node, response, route, params)
                dd_packs.decorate_packs(response, route, self.state)
                if route == 'arena.enter' and self.has_team:
                    dd_collections.groups_reply(self, node, node(response, 'collection_groups'))
                    dd_hub.enter(self, node, response)
        elif route == 'arena_tutorial.check_y2y':
            node(response, 'y2y_tutorial', complete=1)
        elif route == 'arena_tutorial.get_user_progress':
            tasks = node(response, 'dd_tutorial_tasks', current_step=TUTORIAL_STEPS, mission_group=0, moment_group=0,
                         moment_set=0)
            for step in range(TUTORIAL_STEPS):
                node(tasks, 'task', id=step + 1, moment_id=0, reward_item_id=0, complete=1)
        elif route in dd_hub.UPDATE_PAGES:
            dd_hub.update_page(node, response, route)
        elif self.has_team and route in dd_hub.ROUTES and not (route == 'program.overview' and params.get('program_id')):
            dd_hub.reply(self, node, response, route, params, TEAM_ID)
        elif route in dd_progression.ROUTES | dd_programs.ROUTES:
            if route == 'program.all_progress' and self.state is not None:
                dd_progression.begin_game(self)
            (dd_affinity.reply(self, node, response, route, params)
             or dd_programs.program_reply(self, node, response, route, params)
             or dd_progression.reply(self, node, response, route, params))
        elif dd_storylines.scoped(self, route, params):
            dd_storylines.reply(self, node, response, route, params)
        elif dd_moments_catalog.scoped(self, route, params):
            dd_moments_catalog.reply(self, node, response, route, params)
            if route == 'singles_mission.view_situations' and not params.get('situation_ids') and self.has_team:
                dd_quest.moment_reply(self, response, route, params, node)
        elif not self.has_team:
            return None
        elif route in dd_wheel.ROUTES:
            dd_wheel.reply(self, node, response, route, params)
        elif route == 'mlb_login.check_daily':
            dd_daily.check(self, node, response)
        elif route == 'document.view':
            if not dd_handbook.reply(node, response, params):
                return None
        elif route in ('inventory.get_filter', 'inventory.view_collection', 'inventory.search_collection'):
            self.card_inventory(response, params, route)
        elif route == 'inventory.view_item':
            self.card_detail(response, params)
        elif route in dd_growth.ROUTES:
            dd_growth.reply(self, node, response, route, params)
        elif ((route.startswith('raids.') and (route != 'raids.start_node' or 'team_id' in params))
              or dd_showdown.handles(route, params, self.state)):
            if not dd_showdown.reply(self, response, route, params, node, TEAM_ID, LOCAL_ACCOUNT_ID, report):
                return None
        elif (route.startswith('arena_mini_season.')
              or (route == 'arena_team.view' or route.startswith('arena_squad.')) and dd_mini.scoped(params)):
            if not dd_mini.reply(self, response, route, params, node, TEAM_ID, LOCAL_ACCOUNT_ID):
                return None
        elif route == 'player.set_player_settings':
            # The park, roof, season, hour and clouds picked for the last game. The title asks for them when it logs in.
            self.save(dict(self.state, game_setup=str(params.get('data', ''))))
        elif route == 'player.get_player_settings':
            node(response, 'player', settingsJson=self.state.get('game_setup', ''))
        elif route == 'online.universal_profile_stats':
            overall = sum(self.cards[item].rank for item in ids(self.active_squad())) // 26
            node(response, 'squad_stats', ovr=overall)
            team = self.state['team']
            # My Profile: no team without an acctId.
            node(response, 'arena_team', acctId=LOCAL_ACCOUNT_ID, location=team['location'], name=team['name'],
                 rating=overall, texture='')
        elif dd_quest.moment_scoped(route, params):
            dd_quest.moment_reply(self, response, route, params, node)
        elif route.startswith('singles_mission.') or route in ('raids.start_node',
                                                              'arena_tutorial.singles_mission.view_situations'):
            return None
        elif route.startswith('arena_quests.') or (route == 'game_option.view' and params.get('game_type') == 'ARENACONQ'):
            if not dd_conquest.reply(self, response, route, params, node, TEAM_ID):
                return None
        elif route.startswith('coachs_run.'):
            if not dd_quest.reply(self, response, route, params, node):
                return None
        elif route == 'arena_squad.content_season_check':
            node(response, 'info', current_szn=1, is_squad_eligible=1)
            node(node(response, 'squads'), 'squad', index=0, name=self.state['team']['name'], is_szn_squad=1)
        elif route == 'arena_team.edit_team':
            self.edit_team(response, params)
        elif route in ('arena_team.update_uniform', 'arena_team.update_uniform_id'):
            self.update_uniform(response, params)
        elif route in ('arena_squad.assign_player', 'arena_squad.swap_position', 'arena_squad.swap_player'):
            self.edit(route, params)
            self.lineup(response)
        elif route in ('arena_squad.view_lineup', 'arena_squad.generate_lineup', 'arena_squad.view_inventory'):
            if route == 'arena_squad.view_lineup' and 'coachs_run_id' in params:
                dd_quest.note_squad_selection(self, params)
            if route == 'arena_squad.generate_lineup' and not params.get('mini_squad_id'):
                self.generate_best()
            self.lineup(response)
            if route == 'arena_squad.view_lineup' and self.programs_asked:
                self.programs_asked = False
                dd_programs.show_impact(self, node, response.find('arena_lineups'))
        elif route == 'arena_team.view':
            club, battle = None, dd_showdown.active_battle(self.state)
            if 'player_id' not in params:
                asked = str(params.get('team_id'))
                if battle and asked == str(battle.club):
                    club = int(asked)
                else:
                    club = dd_conquest.opponent(self, params)
            if club is None or not dd_showdown.boss_roster(self, response, club):
                self.view_team(response, club)
        elif route == 'arena_team.view_cpu_teams':
            self.view_cpu_teams(response)
        elif route == 'arena_team.view_by_team':
            club = int(params.get('team_id', 0))
            if club not in self.clubs:
                raise DDRequestError('Unknown CPU club.')
            if not (dd_showdown.boss_roster(self, response, club)
                    or dd_quest.boss_roster(self, response, club)):
                self.view_team(response, club)
        elif route == 'arena_squad.get_loading_screen':
            self.cpu_loading_screen(response, params)
        elif route == 'arena_game.summary':
            self.cpu_summary(response, params.get('uuid'))
        elif route in dd_collections.ROUTES:
            dd_collections.reply(self, node, response, route, params)
        elif route in ('mission.view_groups', 'mission.view_group', 'mission.view_exchange', 'mission.advance'):
            if not dd_exchanges.exchange_reply(self, node, response, route, params):
                return None
        elif route == 'mlb_game.view_post_game':
            dd_progression.post_game(self, node, response)
        elif route == 'game_option.view' and params.get('game_type') in (
                'ARENA', 'ARENAMINIS', 'ARENAMINIS9', dd_quest.GAME_OPTIONS_TYPE):
            # The game takes the length from here, and the difficulty of Play vs CPU from its own screen.
            skill, innings = 'Rookie', 9
            if params.get('game_type') == dd_quest.GAME_OPTIONS_TYPE:
                skill, innings = dd_quest.game_options(self, params)
            elif params.get('game_type') in ('ARENAMINIS', 'ARENAMINIS9'):
                skill, innings = dd_mini.game_options(self, params)
            node(response, 'game_options', innings=innings, hitting_difficulty=skill, pitching_difficulty=skill,
                 guess_pitch='Off', quick_counts='Off', strike_zone='On', hot_zones='Off', balks='Off',
                 umpire_accuracy='Perfect', umpire_close_plays='Perfect', ejections='Off', injuries='Off',
                 presentation_mode='Fast Play', extra_innings_runner='On')
        elif route == 'game_player.create_game_and_join_server_cpu':
            number = self.state.get('cpu_sequence', 0) + 1
            self.save(dict(self.state, cpu_sequence=number, pending_cpu=dict(id=number, setup=params)))
            node(response, 'game', id=number)
        elif route == 'arena_squad.filter_inventory':
            self.inventory(response, params)
        elif route == 'arena_squad.get_filter':
            self.squad_filters(response)
        else:
            return None
        return ET.tostring(response, encoding='unicode')
