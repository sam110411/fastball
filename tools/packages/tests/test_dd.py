"""Diamond Dynasty on the packages server (ddbridge.py): a client here plays the game's side.

Needs the install's roster files, which are game files and not in this folder: set DD_TEST_STATS to a folder with
PLAYERS(_LIVE).BIN, ROSTERS(_LIVE).BIN and STATS(_LIVE).BIN (the install's game/romfs/FRONTEND/STATS).

    set DD_TEST_STATS=C:\\Games\\MLB\\game\\romfs\\FRONTEND\\STATS
    python -I -m unittest discover -s packages/tests -v
"""
import dataclasses
import importlib.util
import io
import json
import struct
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_packages import Game, make_game  # noqa: E402

import codec  # noqa: E402
import dd  # noqa: E402
import dd_affinity  # noqa: E402
import dd_collections  # noqa: E402
import dd_economy  # noqa: E402
import dd_growth  # noqa: E402
import dd_logo  # noqa: E402
import dd_mini  # noqa: E402
import dd_newcomers  # noqa: E402
import dd_programs  # noqa: E402
import dd_progression  # noqa: E402
import dd_quest  # noqa: E402
import dd_rewards  # noqa: E402
import ddbridge  # noqa: E402
import login  # noqa: E402
import rpc  # noqa: E402
import server  # noqa: E402

STATS = Path(os.environ.get('DD_TEST_STATS', '')) if os.environ.get('DD_TEST_STATS') else None


def response(xml):
    return ET.fromstring(xml).find('response')


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class DiamondDynasty(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.game_dir = make_game(Path(self.tmp.name) / 'install')
        stats = self.game_dir / 'game' / 'romfs' / 'FRONTEND' / 'STATS'
        stats.mkdir(parents=True)
        for f in STATS.glob('*.BIN'):
            shutil.copy2(f, stats / f.name)
        self.data = self.game_dir / 'profile' / 'offline-packages'
        self.start()

    def start(self, settings=None):
        ddbridge.ROSTERS.clear()
        settings = {'enabled': True, **(settings or {})}    # Diamond Dynasty is off unless turned on
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / 'dd-settings.json').write_text(json.dumps(settings), encoding='utf-8')
        self.srv, cert_file = server.start(self.game_dir / 'game' / 'romfs', self.data)
        threading.Thread(target=self.srv.serve, daemon=True).start()
        self.game = Game(self.srv.port, cert_file)
        self.s = self.game.log_in()
        self.rid = 0

    def tearDown(self):
        self.game.close()
        self.srv.close()
        self.tmp.cleanup()

    def call(self, service, **params):
        self.rid += 1
        return response(self.game.call(self.s, self.rid, service, params))

    def tell_xp(self, difficulty, *kinds):
        """What the game counts itself, by its numbers (dd_gameplay_xp.POINTS), after a half-inning or a game."""
        body = codec.Writer().vector(kinds, lambda writer, kind: writer.raw(
            struct.pack('<iQ6B', kind, 5, difficulty, 1, 3, 3, 0, 0)))
        answer = codec.Reader(self.game.exchange(self.s, codec.encode_message(
            0xCB3895AE, body.u64(5).u64(0).string('a session').bytes()), 0x761093DB))
        return [answer.u32() for _ in range(6)][0], answer.bool(), answer.u64(), answer.done()

    def make_team(self):
        self.assertIsNotNone(ddbridge.DD, 'Diamond Dynasty did not load')
        self.call('arena_team.check_arena_state')
        self.assertEqual(self.call('arena_team.create', name='Cascadia', location='Seattle',
                                   abbreviation='CAS').find('arena_team').get('id'), '10001')

    def test_loads_the_install_roster(self):
        self.assertIsNotNone(ddbridge.DD)
        self.assertGreater(len(ddbridge.DD.cards), 700)
        self.assertEqual(len(ddbridge.DD.clubs), 30)

    def test_a_new_team_gets_a_starting_squad(self):
        self.make_team()
        lineup = self.call('arena_squad.view_lineup')
        self.assertGreaterEqual(len(list(lineup.iter())), 26)
        self.assertIsNotNone(self.call('arena.enter'))
        cpu = self.call('arena_team.view_cpu_teams')
        self.assertGreater(len(list(cpu.iter())), 30)
        self.assertTrue((self.data / 'dd-state.json').is_file())

    def test_the_team_survives_a_restart(self):
        self.make_team()
        self.game.close()
        self.srv.close()
        self.start()
        self.assertTrue(ddbridge.DD.has_team)
        self.assertEqual(ddbridge.DD.state['team']['name'], 'Cascadia')

    def test_the_last_games_park_and_weather_come_back(self):
        chosen = '{"stadium":54,"broadcastTheme":1,"retractableRoof":1,"timeOfYear":4,"timeOfDay":3,"cloudCover":0}'
        self.assertEqual(len(self.call('player.get_player_settings')), 0)               # no team yet
        self.make_team()
        self.assertEqual(self.call('player.get_player_settings').find('player').get('settingsJson'), '')
        self.call('player.set_player_settings', data=chosen.replace('"', '\\"'))         # as the title writes it
        self.game.close()
        self.srv.close()
        self.start()
        self.assertEqual(self.call('player.get_player_settings').find('player').get('settingsJson'), chosen)

    def test_road_to_the_show_packs_stay_road_to_the_show(self):
        self.make_team()
        rtts = self.call('inventory.view_packs', care_packages_only=True, view_mode='RTTS')
        names = [i.get('name') for i in rtts.iter('item')]
        self.assertEqual(names, ['Silver Equipment Pack', 'Gold Equipment Pack', 'Diamond Equipment Pack'])
        opened = self.call('inventory.open_pack', item_id=int(rtts.find('items/item').get('id')))
        self.assertEqual(opened.find('items/item').get('type_id'), '2')        # an equipment item
        self.assertEqual(len(list(self.call('inventory.view_packs', view_mode='RTTS').iter('item'))), 2)

    def test_inventory_lists_equipment_and_cards(self):
        self.make_team()
        ids = {int(i.get('id')) for i in self.call('inventory.view').find('items')}
        self.assertIn(46885, ids)                                    # the install's own RTTS item
        self.assertTrue(ids & set(ddbridge.DD.cards))                # the starting squad's cards

    def test_the_page_after_a_road_to_the_show_game(self):
        """It brings that game's packs, and shows the XP path once there is a Diamond Dynasty team."""
        self.assertEqual(len(self.call('mlb_game.view_post_game', client_mission_ids='15545')), 0)
        self.assertEqual(len(list(self.call('inventory.view_packs', view_mode='RTTS').iter('item'))), 4)
        self.make_team()
        page = self.call('mlb_game.view_post_game').find('post_game')
        self.assertEqual((page.findall('rewards/reward'), page.find('program').get('name')), ([], dd_progression.NAME))

    def test_the_tutorial_is_finished(self):
        """At any other step, which every arena_team tells anew, Open Packs hangs on a choice pack."""
        self.make_team()
        tasks = self.call('arena_tutorial.get_user_progress').find('dd_tutorial_tasks')
        steps = {len(tasks), int(tasks.get('current_step')),
                 int(self.call('arena_team.view', player_id=10001).find('arena_team').get('onramp_step'))}
        self.assertEqual(steps, {dd.TUTORIAL_STEPS})

    def test_every_mode_moves_the_path_on(self):
        self.make_team()
        path = lambda: dd_progression.current(ddbridge.DD.state).get('xp', 0)          # noqa: E731
        # Three outs, a strikeout and four batters on Veteran, as the game showed it in a Moment: 350.
        self.assertEqual(self.tell_xp(5, 15, 15, 15, 13, 14, 14, 14, 14), (350, True, 0, True))
        self.assertEqual(path(), 350)
        # Striking out three times on Rookie costs 45, the next hits make up for it first; no level is reached twice.
        self.assertEqual((self.tell_xp(4, *[6, 7] * 3)[0], path()), (305, 350))
        self.assertEqual((self.tell_xp(4, 6, 0)[0], path()), (370, 370))
        self.assertEqual((self.tell_xp(9)[0], path()), (370, 370))
        self.assertEqual(self.tell_xp(4, 26, 27, -1)[0], 360)                          # kinds that nobody knows

    def test_an_unreadable_game_report_is_kept_and_still_answered(self):
        self.make_team()
        self.rid += 1
        body = self.game.exchange(self.s, codec.encode_message(
            rpc.MSG_SERVICE_REQUEST, rpc.encode_service_request(self.rid, 'mlb_game.create', {'game_type': 'ARENA'},
                                                                blobs={'game_data': b'\x01not a report'})),
            rpc.MSG_SERVICE_RESPONSE)
        self.assertTrue(rpc.check_response_xml(rpc.decode_service_response(body)['xml'])[0])
        self.assertEqual(len(list((self.data / 'dd-game-reports').glob('*.bin'))), 1)

    def test_rosters_are_seeded_into_the_cache_storage(self):
        cache = self.game_dir / 'profile' / 'cache' / '0'
        self.game.close()
        self.srv.close()
        cache.mkdir(parents=True, exist_ok=True)
        self.start()
        names = sorted(p.name for p in cache.glob('*_ROSTERS.zip'))
        self.assertEqual(names, sorted(f'{p}_{k}.zip' for p in ('OfflinePlayer', 'Player', 'User')
                                       for k in ('LIVE_ROSTERS', 'DEFAULT_ROSTERS')))
        import hashlib
        offer = self.call('content_update.latest', content_update_type='LIVE_ROSTERS').find('content_update')
        self.assertEqual(offer.get('md5'), hashlib.md5((cache / 'OfflinePlayer_LIVE_ROSTERS.zip').read_bytes()).hexdigest())
        self.assertEqual(len(self.call('content_update.latest', content_update_type='RTTS')), 0)
        cfg = self.game_dir / 'mlb.cfg'                       # the game names its files after the player
        cfg.write_text((cfg.read_text() if cfg.exists() else '') + '\nMLB_NICKNAME=Rad Insky\n')
        self.game.close()
        self.srv.close()
        self.start()
        self.assertTrue((cache / 'Rad%20Insky_LIVE_ROSTERS.zip').exists())
        self.assertEqual([ddbridge.cache_name(name) for name in ('Señor', '100% me')], ['Seor', '100%25%20me'])

    def test_rosters_are_never_offered_for_download(self):
        # Test build 29: downloads crash Fastball 0.2.1 (SocketExempt), so roster_download is no longer a setting.
        self.game.close()
        self.srv.close()
        self.start({'roster_download': True})
        offer = self.call('content_update.latest', content_update_type='DEFAULT_ROSTERS').find('content_update')
        self.assertFalse((offer.get('content_url') or '').startswith('http://127.0.0.1:'))

    def test_off_in_the_settings(self):
        self.game.close()
        self.srv.close()
        self.start({'enabled': False})
        self.assertIsNone(ddbridge.DD)
        self.assertFalse(ddbridge.ROSTERS)
        self.assertEqual(len(self.call('arena_team.check_arena_state')), 0)    # answered empty, as before
        self.assertEqual(len(self.call('content_update.latest', content_update_type='LIVE_ROSTERS')), 0)

    def test_max_stubs_stays_max_after_buying(self):
        self.game.close()
        self.srv.close()
        self.start({'max_stubs': True})
        self.make_team()
        self.assertEqual(self.call('universal_profile.view_currency').find('wallet').get('currency'), '9999999')
        shop = self.call('show_shop_product.view')
        product = next(iter(shop.iter('product')), None)
        if product is not None:
            self.call('show_shop_product.buy', product_id=int(product.get('id')), quantity=1)
            self.assertEqual(self.call('universal_profile.view_currency').find('wallet').get('currency'), '9999999')
        self.game.close()
        self.srv.close()
        self.start({})
        self.assertNotEqual(self.call('universal_profile.view_currency').find('wallet').get('currency'), '9999999')

    def test_roster_download_when_on(self):
        self.game.close()
        self.srv.close()
        self.start({'roster_download': True, 'roster_url': 'https'})
        offer = self.call('content_update.latest', content_update_type='LIVE_ROSTERS').find('content_update')
        url = offer.get('content_url')
        self.assertTrue(url.endswith('/content/LIVE_ROSTERS.zip'))
        raw = self.game.connect()
        raw.sendall(b'GET /content/LIVE_ROSTERS.zip HTTP/1.1\r\nHost: production.mlb26.mlbtheshow.net\r\n\r\n')
        got = b''
        while chunk := raw.recv(65536):
            got += chunk
        head, _, body = got.partition(b'\r\n\r\n')
        self.assertIn(b'200 OK', head)
        self.assertEqual(len(body), int(offer.get('size')))
        import hashlib
        self.assertEqual(hashlib.md5(body).hexdigest(), offer.get('md5'))
        self.assertEqual(len(self.call('content_update.latest', content_update_type='RTTS')), 0)


class MiniSeasonSchedule(DiamondDynasty):
    def test_days_say_how_many_games_they_have(self):
        """The title looks for the opponent, and with it the club's logo, among num_games games of a day."""
        self.make_team()
        days = self.call('arena_mini_season.enter', run_id='1', game_length='3').findall('mini_season/schedule/day')
        self.assertEqual({(day.get('num_games'), len(day)) for day in days}, {('4', 4)})

    def test_the_time_played(self):
        """The title counts the seconds itself and tells them the next time that it asks for the season."""
        self.make_team()
        self.call('arena_mini_season.enter', run_id=34100, start_new=1, game_length=3, season_length=7)
        self.call('arena_mini_season.enter', run_id=34100, time_delta=1500)
        season = self.call('arena_mini_season.enter', run_id=34100, time_delta='700').find('mini_season')
        self.assertEqual(season.get('time_played'), '2200')
        tile = next(row for row in self.call('arena_mini_season.view_challenges').iter('challenge')
                    if row.get('run_id') == '34100')
        self.assertEqual(tile.get('seconds_played'), '2200')
        again = self.call('arena_mini_season.enter', run_id=34100, start_new=1, game_length=3, season_length=7)
        self.assertEqual(again.find('mini_season').get('time_played'), '0')

    def test_the_opponents_hands(self):
        self.make_team()
        squads = self.call('arena_mini_season.enter', run_id='1', game_length='3').findall('squads/squad')
        rows = [row for squad in squads for row in (*squad.findall('lineup/item'), *squad.findall('rotation/item'))]
        self.assertGreater(len(rows), 90)
        self.assertLessEqual({(row.get('bat_hand'), row.get('throw_hand')) for row in rows},
                             {(bat, throw) for bat in 'LRS' for throw in 'LRS'})

    def test_the_loading_page_has_both_clubs(self):
        """The title looks for its starters in these cards by roster ID. Both sides of a season's game carry the user's
        team ID: it's the squad types that tell them apart."""
        self.make_team()
        for identifier, country, last in ((1, 0, 7), (34800, 13, 19)):
            self.call('arena_mini_season.enter', run_id=identifier, start_new=1, game_length=3,
                      team_replace_index=country)
            for slot in (1, last):
                teams = [[(row.get('roster_player_id'), row.get('rwdh_ord')) for row in
                          self.call('arena_team.view', squad_type=6 + club, mini_run_id=identifier,
                                    mini_cpu_idx=club).iter('arena_player')] for club in (slot, 0)]
                page = self.call('arena_squad.get_loading_screen', mini_run_id=identifier, home_team_id=10001,
                                 away_team_id=10001, home_squad_type=6 + slot, away__squad_type=6)
                rows = [row.get('roster_player_id') for row in page.findall('cards/player')]
                self.assertEqual(sorted(rows), sorted(player for team in teams for player, _ in team))
                self.assertEqual([len(team) for team in teams], [26, 26])
                starters = {player for team in teams for player, order in team if order is not None}
                self.assertLessEqual(starters, set(rows[:28]))

    def test_clubs_have_their_own_ballparks(self):
        """The title's ballparks 40 to 46 are London, Tokyo, Liechtenstein, Seoul, Cairo, Lima and New Orleans."""
        self.make_team()
        teams = self.call('arena_mini_season.enter', run_id='1', game_length='3').findall('mini_season/team')
        self.assertEqual({team.get('location'): team.get('stadiumId') for team in teams if team.get('index') != '0'},
                         {'London': '40', 'Tokyo': '41', 'Liechtenstein': '42', 'Seoul': '43', 'Cairo': '44',
                          'Lima': '45', 'New Orleans': '46'})


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class Storylines(DiamondDynasty):
    def page(self):
        return self.call('storylines_main.view', storyline_group_id=10064).find('storylines')

    def episodes(self, line):
        from dd_storylines_catalog import MISSIONS
        return [int(row.get('episode_status')) for row in self.page().iter('episode')
                if MISSIONS[int(row.get('id'))][0] is line]

    def play(self, mission, won=True, game=None, outcome='FINISHED'):
        """A level's result as the title sends it: a total for each goal, by its place."""
        from dd_storylines_catalog import MISSIONS
        _, _, level = MISSIONS[mission]
        totals = dict(winning_totals=[dict(id=index, value=count, success=int(won))
                                      for index, (_, count) in enumerate(level.wins)],
                      losing_totals=[dict(id=index, value=0, success=0) for index in range(len(level.limits))])
        return self.call('singles_mission.score_post', mission_id=mission, game_id=-1, game_uuid=game or str(uuid.uuid4()),
                         game_state=outcome, data=json.dumps(totals).replace('"', '\\"')
                         ).find('SinglesMissionProgress').get('state')

    def test_every_club_has_its_own_logo(self):
        import dd_storylines_catalog as catalog
        logos = {club.abbreviation: club.logo for club in vars(catalog).values()
                 if isinstance(club, catalog.Club) and not club.majors}
        # LOGO1.TEX names the title's numbers from 95 on.
        self.assertEqual(logos, dict(HIL=95, CAG=96, KCM=97, KAN=98, BIR=101, HOM=102, PIT=103, NWK=104, IND=105,
                                     DET=106, STL=107, BAL=109))
        self.assertEqual([club.logo for club in (catalog.BROWNS, catalog.NEW_YORK, catalog.DODGERS)], [110, 110, 27])

    def test_opens_without_a_team(self):
        from dd_storylines_catalog import STORYLINES
        self.assertEqual(self.call('storylines.list_groups').find('.//storyline_group').get('intro_watched'), '0')
        film = self.call('storylines_video.view', storyline_group_id=10064, storyline_id=0, episode_id=0, video_type=0)
        self.assertEqual(film.find('storyline_group').get('intro_video'), 'NLBS4_INTRO')
        self.call('storylines_video.complete', mission_id=film.find('storyline_group').get('intro_mission_id'))
        self.assertEqual(self.call('storylines.list_groups').find('.//storyline_group').get('intro_watched'), '1')
        page = self.page()
        self.assertEqual([len(page.findall(tag)) for tag in ('storyline', 'accolade_card', 'captain_card')],
                         [len(STORYLINES)] * 2 + [1])
        for line, row in zip(STORYLINES, page.findall('storyline')):
            self.assertEqual(self.episodes(line), [0] + [1] * 6)
            films = self.call('storylines_video.view', storyline_group_id=10064, storyline_id=line.id,
                              episode_id=line.mission(1), video_type=3).find('storyline')
            # The title plays the list, then the one that ends the storyline.
            played = [film.get('episode_video') for film in films.iter('episode')] + [films.get('storyline_video')]
            self.assertEqual(played, [f'{line.film}{number}' for number in range(1, 5)])
            self.assertEqual([film.get('video') for film in row.findall('episode') if film.get('video')], played[:3])
        self.make_team()
        self.assertEqual(self.page().get('intro_watched'), 'true')

    def test_a_won_level_can_be_played_again(self):
        # games_completed is the place of the next game: 1 would be past the only one (dd_moments.result).
        from dd_storylines_catalog import STORYLINES
        self.make_team()
        level = STORYLINES[0].mission(1)
        self.assertEqual(self.play(level), '4')
        for route in ('singles_mission.view_progress', 'storylines.view_progress'):
            row = self.call(route, mission_ids=level).find('SinglesMissionProgress/Mission')
            self.assertEqual((row.get('state'), row.get('games_completed')), ('4', '0'))

    def test_its_cards_have_no_club(self):
        # The title draws a logo for any number from 0 on, and on this page that closes it (dd_affinity.club_fields).
        page = self.page()
        self.assertEqual({(card.get('team_id'), card.get('is_fa')) for tag in ('accolade_card', 'captain_card')
                          for card in page.iter(tag)}, {('-1', '1')})

    def test_every_level_can_be_played(self):
        from dd_storylines_catalog import MISSIONS, STORYLINES
        rows = list(self.call('singles_mission.view_missions',
                              set_ids=','.join(str(line.id) for line in STORYLINES)).iter('SinglesMission'))
        self.assertEqual([int(row.get('Id')) for row in rows], list(MISSIONS))
        # The title asks for the situations without saying which.
        starts = {row.get('id'): json.loads(row.get('data'))
                  for row in self.call('singles_mission.view_situations').iter('Situation')}
        for row in rows:
            line, _, level = MISSIONS[int(row.get('Id'))]
            # The scoreboard's clubs: without them the title closes, and it knows none above 110 that is one of these.
            logos = [row.get('UserLogoIds'), row.get('OppLogoIds')]
            self.assertEqual(logos, [str(level.club.logo), str(level.rival.logo)])
            self.assertTrue(all(0 < int(logo) <= 110 for logo in logos), level.name)
            game, = json.loads(row.get('PerGameOptions'))['OptionsList']
            user, start = game['UsersTeamData'], game['StartingSituationData']
            pitches = user['PlayerLocation'] == 1
            sides = [self.call('singles_mission.view_teams', team_ids=team['TeamId'])
                     for team in (user, game['OpponentTeamData'])]
            self.assertEqual(self.call('raids.start_node').find('raid').get('started'), '1')
            men = [list(side.iter('arena_player')) for side in sides]
            self.assertEqual([len(side) for side in men], [26, 26])
            self.assertEqual(len({man.get('roster_player_id') for side in men for man in side}), 52, level.name)
            for side in men:
                self.assertEqual(sorted(int(man.get('rwdh_pos')) for man in side if man.get('rwdh_pos')),
                                 list(range(1, 10)))
            star = next(man for man in men[0] if (man.get('pitching_role') == '1' and man.get('pitching_position') == '0'
                                                  if pitches else man.get('rwdh_ord') == '0'))
            self.assertTrue(line.player.endswith(star.get('last_name')), star.get('name'))
            self.assertEqual((user['isPlayerLock'], user['Player'], user['isFieldingOn']), (True, 0, level.role == 'field'))
            scene = starts[row.get('Id')]
            self.assertEqual([start[base] >= 0 for base in ('firstBase', 'secondBase', 'thirdBase')],
                             [scene[base] for base in ('runnerOnFirst', 'runnerOnSecond', 'runnerOnThird')])
            self.assertEqual([scene[key] for key in ('inning', 'outs', 'scoreUser', 'scoreCPU', 'userIsHome')],
                             [level.inning, level.outs, *level.score, not level.road])
            batting = pitches or user['isFieldingOn']                            # whose turn it is: the other team's
            self.assertEqual(scene['inningIsTop'], batting != level.road, level.name)
            for side, club in zip(sides, (level.club, level.rival)):
                team = side.find('arena_team')
                self.assertEqual((team.get('jersey_team_id'), team.get('name')), (str(club.team), club.name))
                self.assertIn(int(team.get('jersey_index')), (club.home, club.away))

    def test_has_the_live_games_numbers(self):
        """The announcers and the levels that the title stages itself go by the number."""
        from dd_storylines_catalog import MISSIONS, STORYLINES
        self.assertEqual(sorted(MISSIONS), list(range(12367, 12437)))
        self.assertEqual({line.id: (line.player, line.mission(1)) for line in STORYLINES}, {
            10311: ('Roy Campanella', 12367), 10312: ('Mule Suttles', 12374), 10313: ('Pop Lloyd', 12381),
            10314: ('Pete Hill', 12388), 10315: ('Peanut Johnson', 12395), 10316: ('Willie Wells', 12430),
            10317: ('Smokey Joe Williams', 12409), 10318: ('Ted Radcliffe', 12416), 10319: ('Willard Brown', 12423),
            10320: ('Ray Dandridge', 12402)})
        self.assertEqual({number: level.spot for number, (_, _, level) in MISSIONS.items() if level.spot is not None},
                         {12376: 6, 12391: 7, 12398: 9, 12399: 0, 12413: 9, 12417: 1, 12418: 9, 12419: 9, 12422: 9})

    def test_whom_the_announcers_name(self):
        import dd_storylines
        from dd_storylines_catalog import MISSIONS
        dd_ = ddbridge.DD

        def men(mission):
            """((his club's order, its pitcher), (the other's, its pitcher))"""
            line, _, level = MISSIONS[mission]
            return [([cards[item].last for item, _ in squad['lineup']], cards[squad['starters'][0]])
                    for cards, squad in dd_storylines.teams(dd_, line, level)]

        for mission, pitcher in {12368: 'Day', 12379: 'Matlock', 12384: 'Ruth', 12392: 'Méndez', 12406: 'Paige',
                                 12428: 'Newhouser', 12432: 'Foster'}.items():
            arm = men(mission)[1][1]
            self.assertEqual((arm.last, arm.position), (pitcher, 0))
        for mission, first in ((12370, 'Robinson'), (12414, 'Stearnes')):
            self.assertEqual(men(mission)[1][0][0], first)
        line, _, level = MISSIONS[12407]
        self.assertEqual(men(12407)[0][0][dd_storylines.on_base(line, level)[3]], 'Day')        # leads from third
        line, _, level = MISSIONS[12389]                # he is on first himself, and the next one bats
        game, = json.loads(dd_storylines.options(12389, line, level))['OptionsList']
        start = game['StartingSituationData']
        self.assertEqual((start['firstBase'], start['userCurrentBatter'], game['UsersTeamData']['isBaserunningOn']),
                         (0, 1, True))
        curves = men(12397)[0][1].attributes[72:78]
        self.assertEqual(curves, bytes([dd.PITCH_TYPES['Curveball']]) + b'\xff' * 5)
        names = [card.last for majors in (False, True) for card in dd_storylines.extras(dd_, majors)]
        self.assertEqual((names, len(set(names))), (dd_storylines.LAST_NAMES, 100))

    def test_levels_open_one_after_the_other(self):
        from dd_storylines_catalog import SUTTLES
        first, second, third = (SUTTLES.mission(number) for number in (1, 2, 3))
        self.assertEqual(self.play(first, won=False), '0')
        self.assertEqual(self.episodes(SUTTLES), [0, 1, 1, 1, 1, 1, 1])
        self.assertEqual(self.play(first, outcome='QUIT'), '0')
        self.assertEqual(self.play(first, game='00000000-0000-4000-8000-000000000001'), '4')
        self.assertEqual(self.play(first, game='00000000-0000-4000-8000-000000000001'), '4')     # sent again
        self.assertEqual(self.episodes(SUTTLES), [2, 0, 1, 1, 1, 1, 1])
        self.assertEqual(sum(ddbridge.DD.state['owned_items'].values()), 1)                     # its prize
        self.call('storylines.skip_episode', episode_id=second)
        self.assertEqual(self.episodes(SUTTLES), [2, 3, 0, 1, 1, 1, 1])
        progress = self.call('storylines.view_progress', mission_ids=f'{first},{second}')
        self.assertEqual([(row.get('state'), row.get('attempts')) for row in progress.iter('Mission')],
                         [('4', '3'), ('2', '0')])
        after = self.call('storylines_postgame.view', storyline_id=SUTTLES.id, episode_id=first)
        self.assertEqual(after.find('.//next_episode').get('id'), str(second))
        self.assertIsNotNone(after.find('.//episode_item_reward'))
        self.assertEqual(self.play(second), '4')                                                # after all
        self.assertEqual(self.play(third), '4')
        self.assertEqual(self.episodes(SUTTLES), [2, 2, 2, 0, 1, 1, 1])

    def test_cards_for_the_player_and_the_captain(self):
        from dd_storylines_catalog import BEGINNING, CAPTAIN
        cards = [dd_rewards.resolve(ddbridge.DD, reward.value) for reward in (*(line.card for line in BEGINNING), CAPTAIN)]
        owned = lambda: [ddbridge.DD.state['owned_items'].get(str(card), 0) for card in cards]
        for index, line in enumerate(BEGINNING, 1):
            for number in range(1, 7):
                self.play(line.mission(number))
            self.call('storylines_postgame.complete', storyline_id=line.id)      # one level is missing
            self.assertEqual(owned(), [1] * (index - 1) + [0] * (6 - index))
            self.play(line.mission(7))
            crowned = [self.call('storylines_postgame.complete', storyline_id=line.id).find('storyline')
                       .get('storyline_group_complete') for _ in range(2)]
            self.assertEqual(crowned, ['true' if index == 4 else 'false', 'false'])
            self.assertEqual(owned(), [1] * index + [0] * (4 - index) + [int(index == 4)])
        page = self.page()
        self.assertEqual((page.get('completed_storylines'), page.get('all_storylines_complete')), ('4', '1'))
        self.assertEqual({row.get('complete') for row in page.iter('required_storyline')}, {'1'})

    def test_a_park_from_a_level(self):
        from dd_storylines_catalog import CAMPANELLA
        self.srv.close()
        self.start({'unlock_all_stadiums': False})
        self.make_team()
        for number in range(1, 8):
            self.play(CAMPANELLA.mission(number))
        parks = self.call('arena_buy_stadiums.unlocked_stadiums', player_id=1).find('stadiums')
        self.assertEqual([park.get('id') for park in parks], ['82'])             # Terrapin Park

    def test_pays_what_the_live_game_does(self):
        """Five items, XP and Stubs for each storyline (NGL_REWARDS_*); the other uniforms are in the choice packs."""
        import dd_cosmetics
        from dd_storylines_catalog import STORYLINES, UNIFORM_CHOICE
        rewards = [reward for line in STORYLINES for reward in line.prizes]
        self.assertEqual([sum(reward.kind == kind for reward in rewards) for kind in ('xp', 'stubs', 'pack', 'item')],
                         [10, 10, 5, 45])
        (_, choice), = dd_rewards.PACK_RULES[UNIFORM_CHOICE.value].rounds
        items = {reward.value for reward in (*rewards, *choice) if reward.kind == 'item'}
        pictures = {dd_economy.ITEMS[item][3] or dd_economy.ITEM_PRESENTATION[item]['texture_name_lg'] for item in items}
        self.assertEqual(len(pictures), 62)                                      # none of them twice
        self.assertEqual({picture for picture in pictures if picture.startswith('UNI_')},
                         {picture for _, picture, _ in dd_cosmetics.NEGRO_LEAGUES.values()})
        self.assertEqual([sum(picture.startswith(stem) for picture in pictures) for stem in ('ICON_NLB_', 'STADIUM_')],
                         [13, 11])

    def test_the_page_after_a_level_has_its_reward(self):
        """The title takes the row from the level's rules as it knew them before the game, and an item's picture and
        those of XP and Stubs from the page."""
        from dd_storylines_catalog import HILL, UNIFORM_CHOICE
        self.make_team()

        def rules(number):
            return self.call('singles_mission.view_missions', set_ids=HILL.id).findall('.//SinglesMission')[number - 1]

        def pays(number):
            row = rules(number)
            return tuple(int(row.get(key)) for key in ('RewardsXp', 'RewardsStubs', 'RewardsItemQty'))

        expected = {1: (0, 0, 1), 2: (1500, 0, 0), 5: (0, 500, 0), 6: (0, 0, 1)}
        self.assertEqual({number: pays(number) for number in expected}, expected)
        self.assertEqual([rules(number).find('item').get('type_id') for number in (1, 3, 6)], ['7', '7', '6'])
        self.assertIsNone(rules(2).find('item'))
        for number in range(1, 8):
            self.play(HILL.mission(number))
            page = self.call('storylines_postgame.view', storyline_id=HILL.id, episode_id=HILL.mission(number)
                             ).find('.//current_episode')
            self.assertEqual((page.get('xp_texture'), page.get('stubs_texture')),
                             ('ICON_XP_256X256', 'ICON_STUB_256X256'))
            self.assertEqual(page.find('episode_item_reward') is None, number in (2, 5))
            self.assertEqual((pays(number), rules(number).find('item')), ((0, 0, 0), None))
        state = ddbridge.DD.state
        self.assertEqual((state['program_stubs'], state['progression']['xp']), (500, 1500))
        self.assertIn(UNIFORM_CHOICE.value, [pack['product'] for pack in state['packs'].values()])
        self.play(HILL.mission(2))                                               # nothing for a second time
        self.assertEqual(ddbridge.DD.state['progression']['xp'], 1500)

    def test_a_level_won_before_its_reward_was_known_pays_later(self):
        from dd_storylines_catalog import HILL
        self.make_team()
        dd = ddbridge.DD
        dd.save(dict(dd.state, storylines=dict(levels={str(HILL.mission(5)): dict(state=2, attempts=1, won=True)})))
        self.assertEqual(self.play(HILL.mission(5)), '4')
        self.assertEqual(dd.state['program_stubs'], 500)


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class MomentGoals(DiamondDynasty):
    BATTING = {'H', 'R', 'RBI', 'TB', 'XBH', 'HR', '2B', '3B', 'SB', 'CS', 'K', 'WALKS', 'HBP', 'OB', 'ASSISTS', 'PUTOUT'}
    OTHERS = {'HITS', 'RUNS', 'ER', 'K', 'WALK', 'HBP', 'IP', 'HR', 'USER WIN'}

    def setUp(self):
        super().setUp()
        import dd_moments_catalog
        self.catalog = dd_moments_catalog
        self.make_team()

    def find(self, program, name=None):
        return next(moment for moment in self.catalog.MOMENTS.values()
                    if moment.program.name == program and name in (None, moment.task.name))

    def play(self, moment, outcome='FINISHED', game=None, reached=True):
        """Start a Moment and send its result: the state that the title gets."""
        self.call('singles_mission.view_teams', team_ids=moment.number * 10 + 1)
        totals = dict(winning_totals=[dict(id=index, value=count, success=1) for index, (_, count) in
                                      enumerate(moment.scene.goals if reached else ())],
                      losing_totals=[dict(id=index, value=0, success=0) for index in range(len(moment.scene.limits))])
        return self.call('singles_mission.score_post', mission_id=moment.number, game_id=-1,
                         game_uuid=game or str(uuid.uuid4()), game_state=outcome,
                         data=json.dumps(totals).replace('"', '\\"')).find('SinglesMissionProgress').get('state')

    def test_the_page_after_one(self):
        """The game's own XP reaches the first level of the path in it."""
        first = dd_progression.LEVELS[0][0]
        self.tell_xp(4, *[4] * (first // 150 - 1))
        moment = self.find('Retro World Series Program')
        self.call('singles_mission.view_teams', team_ids=moment.number * 10 + 1)
        self.call('program.all_progress')
        self.tell_xp(4, 4)
        self.play(moment)
        self.tell_xp(4, 3, 14)
        page = self.call('mlb_game.view_post_game').find('post_game')
        path = page.find('program')
        self.assertEqual((page.get('earned_tickets'), path.get('ticket_earned'), path.get('current_level')),
                         ('265', str(first + 115), '1'))
        self.assertEqual([row.get('level') for row in path.findall('xp_reward')], list('23456789'))     # to come
        reward, = page.findall('rewards/reward')
        self.assertEqual((reward.get('name'), reward.get('source_name')),
                         (dd_progression.label(dd_progression.LEVELS[0][1][0]), dd_progression.NAME))
        # The page asks for the programs too, and is there again after the reward wheel.
        self.call('program.all_progress')
        page = self.call('mlb_game.view_post_game').find('post_game')
        self.assertEqual((page.get('earned_tickets'), len(page.findall('rewards/reward'))), ('265', 1))
        self.call('program.all_progress')
        # The next game has only its own, and so has one of another mode, which reports nothing here.
        self.call('program.all_progress')
        self.tell_xp(4, 4)
        self.play(self.find('Retro World Series Program'), outcome='QUIT')
        self.assertEqual(self.call('mlb_game.view_post_game').find('post_game').get('earned_tickets'), '150')
        self.call('program.all_progress')
        self.call('program.all_progress')
        self.tell_xp(4, 3)
        page = self.call('mlb_game.view_post_game').find('post_game')
        self.assertEqual((page.get('earned_tickets'), page.findall('rewards/reward')), ('100', []))
        self.assertIsNone(self.call('mlb_game.view_post_game2').find('post_game'))

    def test_the_bar_on_that_page(self):
        """The title's own sums (main+0xb9d2c0): the bar ends where the path stands, and each level but the very first is
        told."""
        starts = [0, *(threshold for threshold, _ in dd_progression.LEVELS)]
        for before, xp, level, ups in ((0, 350, 0, 0), (2850, 3115, 1, 0), (3115, 4000, 1, 0), (7000, 7600, 2, 1),
                                       (7000, 13000, 3, 2), (2000, 8000, 2, 1), (384000, 386000, 44, 1)):
            rows = dd_progression.level_starts(before, xp)
            above = lambda value: next(index for index, start in enumerate(rows) if value < start)
            self.assertEqual((len(rows), above(xp) - 1, rows[level], rows[level + 1]),
                             (len(starts), level, starts[level], starts[level + 1]))
            self.assertEqual(level - above(before) if before < rows[level] else 0, ups)

    def test_the_title_knows_and_counts_them(self):
        rows = [row for number in self.catalog.SETS
                for row in self.call('singles_mission.view_missions', set_ids=number).iter('SinglesMission')]
        self.assertEqual(len(rows), len({row.get('Id') for row in rows}))
        self.assertGreater(len(rows), 700)
        for row in rows:
            for key, combine in (('WinningCriteriaDetail', 0), ('LosingCriteriaDetail', 1)):
                goals = json.loads(row.get(key))
                self.assertEqual(goals['stat_binder'], combine)                  # all of the goals, any of the limits
                self.assertEqual([goal['id'] for goal in goals['stat_conditions']],
                                 list(range(len(goals['stat_conditions']))))     # one total for each id
                for goal in goals['stat_conditions']:
                    self.assertIn(goal['field'], self.BATTING if goal['mode'] == 'batting' else self.OTHERS)
            game, = json.loads(row.get('PerGameOptions'))['OptionsList']
            if 'USER WIN' in row.get('WinningCriteriaDetail'):
                self.assertEqual(game['DurationData'], {'Type': 'game', 'Value': 1})
            # The scoreboard finds the countries' logos only in a game of this type.
            abroad = self.catalog.MOMENTS[int(row.get('Id'))].rival is None
            self.assertEqual((row.get('SpecialTeamType'), *(95 <= int(row.get(side)) <= 114
                                                            for side in ('UserLogoIds', 'OppLogoIds'))),
                             ('1', True, True) if abroad else ('0', False, False))

    def test_the_menu_leads_to_every_one(self):
        """Themed, Spotlight, Player and Team Affinity; a set for each program with Moments."""
        ids = self.call('singles_mission.get_groups_list', raid_groups=0).find('SinglesMissionGroups').get('ids')
        groups = self.call('singles_mission.view_groups', group_ids=ids).findall('SinglesMissionGroups/Group')
        self.assertEqual([row.get('name') for row in groups],
                         ['Themed Programs', 'Spotlight Programs', 'Player Programs', 'Team Affinity'])
        sets = self.call('singles_mission.view_sets', group_ids=ids).findall('SinglesMissionGroup/Set')
        self.assertEqual({row.get('Id') for row in sets}, {str(number) for number in self.catalog.SETS})
        self.assertEqual(sum(int(row.get('NumGames')) for row in sets), len(self.catalog.MOMENTS))

    def test_the_starts_are_also_asked_for_without_numbers(self):
        """The pages want those of the Moments they show, and get the Storylines' with them."""
        import dd_storylines
        chosen = next(iter(self.catalog.SETS))
        self.call('singles_mission.view_missions', set_ids=chosen)
        for route in ('singles_mission.view_situations', 'arena_tutorial.singles_mission.view_situations'):
            found = [int(row.get('id')) for row in self.call(route).findall('Situation')]
            self.assertEqual(set(found) - set(dd_storylines.MISSIONS),
                             {moment.number for moment in self.catalog.SETS[chosen]}, route)

    def test_the_card_plays_in_his_club(self):
        moment = next(moment for moment in self.catalog.MOMENTS.values() if moment.scene.actor and moment.rival is not None
                      and (actor := self.catalog.actor(ddbridge.DD, moment.scene)) and actor.position
                      and not moment.scene.all_time)
        actor = self.catalog.actor(ddbridge.DD, moment.scene)
        own = self.call('singles_mission.view_teams', team_ids=moment.number * 10 + 1)
        men = own.findall('arena_players/arena_player')
        self.assertEqual((len(men), men[0].get('id')), (26, str(actor.item)))
        self.assertEqual(own.find('arena_team').get('jersey_team_id'), str(self.catalog.home(ddbridge.DD, moment)))
        other = self.call('arena_team.view_by_team', team_id=moment.rival)
        self.assertEqual(len(other.findall('.//arena_player')), 26)

    def test_no_backslash(self):
        """The title's JSON reader never comes back from one: the page of a program with a Rodríguez froze the game."""
        from dd_moments import title_json
        self.assertEqual(title_json(dict(name='José "Joe" \\ Ríos', rows=[('a"b', 1, True, None)])),
                         '{"name": "José \'Joe\' \' Ríos", "rows": [["a\'b", 1, true, null]]}')
        numbers, texts = list(self.catalog.MOMENTS), []
        for start in range(0, len(numbers), 100):
            chosen = ','.join(map(str, numbers[start:start + 100]))
            for route, key in (('singles_mission.view_situations', 'situation_ids'),
                               ('singles_mission.view_missions_by_ids', 'moment_ids')):
                texts += [value for row in self.call(route, **{key: chosen}).iter() for value in row.attrib.values()
                          if value.startswith('{')]
        self.assertGreater(len(texts), 4 * len(numbers))
        self.assertTrue(any('Rodríguez Dominates' in text for text in texts))
        self.assertFalse([text for text in texts if '\\' in text])

    def test_one_player_plays_alone(self):
        """More than one time at bat, or than half an inning on the mound, is his alone; it is his team's otherwise."""
        count = {}
        for number in self.catalog.SETS:
            for row in self.call('singles_mission.view_missions', set_ids=number).iter('SinglesMission'):
                moment = self.catalog.MOMENTS[int(row.get('Id'))]
                game, = json.loads(row.get('PerGameOptions'))['OptionsList']
                unit, length = moment.scene.length
                mode = dd_programs.goal_mode(moment.scene)
                single = self.catalog.actor(ddbridge.DD, moment.scene) is not None
                kind = mode if single and (unit == 'game' or unit == 'outs' and length > 3) else ''
                count[kind] = count.get(kind, 0) + 1
                user, goals = game['UsersTeamData'], dict(moment.scene.goals)
                self.assertEqual(
                    (user.get('isPlayerLock', False), user.get('Player'), user.get('PlayerLocation'),
                     user.get('isBaserunningOn')),
                    {'batting': (True, 0, 0, 'SB' in goals), 'pitching': (True, 0, 1, False)}.get(
                        kind, (False, None, None, None)), moment.task.name)
                if kind:
                    self.assertEqual(game['DurationData'], dict(Type='game', Value=1) if kind == 'batting' else
                                     dict(Type='innings', Value=goals['IP']))
        self.assertTrue(count['batting'] > 150 and count['pitching'] > 10 and count[''] > 400, count)

    def test_he_is_not_on_the_other_team_too(self):
        """The roster still has the men of the Trade Deadline with their old clubs."""
        who = lambda items: {ddbridge.DD.cards[int(item)].player_id for item in items}
        for name in ('Skubal to the Dodgers', 'Ward to the Mariners', 'Rutschman to the Red Sox'):
            with self.subTest(moment=name):
                moment = self.find('New Threads Trade Deadline Program', name)
                him = self.catalog.actor(ddbridge.DD, moment.scene).player_id
                squad = ddbridge.DD.clubs[moment.rival][2]
                self.assertIn(him, who(dd.ids(squad)))
                own = self.call('singles_mission.view_teams', team_ids=moment.number * 10 + 1)
                other = self.call('arena_team.view_by_team', team_id=moment.rival)
                men = [who(row.get('id') for row in team.findall('arena_players/arena_player')) for team in (own, other)]
                self.assertEqual([len(team) for team in men], [26, 26])
                self.assertEqual([him in team for team in men], [True, False])
                self.assertIn(him, who(dd.ids(squad)))              # the club itself keeps him

    def test_countries_and_the_best_of_all_time(self):
        import dd_wbc
        moment = next(moment for moment in self.catalog.MOMENTS.values() if moment.rival is None)
        country = dd_wbc.COUNTRIES[self.catalog.COUNTRIES[moment.scene.rivals[0]] - 1]
        team = self.call('singles_mission.view_teams', team_ids=moment.number * 10 + 2)
        self.assertEqual((team.find('arena_team').get('name'), len(team.findall('arena_players/arena_player'))),
                         (country.name, 26))
        moment = next(moment for moment in self.catalog.MOMENTS.values() if moment.scene.all_time)
        mine = self.call('singles_mission.view_teams', team_ids=moment.number * 10 + 1)
        self.assertEqual({row.get('id') for row in mine.findall('arena_players/arena_player')},
                         {str(item) for item in dd.ids(ddbridge.DD.active_squad())})          # the user's own squad

    def test_a_win_is_paid_once(self):
        for program, name in (('Starter Program', 'Ohtani Does it All'), ('Team Affinity', None)):
            moment = (self.find(program, name) if name else
                      next(moment for moment in self.catalog.MOMENTS.values() if moment.program.club is not None))
            points = lambda: dd_programs.saved_program(ddbridge.DD.state, moment.program).get('points', 0)
            with self.subTest(moment=moment.task.name):
                self.assertEqual(self.play(moment, 'QUIT'), '0')
                self.assertEqual(self.play(moment, reached=False), '0')
                self.assertEqual(points(), 0)
                game = str(uuid.uuid4())
                self.assertEqual(self.play(moment, game=game), '4')
                self.assertEqual(self.play(moment, game=game), '4')             # sent twice
                self.assertEqual(self.play(moment), '4')                        # played again
                self.assertEqual(points(), moment.task.points)
                progress = self.call('singles_mission.view_progress', mission_ids=moment.number)
                self.assertEqual(progress.find('SinglesMissionProgress/Mission').get('state'), '4')


class Programs(DiamondDynasty):
    """SDS's programs (dd_programs_catalog.py) and what counts for them."""

    def setUp(self):
        super().setUp()
        self.make_team()
        self.dd = ddbridge.DD

    def report(self, mine=5, theirs=3, skill=0, **stats):
        """A finished game as dd_programs.record_game gets it."""
        players = dd.ids(self.dd.active_squad())
        return dict(outcome='FINISHED', game_uuid=str(uuid.uuid4()), skills={}, progress_stats=dict(home=stats, away={}),
                    totals=dict(home=dict(runs=mine, hits=mine + 3), away=dict(runs=theirs, hits=theirs)),
                    card_stats=dict(home={str(item): {} for item in players}, away={}))

    def units(self, state, program, name):
        task = next(task for task in program.tasks if task.name == name)
        return dd_programs.saved_program(state, program).get('units', {}).get(task.key, 0) / task.scale

    def test_every_program_can_be_finished(self):
        self.assertGreater(len(dd_programs.PROGRAMS), 100)
        for program in dd_programs.PROGRAMS.values():
            with self.subTest(program=program.name):
                steps, keys = [step for step, _ in program.levels], [task.key for task in program.tasks]
                self.assertEqual((steps, len(keys)), (sorted(set(steps)), len(set(keys))))
                self.assertTrue(sum(task.points for task in program.tasks) >= program.maximum
                                or any(task.repeatable for task in program.tasks))
                for task in program.tasks:
                    if task.stat in dd_programs.LINKS:                 # something finishes it
                        self.assertIn((task.stat, task.link), dd_programs.NUMBERS)

    def test_the_groups_of_the_menu(self):
        for group in (dd_programs.THEMED, dd_programs.PLAYER, dd_programs.SPOTLIGHT, dd_programs.LEGACY):
            shown = self.call('program.list', program_group_id=group).findall('programs/program')
            self.assertEqual([int(row.get('id')) for row in shown],
                             [program.id for program in dd_programs.PROGRAMS.values() if program.group == group])
            self.assertGreater(len(shown), 1)

    def test_the_featured_rewards(self):
        """The page on its own and the frames on the path: the players, their packs and the last step's reward."""
        for number in (*dd_programs.PROGRAMS, dd_progression.XP_PATH, dd_affinity.TRACKS[7].id):
            page = self.call('program.view', program_id=number).find('program')
            shelf = [row.find('item').get('name') for row in page.findall('featured_rewards/featured_reward')]
            framed = [row for row in page.findall('rewards/reward') if row.get('is_featured') == '1']
            self.assertEqual((shelf, page.get('bonus_details')),
                             (list(dict.fromkeys(row.get('name') for row in framed)), ' '), page.get('name'))
            self.assertTrue(shelf, page.get('name'))
        program = next(program for program in dd_programs.PROGRAMS.values() if program.name == 'July Spotlight Drop 1')
        page = self.call('program.view', program_id=program.id).find('program')
        self.assertEqual([row.get('is_featured') for row in page.findall('rewards/reward')], ['1', '1', '0', '1', '1'])
        rows = page.findall('featured_rewards/featured_reward')
        self.assertEqual([(row.get('has_earned'), len(row.findall('item/exclusive_rewards/exclusive_reward')))
                          for row in rows], [('0', 0), ('0', 0), ('0', 5), ('0', 0)])
        state = dict(self.dd.state)
        dd_programs.credit(self.dd, state, program, {task.key: 1 for task in program.tasks[:3]})       # 12 points
        self.dd.save(state)
        rows = self.call('program.view', program_id=program.id).findall('program/featured_rewards/featured_reward')
        self.assertEqual(rows[0].get('has_earned'), '1')

    def test_view_squad_names_the_programs(self):
        def named():
            squad = self.call('arena_squad.view_lineup').find('arena_lineups')
            return {row.get('name') for row in squad.iterfind('*/impacted_programs/impacted_program')}

        self.assertEqual(named(), set())
        self.call('program.squad_impact', cur_program_id=dd_programs.STARTER)
        names = named()
        self.assertIn('MLBx Program', names)
        self.assertNotIn('Egg Hunt Program', names)
        self.assertEqual(named(), set())                # only when it was asked for from a program's page

    def test_what_sds_wants_in_multiplayer_counts_offline(self):
        program, task = next((program, task) for program in dd_programs.PROGRAMS.values() for task in program.tasks
                             if task.modes == dd_programs.MP_MODES and task.stat == 'home_runs' and not task.selector)
        state = dict(self.dd.state)
        dd_programs.record_game(self.dd, state, self.report(home_runs=2), 'home', 'Play vs CPU')
        self.assertEqual(self.units(state, program, task.name), 2)
        program, task = next((program, task) for program in dd_programs.PROGRAMS.values() for task in program.tasks
                             if task.modes == ('Mini Seasons',) and task.stat == 'home_runs')
        for mode, count in (('Conquest', 0), ('Mini Seasons', 2)):
            dd_programs.record_game(self.dd, state, self.report(home_runs=2), 'home', mode)
            self.assertEqual(self.units(state, program, task.name), count)

    def test_whose_stats_count(self):
        from types import SimpleNamespace as Row
        card = Row(item=1, rank=99, position=0, starter=False, team=13, imported=dict(
            name='Randy Johnson', series='Spooky', display_position='RP', jersey_number='51', series_year=1995))
        for text, counts in (
                ('', True), ('series Spooky', True), ('series Awards, Spooky', True), ('series Live', False),
                ('club SEA', True), ('club NYY, BOS', False), ('league AL', True), ('league NL', False),
                ('role P', True), ('role RP CP', True), ('role SP', False), ('role H', False),
                ('name Randy Johnson, Edgar Martinez', True), ('name Edgar Martinez', False), ('jersey 51', True),
                ('either 1B, SEA', True), ('either RP, NYY', True), ('either 1B, NYY', False),
                ('series Spooky; club NYY', False)):
            with self.subTest(selector=text):
                self.assertEqual(dd_programs.matches(self.dd, card, dd_programs.who(text)), counts)

    def test_a_card_out_of_the_shop_is_asked_about_too(self):
        """The Turkey Bundle's Trea Turner is made here, and his record has no birthplace."""
        from dd_shop_local import LOCAL_EDITIONS, TURNER_UUID
        card = self.dd.make_local_edition(LOCAL_EDITIONS[TURNER_UUID])
        self.assertNotIn('born', card.imported)
        for text, counts in (('born Japan', False), ('hand R', True), ('before 2000', False)):
            self.assertEqual(dd_programs.matches(self.dd, card, dd_programs.who(text)), counts, text)

    def test_the_hidden_eggs(self):
        """Three stolen bases give the Red Egg, whose collection is worth points in the Egg Hunt."""
        program = next(program for program in dd_programs.PROGRAMS.values() if program.name == 'Egg Hunt Program')
        page = self.call('program.view', program_id=program.id).find('program')
        self.assertFalse([row for row in page.iter('goal') if not row.get('name')])
        state = dict(self.dd.state)
        dd_programs.record_game(self.dd, state, self.report(stolen_bases=3), 'home', 'Play vs CPU')
        egg = next(item for item, row in dd_economy.ITEMS.items() if row[0] == 'Red Egg')
        self.assertEqual(state['owned_items'].get(str(egg)), 1)
        self.dd.save(state)
        number = dd_programs.NUMBERS['collection', 'Voucher: Red Egg']
        self.call('collection.advance', collection_id=number, item_ids=str(egg))
        self.assertGreater(dd_programs.saved_program(self.dd.state, program)['points'], 0)

    def test_my_legacy_gives_its_icons(self):
        state = dict(self.dd.state, progression=dict(xp=0, stats=dict(hits=1500, home_runs=299)))
        for _ in range(2):
            dd_programs.record_game(self.dd, state, self.report(), 'home', 'Play vs CPU')
        self.assertEqual(state['legacy_icons'], ['1,500 Hits (Gold)'])
        icon = next(item for item, row in dd_economy.ITEMS.items() if row[0] == '1,500 Hits (Gold)')
        self.assertEqual(state['owned_items'][str(icon)], 1)

    def test_an_older_save_keeps_its_points(self):
        state = dict(self.dd.state, progression=dict(xp=9000, stars=12, stats=dict(moment_judge=1, common_collection=4)),
                     dd_programs={'26101': dict(points=30, tiers=[10, 20, 30], units={}, receipts=['a'])})
        for _ in range(2):
            dd_programs.adopt(state)
        self.assertEqual(state['dd_programs'][str(dd_programs.OLD_NUMBERS[26101])]['points'], 30)
        starter = state['dd_programs'][str(dd_programs.STARTER)]
        self.assertEqual((starter['points'], max(starter['tiers']) <= 12), (12, True))
        self.assertEqual({key.partition('-')[0]: count for key, count in starter['units'].items()},
                         {'moment': 1, 'collection': 4})
        self.assertEqual(state['progression'], dict(xp=9000, stats=dict(moment_judge=1, common_collection=4)))


if __name__ == '__main__':
    unittest.main()


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class MiniSeasonRestart(DiamondDynasty):
    def test_yes_after_the_last_game_starts_a_new_season(self):
        """"Your current season has ended. Would you like to start a new mini-season?" sends start_new 2."""
        import dd_mini
        self.make_team()
        self.call('arena_mini_season.enter', run_id='1', game_length='3')
        dd, season = ddbridge.DD, dd_mini.CLASSIC
        lost = [dict(home=home, away=away, winner=home or away, loser=0)
                for home, away in (day[0] for day in dd_mini.DAYS)]

        def play(results):
            dd.save(dd_mini.with_run(dd.state, season, dict(dd_mini.get_run(dd.state, 1), results=results)))

        play(lost[:20])         # a season that is not over keeps its games
        self.call('arena_mini_season.enter', run_id='1', start_new='2')
        self.assertEqual(len(dd_mini.get_run(dd.state, 1)['results']), 20)
        play(lost)
        self.assertEqual(self.call('arena_mini_season.enter', run_id='1').find('mini_season').get('state'), '5')
        mini = self.call('arena_mini_season.enter', run_id='1', start_new='2').find('mini_season')
        self.assertEqual((mini.get('state'), mini.get('is_new'), mini.get('cur_game')), ('0', '1', '0'))
        self.assertEqual(self.start_shown(), '1')
        play(lost[:3])          # "Restart: would you like to start this season over?" goes back to the setup
        self.call('arena_mini_season.enter', run_id='1', start_new='1')
        self.assertEqual((dd_mini.get_run(dd.state, 1)['results'], self.start_shown()), ([], '0'))

    def start_shown(self):
        return self.call('arena_mini_season.view_challenges').find('challenge').get('start')

    def test_a_season_is_not_under_way_before_its_setup_is_done(self):
        import dd_mini
        self.make_team()
        self.call('arena_mini_season.enter', run_id='1', start_new='0')            # picked in the list
        self.assertEqual(self.start_shown(), '0')
        self.call('arena_mini_season.load', mini_run_id='1', reset_stats='1')
        mini = self.call('arena_mini_season.enter', run_id='1', start_new='1', game_length='9', season_length='7')
        self.assertEqual((mini.find('mini_season').get('game_length'), self.start_shown()), ('9', '1'))
        self.assertEqual(len(dd_mini.regular_days(dd_mini.get_run(ddbridge.DD.state, 1))), 7)


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class SwitchBuildPage(DiamondDynasty):
    def test_own_team_wears_its_own_uniform(self):
        self.make_team()
        team = self.call('arena_team.view', squad_type=0).find('arena_team')
        self.assertEqual(team.get('home_uniform_team_id'), '10001')
        self.assertEqual(team.get('away_uniform_team_id'), '10001')

    def test_team_items_are_equipment_and_the_build_tab_comes_from_panels(self):
        self.make_team()
        items = self.call('arena_team.team_items', card_data=1).find('items')
        self.assertEqual(len(items), 0)  # no player cards as the team's Bat/Socks
        panels = self.call('arena_home.panels')
        self.assertEqual(len(panels.findall('roster/position')), 10)
        self.assertTrue(panels.find('roster').get('ovr'))
        self.assertEqual(len(panels.find('best')), 5)
        self.assertEqual(self.call('arena_team.current').find('arena_team').get('id'), '10001')

    def test_requests_are_traced(self):
        self.game.close()
        self.srv.close()
        self.start({'trace': True})
        self.make_team()
        self.call('arena_squad.rarity_counts')
        names = sorted(p.name for p in (self.data / 'dd-trace').glob('*/*.xml'))
        self.assertTrue(any('arena_team.create' in n for n in names))
        self.assertTrue(any('arena_squad.rarity_counts' in n for n in names))


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class Stadiums(DiamondDynasty):
    def test_every_stadium_unlocked(self):
        self.make_team()
        ids = [int(s.get('id')) for s in self.call('arena_buy_stadiums.unlocked_stadiums',
                                                   player_id=1).find('stadiums')]
        self.assertEqual(ids, list(range(218)))

    def test_stadiums_setting_off(self):
        self.srv.close()
        self.start({'unlock_all_stadiums': False})
        self.make_team()
        self.assertIsNone(self.call('arena_buy_stadiums.unlocked_stadiums', player_id=1).find('stadiums'))


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class UnlockedSquadKept(DiamondDynasty):
    def test_unlock_all_cards_squad_survives_a_restart(self):
        self.srv.close()
        self.start({'unlock_all_cards': True})
        self.make_team()
        squad = ddbridge.DD.active_squad()
        catcher = squad['lineup'][0][0]
        owned = set(__import__('dd').ids(squad))
        other = next(c for c in ddbridge.DD.cards.values() if c.position == ddbridge.DD.cards[catcher].position
                     and c.item not in owned)
        self.call('arena_squad.assign_player', type='lineup', slot=0, item_mlb_player_id=other.item)
        self.assertEqual(ddbridge.DD.active_squad()['lineup'][0][0], other.item)
        self.game.close()
        self.srv.close()
        self.start({'unlock_all_cards': True})
        self.assertEqual(ddbridge.DD.active_squad()['lineup'][0][0], other.item)


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class UnlockedSeasonSquad(DiamondDynasty):
    """A Mini Season's own squad with "unlock all cards"."""

    def setUp(self):
        super().setUp()
        self.srv.close()
        self.start({'unlock_all_cards': True})
        self.make_team()
        self.season = next(iter(dd_mini.SEASONS))

    def squad(self):
        rows = self.call('arena_squad.view_lineup', mini_run_id=self.season).iter('position')
        return {int(row.get('item_id')) for row in rows}

    def test_every_card_can_go_in(self):
        dd = ddbridge.DD
        self.call('arena_squad.generate_lineup')
        best = self.squad_items()
        self.call('arena_mini_season.enter', run_id=self.season, start_new=0)
        self.assertEqual(self.squad(), best)            # the season starts with the squad in use, lent cards and all
        page = self.call('arena_squad.filter_inventory', mini_run_id=self.season, filt_pos=8, page=0)
        lent = next(int(row.get('item_id')) for row in page.iter('arena_card')
                    if dd.cards[int(row.get('item_id'))].player_id not in {dd.cards[item].player_id for item in best})
        self.assertNotIn(lent, dd.owned(dd.state))
        self.call('arena_squad.assign_player', mini_run_id=self.season, type='lineup', slot=0, item_mlb_player_id=lent)
        self.assertIn(lent, self.squad())
        self.assertNotIn(lent, self.squad_items())      # only there
        self.assertTrue(self.call('arena_squad.get_filter', mini_run_id=self.season).findall('player_filters/search_filter'))
        self.call('arena_squad.generate_lineup', mini_run_id=self.season)
        self.assertEqual(self.squad(), best)
        dd.unlock_all_cards = False                     # without the switch, back to cards that are owned
        self.call('arena_mini_season.enter', run_id=self.season, start_new=0)
        self.assertLessEqual(self.squad(), dd.owned(dd.state))

    def squad_items(self):
        from dd import ids
        return set(ids(ddbridge.DD.active_squad()))


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class SwitchHome(DiamondDynasty):
    def test_recently_earned(self):
        self.make_team()
        items = self.call('arena.enter').find('recently_earned/items')
        self.assertIsNotNone(items)
        self.assertTrue(all(int(i.get('rank')) >= 80 for i in items))
        self.assertEqual(len(self.call('arena_cards.recently_earned').find('items')), len(items))

    def test_the_newest_cards_come_first(self):
        self.make_team()
        dd = ddbridge.DD
        good = sorted((card for card in dd.cards.values() if card.rank >= 80 and card.item not in dd.owned(dd.state)),
                      key=lambda card: card.rank)[:12]
        poor = next(card for card in dd.cards.values() if card.rank < 80 and card.item not in dd.owned(dd.state))
        for card in (*good, poor):
            dd.save(dict(dd.state, owned_items={**dd.state.get('owned_items', {}), str(card.item): 1}))
        dd.save(dict(dd.state, owned_items={**dd.state['owned_items'], str(good[5].item): 2}))
        shown = [int(item.get('id')) for item in self.call('arena.enter').find('recently_earned/items')]
        newest = [card.item for card in reversed(good)]
        newest.insert(0, newest.pop(newest.index(good[5].item)))
        self.assertEqual(shown, newest[:10])

    def test_home_tiles(self):
        self.make_team()
        path, *offers, storylines = self.call('dynamic_tiles.view').findall('dd/Tiles')
        self.assertEqual((path.get('box_type'), path.get('sub_box_type'), path.get('background_texture')),
                         ('1', '2', 'ANN_SQUARE_INNING_10'))
        self.assertEqual([(card.get('name'), text.get('header'), text.get('description'))
                          for card, text in zip(path.findall('item'), path.findall('sub_text'), strict=True)],
                         [('Hyun-Min Ahn',) * 2 + ('325,000 XP',), ('Didi Gregorius',) * 2 + ('400,000 XP',)])
        self.assertEqual([storylines.get(key) for key in ('box_type', 'sub_box_type', 'destination_index')],
                         ['1', '0', '42'])          # a picture that is a whole square
        self.assertTrue(offers)
        self.assertTrue(all(t.get('box_type') is None and t.find('item') is not None for t in offers))

    def test_team_carries_squad_ratings(self):
        self.make_team()
        self.assertTrue(self.call('arena_team.view', squad_type=0).find('arena_team').get('ovr'))

    def test_build_tab_gets_the_squad_ratings(self):
        self.make_team()
        stats = self.call('arena_home.panels').find('squad_stats')
        self.assertEqual(set(stats.attrib), {'ovr', 'con', 'pwr', 'def', 'spd', 'pit'})
        self.assertTrue(all(int(value) > 0 for value in stats.attrib.values()), stats.attrib)


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class SquadBuilds(DiamondDynasty):
    def squads(self):
        found = self.call('arena_squad.rarity_counts').find('squads')
        return int(found.get('active')), [s.get('name') for s in found]

    def test_one_build_to_start_with_counts(self):
        self.make_team()
        self.assertEqual(self.squads(), (0, ['Cascadia']))
        counts = self.call('arena_squad.rarity_counts').find('counts')
        self.assertEqual(len(counts), 10)
        self.assertTrue(all(len(p) == 6 for p in counts))
        self.assertGreaterEqual(sum(int(r.get('amount')) for r in counts.iter('rarity')), 26)

    def test_moves(self):
        # Y on the field asks for swap_position, the lineup's own page and the bench for swap_player.
        self.make_team()
        squad = lambda: ddbridge.DD.active_squad()
        (one, there), (two, here) = squad()['lineup'][2:7:4]
        reply = self.call('arena_squad.swap_position', slot_from=2, slot_to=6)
        self.assertEqual(squad()['lineup'][2:7:4], [[one, here], [two, there]])
        rows = reply.findall('arena_lineups/lineup/position')
        self.assertEqual([(int(rows[slot].get('id')), int(rows[slot].get('new_position')),
                           rows[slot].get('display_order')) for slot in (2, 6)], [(one, here, '3'), (two, there, '7')])
        self.call('arena_squad.swap_player', type1='lineup', slot_from=2, type2='lineup', slot_to=6)
        self.assertEqual(squad()['lineup'][2:7:4], [[two, there], [one, here]])
        spare = squad()['bench'][1]
        self.call('arena_squad.swap_player', type1='bench', slot_from=1, type2='lineup', slot_to=6)
        self.assertEqual((squad()['lineup'][6], squad()['bench'][1]), ([spare, here], one))

    def test_new_rename_switch_delete_and_restart(self):
        self.make_team()
        first = ddbridge.DD.active_squad()['lineup'][0][0]
        self.call('arena_squad.dupe', duplicate='0', gen_season='0')
        self.call('arena_squad.rename', name='Second')
        self.assertEqual(self.squads(), (1, ['Cascadia', 'Second']))
        self.assertEqual([row.get('is_active') for row in self.call('arena_squad.rarity_counts').find('squads')],
                         ['0', '1'])
        self.assertEqual(self.call('arena_squad.view_lineup').find('arena_lineups').get('name'), 'Second')
        # change the second build's catcher, then switch back: the first is untouched
        squad = ddbridge.DD.active_squad()
        catcher = squad['lineup'][0][0]
        owned = ddbridge.DD.owned(ddbridge.DD.state)
        other = next((i for i in owned if ddbridge.DD.cards[i].position == ddbridge.DD.cards[catcher].position
                      and i not in __import__('dd').ids(squad)), None)
        if other:
            self.call('arena_squad.assign_player', type='lineup', slot=0, item_mlb_player_id=other)
        self.call('arena_squad.change', index='0')
        self.assertEqual(self.squads()[0], 0)
        self.assertEqual(ddbridge.DD.active_squad()['lineup'][0][0], first)
        self.call('arena_squad.change', index='1')
        if other:
            self.assertEqual(ddbridge.DD.active_squad()['lineup'][0][0], other)
        self.game.close(); self.srv.close(); self.start()
        self.assertEqual(self.squads(), (1, ['Cascadia', 'Second']))
        self.call('arena_squad.delete', index='1')
        self.assertEqual(self.squads(), (0, ['Cascadia']))
        self.assertEqual(ddbridge.DD.active_squad()['lineup'][0][0], first)


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class SquadFilters(DiamondDynasty):
    def setUp(self):
        super().setUp()
        self.srv.close()
        self.start({'unlock_all_cards': True})
        self.make_team()

    def test_filter_panel_has_player_and_category_rows(self):
        reply = self.call('arena_squad.get_filter')
        players = [f.get('name') for f in reply.find('player_filters').findall('search_filter')]
        self.assertEqual(players, ['filter_rarity', 'filter_team', 'filter_bats', 'filter_throws', 'filter_min_ovr'])
        series = reply.find('category_filters').find('search_filter')
        self.assertEqual(series.get('name'), 'filter_series')
        self.assertTrue(series.get('values').startswith('All Series,'))
        self.assertIn('Live Series', series.get('values').split(','))
        teams = reply.find('player_filters').findall('search_filter')[1].get('values').split(',')
        if any(card.imported is not None for card in ddbridge.DD.cards.values()):   # team names come from the card list
            self.assertIn('Mariners', teams)

    def total(self, **params):
        return int(self.call('arena_squad.filter_inventory', filt_pos=8, **params).find('page_stats').get('total'))

    def test_hitters_are_compared_as_hitters(self):
        for position, roles in ((8, {'-1'}), (1, {'-1'}), (0, {'0', '1'})):
            cards = self.call('arena_squad.filter_inventory', filt_pos=position, page=0).findall('arena_cards/arena_card')
            self.assertTrue(cards)
            self.assertLessEqual({card.get('role') for card in cards}, roles)
        lineup = self.call('arena_squad.view_lineup').findall('arena_lineups/lineup/position')
        self.assertEqual({card.get('role') for card in lineup}, {'-1'})

    def test_only_ticked_filters_narrow_the_cards(self):
        everyone = self.total(page=0)
        reply = self.call('arena_squad.filter_inventory', filt_pos=8, page=0, filter_rarity='Diamond',
                          filter_bats='L')
        some = int(reply.find('page_stats').get('total'))
        self.assertTrue(0 < some < everyone, (some, everyone))
        for card in reply.find('arena_cards').findall('arena_card'):
            self.assertEqual(card.get('rarity_id'), '4')
        # The game leaves an unticked filter out of the request.
        self.assertTrue(some <= self.total(page=0, filter_rarity='Diamond') < everyone)
        self.assertEqual(self.total(page=0), everyone)
        self.assertEqual(self.total(page=0, filter_rarity='All Rarities'), everyone)

    def test_the_panel_opens_with_the_last_values(self):
        self.total(page=0, filter_rarity='Diamond', filter_bats='L')
        self.total(page=0)
        rows = self.call('arena_squad.get_filter').find('player_filters').findall('search_filter')
        self.assertEqual({row.get('name'): row.get('default_value') for row in rows},
                         {'filter_rarity': 'Diamond', 'filter_team': 'All Teams', 'filter_bats': 'L',
                          'filter_throws': 'Any', 'filter_min_ovr': 'Any'})


class CardAnimations(unittest.TestCase):
    def test_animation_number_left_out_unless_asked(self):
        import dd
        source = dict(uuid='465b552bada20ad1d979e194d2ef110b', name='Shohei Ohtani', rarity='Red Diamond',
                      display_position='SP', series='2026 All-Star', series_id=1, team='Dodgers',
                      team_short_name='LAD', ui_anim_index=4)
        card = dd.Card(1, 0, 'Shohei', 'Ohtani', 0, bytes(120), bytes(300), bytes(200), imported=source)
        try:
            dd.CARD_ANIMATIONS = False
            self.assertEqual(card.fields()['ui_anim_index'], 0)
            dd.CARD_ANIMATIONS = True
            self.assertEqual(card.fields()['ui_anim_index'], 4)
        finally:
            dd.CARD_ANIMATIONS = False


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class CardGrowth(DiamondDynasty):
    """Parallels, Mods, Captains, Quick Sell and card stats (dd_growth.py)."""

    def setUp(self):
        super().setUp()
        self.srv.close()
        self.start({'unlock_all_cards': True})
        self.make_team()
        self.dd = ddbridge.DD
        self.hitter = self.dd.active_squad()['lineup'][0][0]

    def give(self, item, **row):
        state = dict(self.dd.state)
        state['card_growth'] = {**state.get('card_growth', {}), str(item): row}
        self.dd.save(state)

    def in_lineup(self, item):
        rows = self.call('arena_squad.view_lineup').findall('arena_lineups/lineup/position')
        return next(row for row in rows if int(row.get('item_id')) == item)

    def report(self, runs=5, skill='Legend'):
        batting = dict(at_bats=3, hits=2, total_bases=5, home_runs=1, runs_batted_in=2, runs=1, base_on_balls=1,
                       stolen_bases=1, total_plate_appearances=4, innings=27, games=1)
        pitching = dict(pitching_innings_pitched=20, pitching_strike_outs=7, pitching_wins=1, pitching_games=1,
                        pitching_quality_starts=1, pitching_earned_runs=2, games=1)
        starter = self.dd.active_squad()['starters'][0]
        return dict(outcome='FINISHED', scheduled=9, game_uuid='u', log=f'Hitting Difficulty is {skill}.^n^',
                    totals=dict(home=dict(runs=runs, hits=9), away=dict(runs=1, hits=3)),
                    progress_stats=dict(home=dict(pitching_outs=27), away={}),
                    card_stats=dict(home={self.hitter: dict(stats=batting), starter: dict(stats=pitching)}))

    def test_a_game_pays_pxp_by_difficulty(self):
        state = dict(self.dd.state)
        starter = self.dd.active_squad()['starters'][0]
        dd_growth.record_game(self.dd, state, self.report(), 'home', {self.hitter, starter})
        # 4 PA, a single, a home run, 2 RBI, a run, a steal and a walk: 270, three times that on Legend.
        self.assertEqual(state['card_growth'][str(self.hitter)]['xp'], 810)
        # 6 2/3 innings, 7 strikeouts, the win and a quality start: 366 2/3.
        self.assertEqual(state['card_growth'][str(starter)]['xp'], 1100)
        self.assertEqual(set(state['card_growth'][str(starter)]['reached']), {'1'})
        self.dd.save(state)
        first = self.call('inventory.view_item', item_id=starter).findall('player/top_players/top_player')
        self.assertEqual([bool(row.get('name')) for row in first], [True, False, False, False, False])
        reply = self.call('arena_team.get_levelups')
        self.assertEqual({int(row.get('item_id')) for row in reply.findall('items/item')}, {self.hitter, starter})
        self.assertEqual({tuple(row.get(name) for name in ('before_xp', 'after_xp', 'prev_level', 'next_level',
                                                           'next_level_index', 'is_levelup'))
                          for row in reply.findall('xp_updates/xp_update')},
                         {('0', '810', '0', '500', '1', '1'), ('0', '1100', '0', '500', '1', '1')})
        card = self.dd.cards[self.hitter]
        self.assertIn((f'{card.first} {card.last}', '2-3, HR, 2 RBI, R, BB, SB', '810'), {tuple(row.get(name) for name in (
            'name', 'describe', 'delta_xp')) for row in reply.findall('xp_updates/xp_update')})
        # The menus look a stat up by its number: 97 at-bats, 137 home runs, 181 average; 19 innings, 84 ERA, 96 K/9.
        shown = {item: [s.get('v') for s in self.call('inventory.view_item', item_id=item).findall('player_stats_cpu/s')]
                 for item in (self.hitter, starter)}
        self.assertEqual([shown[self.hitter][n] for n in (97, 137, 181, 193, 113)], ['3', '1', '.667', '.750', '9.0'])
        self.assertEqual([shown[starter][n] for n in (19, 84, 96, 181)], ['6.2', '2.70', '9.45', '-'])
        # "Player Upgraded" comes for every one of the items, so a game that brings nobody to a new Parallel has none.
        # The rates at the bottom are the difficulty's and, for the mode, the first of two: the offline one, then.
        state = dict(self.dd.state)
        dd_growth.record_game(self.dd, state, self.report(skill='Rookie'), 'home', {self.hitter, starter})
        self.dd.save(state)
        reply = self.call('arena_team.get_levelups')
        self.assertEqual((len(reply.find('items')), [row.get('is_levelup') for row in reply.find('xp_updates')]),
                         (0, ['0', '0']))
        self.assertEqual([reply.find('info').get(f'itemseq_{name}') for name in ('online_mod', 'skill_mod_allstar')],
                         ['1.0', '1.8'])

    def test_a_game_that_was_left_early(self):
        squad = self.dd.active_squad()
        starter, rival = squad['starters'][0], self.dd.clubs[13][2]['starters'][0]
        report = self.report(runs=3, skill='Goat')          # he leads, but leaves
        report['card_stats']['home'][starter]['stats'].update(pitching_wins=0, pitching_losses_home=1)
        report['card_stats']['away'] = {rival: dict(stats=dict(pitching_wins_away=1, pitching_innings_pitched=3,
                                                               pitching_earned_runs=1, pitching_games=1))}
        totals = {side: dict(row, errors=0) for side, row in report['totals'].items()}
        report.update(outcome='QUIT', game_uuid=str(uuid.uuid4()), game_type='ARENA', sub_mode=3, totals=totals,
                      teams=dict(home=10001, away=13), players=dict(home=7, away=0),
                      line_score=dict(home={'1': 3}, away={'1': 1, '2': 0}))
        from dd import ids
        self.dd.save(dict(self.dd.state, cpu_setup=report['teams'], cpu_setup_cards=ids(squad)))
        before = self.dd.state
        self.call('program.all_progress')
        self.tell_xp(9, 14)
        self.assertEqual(self.dd.record_cpu_report(report, 'digest', 7, 'Me', 1766600000), 'accepted')
        self.tell_xp(9, 6, 0)
        after = self.dd.state
        # A batter faced, a plate appearance and a hit on G.O.A.T.; no Parallel XP with 4 plate appearances and no
        # missions.
        self.assertEqual(dd_progression.current(after)['xp'] - dd_progression.current(before)['xp'], 20 + 20 + 65)
        self.assertEqual((after['card_growth'][str(self.hitter)]['xp'],
                          after['card_growth'][str(self.hitter)]['stats']['hits']), (0, 2))
        self.assertEqual(dd_progression.current(after).get('stats'), dd_progression.current(before).get('stats', {}))
        summary = self.call('arena_game.summary', uuid=report['game_uuid']).find('arena_game_summary')
        self.assertEqual([summary.get(name) for name in ('winning_team', 'is_winning_team', 'wins', 'losses', 'home_won',
                                                         'skill_level_name', 'skill_level_id', 'created_at',
                                                         'tickets_earned')],
                         ['Mariners', 'false', '0', '1', '0', 'G.O.A.T.', '5', '12/24/2025', '105'])
        names = {item: f'{self.dd.cards[item].first} {self.dd.cards[item].last}' for item in (starter, rival)}
        line = f'W: {names[rival]} (1-0, 9.00), L: {names[starter]} (0-1, 2.70)'
        self.assertEqual((summary.find('game').get('innings'), summary.find('game').get('display_pitcher_info')), ('2', line))
        played = self.call('mlb_game.view', page=1).find('games/game')
        self.assertEqual(played.get('display_pitcher_info'), line)
        dashboard = self.call('program.stat_dashboard').find('game_history/mode')
        self.assertEqual((dashboard.get('wins'), dashboard.get('losses')), ('0', '1'))

    def test_the_loading_page_has_parallels_and_the_quests_boss(self):
        self.give(self.hitter, xp=500)
        boss = next(item for item, card in self.dd.cards.items() if card.starter and card.team != dd_quest.CLEVELAND)
        run = dict(status='active', space=dd_quest.BOSS_SPACE, boss_roster_armed=True)
        self.dd.save(dict(self.dd.state, diamond_quest=run))
        with mock.patch.object(dd_rewards, 'resolve', return_value=boss):
            page = self.call('arena_squad.get_loading_screen', home_team_id=dd_quest.CLEVELAND, away_team_id=10001,
                             home_squad_type=0, away__squad_type=0)
        rows = [(int(row.get('item_id')), row.get('seq_level')) for row in page.findall('cards/player')]
        self.assertEqual((len(rows), rows[9]), (52, (boss, '0')))
        self.assertIn((self.hitter, '1'), rows)

    def test_the_post_game_names_what_paid_a_reward(self):
        report = self.report()
        report.update(game_uuid=str(uuid.uuid4()), game_type='ARENA', sub_mode=3, teams=dict(home=10001, away=13),
                      totals={side: dict(row, errors=0) for side, row in report['totals'].items()},
                      players=dict(home=7, away=0), line_score=dict(home={'1': 5}, away={'1': 1}))
        program = next(program for program in dd_programs.PROGRAMS.values()
                       if program.tasks and any(reward.kind == 'pack' for _, rewards in program.levels for reward in rewards))
        task = program.tasks[0]

        def record_game(dd, state, *_, **__):       # a game that fills up a program
            rewards = tuple(reward for _, level in program.levels for reward in level)
            dd_programs.credit(dd, state, dataclasses.replace(program, levels=((task.points, rewards),)),
                               {task.key: task.target * task.scale}, 'game')

        self.dd.save(dict(self.dd.state, cpu_setup=report['teams']))
        self.call('program.all_progress')
        with mock.patch.object(dd_programs, 'record_game', record_game):
            self.assertEqual(self.dd.record_cpu_report(report, 'digest', 7, 'Me', 1766600000), 'accepted')
        self.assertNotIn('sources', self.dd.state)
        won, = (int(item) for item, count in self.dd.state['owned_items'].items()
                if count > self.dd.before_game['items'].get(item, 0) and int(item) in self.dd.cards)
        page = self.call('mlb_game.view_post_game').find('post_game')
        rewards = page.findall('rewards/reward')
        self.assertEqual({row.get('source_name') for row in rewards if row.get('id') == str(won)}, {'Play vs. CPU'})
        # The runs finished a mission of the XP path, and so its first level.
        self.assertEqual({row.get('source_name') for row in rewards if row.get('type_id') in ('4', '6')},
                         {program.name, dd_progression.NAME})

    def test_play_vs_cpu_games_are_nine_innings(self):
        self.assertEqual(self.call('game_option.view', game_type='ARENA').find('game_options').get('innings'), '9')

    def test_the_report_rows_are_the_games_stat_list(self):
        import ol_report
        self.assertEqual((len(dd_growth.BATTING_ROW), len(dd_growth.PITCHING_ROW)), (17 + 29, 22 + 22))
        for row, fields in ((dd_growth.BATTING_ROW, ol_report.BATTING_FIELDS),
                            (dd_growth.PITCHING_ROW, ol_report.PITCHING_FIELDS)):
            self.assertEqual({key: row[index] for key, index in fields.items()},
                             {key: dd_growth.STAT_NAMES.get(key, key) for key in fields})
        numbers = dd_growth.STAT_NUMBERS
        self.assertEqual([numbers[name] for name in ('pitching_saves', 'pitching_holds', 'at_bats', 'caught_stealing')],
                         [43, 53, 97, 179])

    def test_a_loss_with_few_plate_appearances_pays_nothing(self):
        state = dict(self.dd.state)
        dd_growth.record_game(self.dd, state, self.report(runs=0), 'home', {self.hitter})
        self.assertEqual(state['card_growth'][str(self.hitter)]['xp'], 0)

    def test_parallels_raise_the_ratings(self):
        before = self.in_lineup(self.hitter)
        self.give(self.hitter, xp=3000)
        after = self.in_lineup(self.hitter)
        for name in ('contact_left', 'power_right', 'plate_vision', 'batting_clutch'):
            self.assertEqual(int(after.get(name)), min(125, int(before.get(name)) + 3), name)
        self.assertEqual(after.get('cur_pxp_level'), '3')
        # The game plays with them, and keeps the printed ratings beside them.
        sent = next(row for row in self.call('arena_team.view', team_id=10001, player_id=1).iter('arena_player')
                    if int(row.get('item_id')) == self.hitter)
        own, printed = (list(sent.get(name).split('|')) for name in ('player_attributes', 'player_attributes_orig'))
        self.assertEqual(int(own[5]), min(125, int(printed[5]) + 3))
        player = self.call('inventory.view_item', item_id=self.hitter).find('player')
        self.assertEqual([(row.get('pxp_req'), row.get('pxp_pct')) for row in player.findall('pxp_levels/level')],
                         [('500', '100'), ('1500', '100'), ('3000', '100'), ('6000', '0'), ('10000', '0')])
        self.assertEqual(player.get('next_pxp_at'), '3000')

    def test_the_marks_on_the_cards(self):
        """The menus and the game each have their own yes and no, and what is missing the game takes from its memory."""
        captain, other = (item for item, _ in self.dd.active_squad()['lineup'][:2])
        lineup = self.in_lineup(captain)
        self.assertEqual([lineup.get(name) for name in ('has_seq', 'captained', 'captain')], ['0', '-1', '0'])
        self.assertIn(lineup.get('bat_hand') + lineup.get('throw_hand'), {bat + arm for bat in 'RLS' for arm in 'RL'})
        self.assertEqual(lineup.get('mlb_team_color'), lineup.get('team_id'))
        everyone = dd_growth.Captain('all players', lambda record: True, *dd_growth.CLUB_TIERS[0])
        marks = ('has_augment', 'captain', 'captained', 'my_seq_order', 'total_seq')

        def side(service, **params):
            reply = self.call(service, **params)
            return reply.find('arena_team'), {int(row.get('item_id')): row for row in reply.iter('arena_player')}

        with mock.patch.object(dd_growth, 'captain_of', lambda card: everyone if card.item == captain else None):
            self.call('arena_squad.assign_captain', item_mlb_player_id=captain)
            self.give(other, xp=500)
            lineup = self.in_lineup(other)
            shown = ('has_seq', 'seq_level', 'my_sequence', 'sequence', 'captained')
            self.assertEqual([lineup.get(name) for name in shown], ['1', '1', '1', '1', '0'])
            team, men = side('arena_team.view', team_id=10001, player_id=1)
            self.assertEqual((team.get('capt_pos'), team.get('capt_pit'), team.get('username')),
                             (str(captain), '0', login.ACCOUNT.username))
            self.assertEqual([[men[item].get(name) for name in marks] for item in (captain, other)],
                             [['false', 'true', 'true', None, None], ['false', 'false', 'true', '1', '1']])
            page = self.call('arena_squad.get_loading_screen', home_team_id=10001, away_team_id=dd_quest.CLEVELAND,
                             home_squad_type=0, away__squad_type=0)
            team, men = side('arena_team.view_by_team', team_id=dd_quest.CLEVELAND)
        self.assertEqual({tuple(row.get(name) for name in marks) for row in men.values()},
                         {('false', 'false', 'false', None, None)})
        self.assertEqual((len(men), team.get('capt_pos')), (26, '0'))
        home, away = page.find('captains_home'), page.find('captains_away')
        self.assertEqual([(row.get('has_position'), row.get('has_pitcher')) for row in (home, away)],
                         [('1', '0'), ('0', '0')])
        card = self.dd.cards[captain]
        # A picture with another number isn't found during a game: the standard photo that comes needs the game's frame.
        for number, border in ((captain, None), (1, 0)):
            pictured = dataclasses.replace(card, art=('ACTIONGENERIC', number, 4))
            self.assertEqual(pictured.game_marks(False).get('border_style'), border)
        self.assertEqual((home[0].tag, dict(home[0].attrib)),
                         ('position', dict(name=f'{card.first} {card.last}', boost='3')))
        self.assertEqual([(row.get('name'), row.get('value')) for row in home.iter('attr_boost')],
                         [(name, '10') for name in ('Contact Left', 'Contact Right', 'Power Left', 'Power Right')])

    def test_a_mod_replaces_the_flat_boost(self):
        before = int(self.in_lineup(self.hitter).get('power_left'))
        self.give(self.hitter, xp=3000, stats={'home_runs': 4})
        self.assertNotIn('Gold Power', self.mods('1'))
        gold = next(item for item in self.call('inventory.view_item', item_id=self.hitter).iter('item')
                    if item.get('name') == 'Gold Power')
        self.assertEqual([tuple(row.get(name) for name in ('progress_current', 'progress_max', 'display'))
                          for row in gold.iter('stat_condition')], [('3000', '3000', 'PXP'), ('4', '5', 'Home Runs')])
        with self.assertRaisesRegex(AssertionError, 'not unlocked'):        # Gold Power needs 5 home runs
            self.call('inventory.equip_item_mod', item_id=self.hitter, mod_id=205)
        self.assertEqual(int(self.in_lineup(self.hitter).get('power_left')), before + 3)
        self.give(self.hitter, xp=3000, stats={'home_runs': 5})
        self.assertIn('Gold Power', self.mods('1'))
        self.call('inventory.equip_item_mod', item_id=self.hitter, mod_id=205)
        self.assertEqual(int(self.in_lineup(self.hitter).get('power_left')), before + 6)

    def mods(self, qualified):
        reply = self.call('inventory.view_item', item_id=self.hitter)
        return {item.get('name') for item in reply.iter('item') if item.get('qualified') == qualified}

    def test_captain_boosts_his_group(self):
        captain = next((card for card in self.dd.cards.values() if dd_growth.captain_of(card)
                        and card.imported['name'] == 'Mike Cameron'), None)
        if captain is None:
            self.skipTest('no card list')
        row = self.call('arena_captains.info2', captain_id=captain.item).find('captain')
        have = sum(dd_growth.record_of(self.dd, self.dd.cards[item])['team'] == 'Mariners'
                   for item in dd_growth.squad_items(self.dd.active_squad()))
        self.assertEqual((row.get('captain'), row.get('desc')), ('0', 'Mariners players'))
        self.assertEqual([[tuple(line.get(name) for name in ('progress', 'desc', 'active')) for line in tier.findall('req_str')]
                          for tier in row.findall('boost_tiers/attr_boosts')],
                         [[(str(min(have, need)), f'{need} Players', str(int(have >= need)))] for need in (5, 8, 10)])
        self.assertEqual([boost.get('name') for boost in row.find('boost_tiers/attr_boosts')][:4],
                         ['Contact Left', 'Contact Right', 'Power Left', 'Power Right'])
        self.call('arena_squad.assign_captain', item_mlb_player_id=captain.item)
        first = self.call('arena_captains.info', is_pitcher=0).find('captains')
        self.assertEqual((first.get('capt_index'), first[0].get('item_id')), ('0', str(captain.item)))
        squad = self.dd.active_squad()
        # captain="1" is the assigned one alone: the menus give him the C and "Unassign as Hitting Captain".
        for reply in (self.call('arena_captains.info', is_pitcher=0), self.call('arena_squad.view_lineup')):
            self.assertEqual({row.get('item_id') for row in reply.iter() if row.get('captain') == '1'}, {str(captain.item)})
        self.assertEqual(self.call('arena_squad.view_lineup').find('arena_lineups').get('capt_pos'), str(captain.item))
        self.assertEqual(self.in_lineup(captain.item).get('captained'), '-1')       # one Mariner is not five
        held = set(dd_growth.squad_items(squad))
        mariners = {}
        for card in self.dd.cards.values():
            if card.imported and card.imported['team'] == 'Mariners' and card.position == 0:
                if card.item not in held and card.player_id not in mariners:
                    mariners[(card.starter, card.player_id)] = card.item
        for group, starter in (('starters', True), ('relief', False)):
            pool = [item for (kind, _), item in mariners.items() if kind == starter][:2]
            squad[group][:len(pool)] = pool
        self.dd.save(dict(self.dd.state, unlocked_squad=squad))
        row = self.in_lineup(captain.item)
        self.assertEqual(row.get('captained'), '0')         # to the menus 0 is raised by a captain, and -1 is not
        self.assertEqual(int(row.get('contact_left')), min(125, captain.imported['contact_left'] + 5))
        self.call('arena_squad.assign_captain', item_mlb_player_id=captain.item)    # again: taken off
        self.assertEqual(self.call('arena_squad.view_lineup').find('arena_lineups').get('capt_pos'), '0')

    def test_a_captain_picked_from_the_list(self):
        """"View My Hitting Captains", the player picked there, and the assign_captain the game sends after him."""
        inside = {self.dd.cards[item].player_id for item in dd_growth.squad_items(self.dd.active_squad())}
        outside = [card for _, card in sorted(self.dd.cards.items()) if card.player_id not in inside]
        kinds = dict(hitter=lambda card: card.position == 5, starter=lambda card: card.starter,
                     reliever=lambda card: card.position == 0 and not card.starter)
        who = {kind: next(filter(test, outside)) for kind, test in kinds.items()}
        everyone = dd_growth.Captain('all players', lambda other: True, *dd_growth.CLUB_TIERS[0])
        chosen = {card.item for card in who.values()}
        with mock.patch.object(dd_growth, 'captain_of', lambda card: everyone if card.item in chosen else None):
            for pos, sides in ((-1, {'hitter'}), (0, {'starter', 'reliever'})):
                reply = self.call('arena_squad.filter_inventory', captain_mode=1, filt_pos=pos, filt_role=-1, page=0)
                cards, boosts = reply.findall('arena_cards/arena_card'), reply.findall('arena_captains/captain')
                self.assertEqual({int(row.get('item_id')) for row in cards}, {who[side].item for side in sides})
                self.assertEqual([row.get('item_id') for row in cards], [row.get('item_id') for row in boosts])
                self.assertEqual({(row.get('desc'), len(row.findall('boost_tiers/attr_boosts'))) for row in boosts},
                                 {('all players', 3)})
                self.assertEqual(len(self.call('arena_captains.info', is_pitcher=pos + 1).find('captains')), 0)
            rank = lambda item: self.dd.cards[item].rank                                            # noqa: E731
            for kind, group in (('hitter', 'lineup'), ('starter', 'starters'), ('reliever', 'relief')):
                before, card = self.dd.active_squad()[group], who[kind]
                self.call('arena_squad.assign_player', item_mlb_player_id=card.item, slot=-2)
                after = self.dd.active_squad()[group]
                [(old, new)] = [pair for pair in zip(before, after) if pair[0] != pair[1]]
                if kind == 'hitter':
                    self.assertEqual((old[1], new), (5, [card.item, 5]))        # the shortstop makes way
                else:       # the lowest rated of his kind, the last one of several
                    self.assertEqual(before.index(old), max(index for index, item in enumerate(before)
                                                            if rank(item) == min(map(rank, before))))
                self.call('arena_squad.assign_captain', item_mlb_player_id=card.item)
                side = 'capt_pos' if kind == 'hitter' else 'capt_pit'
                self.assertEqual(self.call('arena_squad.view_lineup').find('arena_lineups').get(side), str(card.item))
                info = self.call('arena_captains.info', is_pitcher=int(kind != 'hitter')).find('captains')
                self.assertEqual((info[0].get('item_id'), info[0].get('captain')), (str(card.item), '1'))
            # One who left the squad and is picked again is assigned, not taken off.
            self.call('arena_squad.assign_player', item_mlb_player_id=old, slot=0, type='relief')
            self.call('arena_squad.assign_player', item_mlb_player_id=before[0], slot=0, type='relief')
            shortstop = next(index for index, row in enumerate(self.dd.active_squad()['lineup']) if row[1] == 5)
            other = next(card for card in outside if card.position == 5 and card.player_id != who['hitter'].player_id)
            self.call('arena_squad.assign_player', item_mlb_player_id=other.item, slot=shortstop, type='lineup')
            self.assertEqual(self.call('arena_squad.view_lineup').find('arena_lineups').get('capt_pos'), '0')
            for route in ('assign_player', 'assign_captain'):
                self.call(f'arena_squad.{route}', item_mlb_player_id=who['hitter'].item)
            self.assertEqual(self.call('arena_squad.view_lineup').find('arena_lineups').get('capt_pos'),
                             str(who['hitter'].item))
            # Another of his cards on the bench leaves for him, and the shortstop he replaces sits there.
            squad = self.dd.active_squad()
            twin = dataclasses.replace(who['hitter'], imported=dict(who['hitter'].imported or {}, uuid='0123456789'))
            with mock.patch.object(self.dd, 'cards', {**self.dd.cards, twin.item: twin}):
                squad = dict(squad, bench=[twin.item, *squad['bench'][1:]],
                             lineup=[[other.item, 5] if row[1] == 5 else row for row in squad['lineup']])
                seated = dd_growth.seat(self.dd, squad, who['hitter'])
                self.assertEqual((seated['bench'][0], seated['lineup'][shortstop]), (other.item, [who['hitter'].item, 5]))
                self.assertTrue(self.dd.legal(seated, self.dd.state, unlocked=True))

    def test_a_mini_season_has_captains_of_its_own(self):
        self.call('arena_mini_season.enter')
        run = self.dd.state['mini_season']
        inside = {self.dd.cards[item].player_id for item in dd_growth.squad_items(run['squad'])}
        card = next(card for _, card in sorted(self.dd.cards.items())
                    if card.position == 2 and card.player_id not in inside)
        self.dd.save(dict(self.dd.state, owned_items={str(card.item): 1}))
        everyone = dd_growth.Captain('all players', lambda other: True, *dd_growth.CLUB_TIERS[0])
        season = dict(squad_type=6, mini_run_id=dd_mini.CLASSIC.id)
        with mock.patch.object(dd_growth, 'captain_of', lambda other: everyone if other.item == card.item else None):
            self.call('arena_squad.assign_player', item_mlb_player_id=card.item, slot=-2, mini_squad_id=6, **season)
            reply = self.call('arena_squad.assign_captain', item_mlb_player_id=card.item, **season)
            self.assertEqual(reply.find('arena_lineups').get('capt_pos'), str(card.item))
            self.assertEqual(len(self.call('arena_captains.info', is_pitcher=0, **season).find('captains')), 1)
            self.assertEqual(len(self.call('arena_captains.info', is_pitcher=0).find('captains')), 0)
        self.assertIn([card.item, 2], self.dd.state['mini_season']['squad']['lineup'])
        self.assertNotIn(card.item, dd_growth.squad_items(self.dd.active_squad()))

    def test_quick_sell_takes_spare_copies_only(self):
        item = next(item for item, card in self.dd.cards.items() if card.rank >= 85
                    and item not in dd_growth.squad_items(self.dd.active_squad()) + list(self.dd.state['starter_ids']))
        self.dd.save(dict(self.dd.state, owned_items={str(item): 2}, no_sell_items={str(item): 1}))
        purse = dd_economy.wallet(self.dd.state)
        price = self.dd.cards[item].fields()['quick_sell_value']
        self.assertEqual(self.call('inventory.quick_sell', item_id=item, qty=5, is_preview=1).find('sale').attrib,
                         {'items_sold': '1', 'stubs_earned': str(price)})
        self.assertEqual(dd_economy.wallet(self.dd.state), purse)
        self.call('inventory.quick_sell', item_id=item, qty=5)
        self.assertEqual(dd_economy.wallet(self.dd.state), purse + price)
        self.assertEqual(self.dd.state['owned_items'], {str(item): 1})

    def test_mods_are_the_published_ones(self):
        self.assertEqual([sum(mod.tier == tier for mod in dd_growth.MODS.values()) for tier in range(3)], [7, 25, 25])
        speed = next(mod for mod in dd_growth.MODS.values() if mod.name == 'Gold Speed')
        self.assertEqual((speed.boosts['SPD'], speed.boosts['REA'], speed.boosts['FLD'], speed.needs), (12, 4, 3, {'SB': 8}))


class HubTabs(DiamondDynasty):
    """The hub's tabs, the newer Programs pages, the stats pages and the game history (dd_hub.py)."""

    def setUp(self):
        super().setUp()
        self.make_team()
        self.dd = ddbridge.DD

    def receipt(self, mine, theirs, created_at=1766500000):
        teams = dict(home=dict(self.dd.team_attrs(), id=10001, owner_id=1, owner_name='Me'),
                     away=dict(id=13, name='Mariners', location='Seattle', owner_id=0, owner_name='CPU'))
        totals = {side: dict(runs=runs, hits=runs + 3, errors=0) for side, runs in (('home', mine), ('away', theirs))}
        return dict(outcome='FINISHED', scheduled=9, totals=totals, teams=teams, created_at=created_at, digest='d',
                    line_score={side: {str(n): 0 for n in range(1, 12)} for side in teams})

    def test_the_hub_fills_every_tab(self):
        reply = self.call('arena.enter')
        modes = reply.findall('single_player_progress/mode')
        self.assertEqual([row.get('name') for row in modes], ['Diamond Quest', 'Mini Seasons', 'Conquest', 'Showdown'])
        self.assertTrue(all(1 <= len(row) <= 3 for row in modes))
        self.assertEqual({row.get('updated') for mode in modes for row in mode}, {'0'})     # nothing played yet
        self.assertIsNotNone(reply.find('multiplayer_progress'))                # without it the title makes no list
        tiles = reply.findall('program_overview/programs/program')
        self.assertEqual([row.get('id') for row in tiles],
                         [row.get('id') for row in self.call('program.overview').findall('programs/program')])
        self.assertTrue(all(row.findall('item') for row in tiles))
        self.assertEqual(len(tiles), 4)
        for path in ('program_recently_progressed/programs', 'program_stats_standings/my_legacy', 'program_pxp/cards',
                     'player_updates/info', 'audio_view/teams', 'audio_view/locations', 'inventory/items'):
            self.assertIsNotNone(reply.find(path), path)
        path = self.call('arena.active_xp_program').find('program')
        self.assertEqual((path.get('tickets_earned'), int(path.get('max_tickets')) > 0), ('0', True))

    def test_what_was_played_last_comes_first(self):
        self.call('arena_mini_season.enter', run_id=1, start_new=1)
        season = self.call('arena_play.single_player_progress').findall('mode')[1][0]
        self.assertEqual((season.get('mode_name'), season.get('percent_complete')), ('Mini Seasons', '0'))
        # The title's list starts with the lowest number: how many seconds ago. Never 0, which stands for never.
        self.assertIn(int(season.get('updated')), range(1, 60))
        now = int(time.time())
        self.dd.save(dict(self.dd.state, touched={'Mini Seasons:1': now, 'Conquest:33000': now - 500},
                          cpu_receipts={'a': self.receipt(3, 2)}))
        modes = self.call('arena_play.single_player_progress').findall('mode')
        rows = {row.get('name'): int(row.get('updated')) for mode in modes for row in mode}
        self.assertEqual([row.get('name') for row in modes][4:], ['Play VS CPU'])
        self.assertTrue(0 < rows['Play VS CPU'] <= rows['Classic Mode'] < 60 < 500 <= rows['Batter Up 1'] < 560, rows)
        state = dict(self.dd.state)
        starter = dd_programs.PROGRAMS[dd_programs.STARTER]
        dd_programs.credit(self.dd, state, starter, {starter.tasks[0].key: 1})
        self.dd.save(state)
        row = self.call('program.recently_progressed').findall('programs/program')
        self.assertEqual(row[0].get('id'), str(starter.id))
        self.assertEqual({'num_tickets_earned': str(starter.tasks[0].points), 'has_unlimited': '0'},
                         {key: row[0].get(key) for key in ('num_tickets_earned', 'has_unlimited')})
        self.assertIsNotNone(row[0].find('next_reward'))
        self.assertIsNotNone(row[0].find('final_reward'))
        near = self.call('program.stats_standings').find('programs/program')
        self.assertEqual(near.get('id'), str(starter.id))
        self.assertIsNotNone(near.find('rewards/next_reward'))

    def test_the_newer_program_pages_list_missions_by_kind(self):
        program = next(row for row in dd_programs.PROGRAMS.values() if any(task.stat == 'moment' for task in row.tasks)
                       and any(task.stat not in dd_programs.MISSION_KINDS for task in row.tasks))
        view = self.call('program.view', program_id=program.id).find('program')
        kinds = view.findall('mission_types/mission_type')
        self.assertEqual(sum(int(kind.get('num_missions')) for kind in kinds), len(program.tasks))
        self.assertEqual(sum(len(kind.findall('missions/mission')) for kind in kinds), len(program.tasks))
        moments = next(kind for kind in kinds if kind.get('type') == '1')
        self.assertEqual(len(moments.findall('display_sets/display_set/display_cards/display_card')),
                         len(moments.findall('missions/mission')))
        # The missions page asks for one kind and gets the players who count; the kinds keep their places.
        kind = next(kind for kind in kinds if kind.get('type') in ('2', '7'))
        reply = self.call('program.mission_details', program_id=program.id, mission_type=kind.get('type'))
        again = reply.findall('mission_types/mission_type')
        self.assertEqual([row.get('type') for row in again], [row.get('type') for row in kinds])
        for row in again:
            self.assertEqual(bool(row.findall('missions/mission/lineup_players')), row.get('type') == kind.get('type'))
        self.assertTrue(self.call('program.view', program_id=26026).findall('program/mission_types/mission_type'))

    def test_stats_pages_and_game_history(self):
        squad = self.dd.active_squad()
        hitter, starter = squad['lineup'][0][0], squad['starters'][0]
        self.dd.save(dict(self.dd.state, card_growth={
            str(hitter): dict(xp=0, stats=dict(at_bats=10, hits=4, home_runs=1, games=3, total_bases=7)),
            str(starter): dict(xp=0, stats=dict(pitching_games=1, pitching_innings_pitched=18, pitching_earned_runs=2))},
            cpu_receipts={'a' * 8: self.receipt(5, 2), 'b' * 8: self.receipt(1, 4, 1766600000)}))
        hitting = self.call('arena_player.view_stats', position=10, page=1, sort_column='', is_cpu=1)
        self.assertEqual(hitting.find('leaderboard/player').get('avg'), '.400')
        self.assertEqual(hitting.find('my_stats').get('hr'), '1')
        self.assertIn('AVG', [row.get('display_name') for row in hitting.findall('leaderboard_columns/column')])
        pitching = self.call('arena_player.view_stats', position=0, page=1, sort_column='era', is_cpu=1)
        self.assertEqual([row.get('era') for row in pitching.findall('leaderboard/player')], ['3.00'])
        self.assertEqual(self.call('arena_player.view_stats', position=0, is_cpu=0).find('leaderboard').get('total'), '0')
        team = self.call('arena_team_stats.view', page=1).find('leaderboard/player')
        self.assertEqual((team.get('wins'), team.get('losses'), team.get('tokbavg')), ('1', '1', '.400'))
        games = self.call('mlb_game.view', page=1).findall('games/game')
        self.assertEqual([(row.get('home_runs'), row.get('away_name')) for row in games], [('1', 'Mariners'), ('5', 'Mariners')])
        details = self.call('mlb_game.view_details', game_id='a' * 8).find('game')
        self.assertEqual(details.get('display_date')[-5:], '/2025')
        self.assertEqual((details.get('inning_1'), details.get('inning_9'), details.get('home_runs_9')), ('3', '11', '0'))
        board = self.call('program.stat_dashboard')
        mode = board.find('game_history/mode')
        self.assertEqual((mode.get('name'), mode.get('wins'), mode.get('losses')), ('Play vs. CPU', '1', '1'))
        self.assertEqual(board.find('coop_season').get('has_stats'), '0')
        # My Profile: a row a year and the total last, the club behind its Diamond Dynasty tab
        rows = self.call('universal_profile.view', player_id=-1985229329).findall('player_history/year')
        self.assertEqual([row.get('year') for row in rows], ['2026', '0'])
        self.assertEqual({key: rows[1].get(key) for key in ('wins', 'loses', 'runs_per_game', 'hr', 'batting_average', 'era')},
                         dict(wins='1', loses='1', runs_per_game='3.0', hr='1', batting_average='.400', era='3.00'))
        self.assertGreater(int(self.call('online.universal_profile_stats').find('arena_team').get('acctId')), 0)

    def test_the_summary_shows_the_players_icon_and_banner(self):
        self.srv.state.d['profile'] = {'icon': 'ICON_LLAMA'}
        self.dd.save(dict(self.dd.state, cpu_receipts={'a' * 8: self.receipt(5, 2)}))
        summary = self.call('arena_game.summary', uuid='a' * 8)
        self.assertEqual([(team.get('owner_icon'), team.get('owner_nameplate')) for team in
                          (summary.find('.//home_team'), summary.find('.//away_team'))],
                         [('ICON_LLAMA', 'profilebanner_theshow_logo'), (None, None)])

    def test_the_live_series_page(self):
        reply = self.call('collection.view_live_series')
        self.assertEqual([len(reply.find(tag)) for tag in ('teams', 'divisions', 'leagues')], [30, 6, 3])
        self.assertEqual([row.get('name') for row in reply.find('leagues')],
                         ['MLB Live Series', 'American League Live Series', 'National League Live Series'])
        self.assertEqual(reply.find('teams')[13].get('team_id'), '13')

    def test_where_to_get_a_card(self):
        item = self.dd.active_squad()['bench'][0]
        rows = self.call('inventory.view_item', item_id=item).findall('locations/location')
        self.assertIn(('15', 'The Show Pack'), [(row.get('loc'), row.get('label')) for row in rows])

    def test_season_leaders_and_awards(self):
        import dd_mini
        self.call('arena_mini_season.enter', run_id=1, start_new=1)
        run = dict(self.dd.state['mini_season'])
        hitter, starter = run['squad']['lineup'][0][0], run['squad']['starters'][0]
        run['player_stats'] = {str(hitter): dict(at_bats=4, hits=2, total_bases=5, home_runs=1),
                               str(starter): dict(pitching_games=1, pitching_innings_pitched=27, pitching_strike_outs=9)}
        self.dd.save(dd_mini.with_run(self.dd.state, dd_mini.CLASSIC, run))
        stats = self.call('arena_mini_season.enter', run_id=1).find('mini_season/stats')
        self.assertEqual((stats.get('avg_show'), stats.get('sv_show'), stats.find('avg_leader').get('value')), ('1', '0', '.500'))
        awards = self.call('arena_mini_season.awards', run_id=1).find('awards')
        self.assertEqual(awards.find('mvp/mvp_leader').get('item_id'), str(hitter))
        self.assertEqual(awards.find('cy/cy_leader').get('item_id'), str(starter))
        self.assertEqual(awards.find('stats/k_leader').get('value'), '9')

    def test_the_shop_shows_pack_odds(self):
        product = next(row for row in self.call('show_shop_product.view').iter('product') if row.get('odds_valid') == '1')
        odds = product.find('odds')
        self.assertEqual((odds.get('or_better_flag'), odds.get('ratio')[:2]), ('1', '1:'))
        self.assertGreaterEqual(int(odds.get(dd_economy.ODDS_RANK)), 80)


class LocalAccount(unittest.TestCase):
    def test_the_account_has_the_id_of_its_club(self):
        """The title knows the player's own club by it; else a Mini Season's menus show the CPU club's logo for it."""
        import dd
        import login
        self.assertEqual({login.ACCOUNT.account_id, dd.LOCAL_ACCOUNT_ID}, {dd.TEAM_ID})


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class SquadScreenTabs(DiamondDynasty):
    def setUp(self):
        super().setUp()
        self.srv.close()
        self.start({'unlock_all_cards': True})
        self.make_team()

    def test_generate_best_squad_fills_every_slot_with_better_cards(self):
        before = int(self.call('arena_squad.view_lineup').find('arena_lineups/stats').get('ovr'))
        after = int(self.call('arena_squad.generate_lineup').find('arena_lineups/stats').get('ovr'))
        self.assertGreater(after, before)
        again = int(self.call('arena_squad.view_lineup').find('arena_lineups/stats').get('ovr'))
        self.assertEqual(again, after)

    def test_position_tabs_list_different_cards(self):
        totals = [int(self.call('arena_squad.filter_inventory', filt_pos=8, filt_type=tab, page=0)
                      .find('page_stats').get('total')) for tab in (0, 1, 2)]
        self.assertEqual(len(set(totals)), 3, totals)
        self.assertTrue(all(totals), totals)

    def test_every_build_in_the_list_shows_its_own_overall(self):
        best = int(self.call('arena_squad.generate_lineup').find('arena_lineups/stats').get('ovr'))
        self.call('arena_squad.dupe', duplicate=0)
        new = int(self.call('arena_squad.view_lineup').find('arena_lineups/stats').get('ovr'))
        self.assertGreater(best, new)
        for active in (0, 1):
            self.call('arena_squad.change', squad_index=active)
            rows = [int(s.get('ovr')) for s in self.call('arena_squad.rarity_counts').findall('squads/squad')]
            self.assertEqual(rows, [best, new], f'active build {active}')

    def test_squad_options_and_build_ratings(self):
        reply = self.call('arena_squad.rarity_counts')
        self.assertEqual([o.get('type') for o in reply.findall('squad_options/existing/opt')], ['0', '1', '2', '3'])
        self.assertGreater(int(reply.find('squads/squad').get('ovr')), 0)


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class Cosmetics(DiamondDynasty):
    def setUp(self):
        super().setUp()
        romfs = self.game_dir / 'game' / 'romfs'
        acc = romfs / 'PS4' / 'CHARACTERS' / 'MASTERFILES' / 'ACCESSORIES'
        acc.mkdir(parents=True)
        (acc / 'ACCMODELS_BATSKINS.CSV').write_text(
            '#\nT, SKIN, 0,  0, DG_BAT, TXC_mlb26,    TXN_mlb26,     TX_NOP,  TX_FLAT, style_113\n'
            'T, SKIN, 11,  0, DG_BAT, TXC_birdo,    TXN_birdo,     TX_NOP,  TX_FLAT, style_124\n#\n')
        (acc / 'ACCPARTS_BATSKINS.CSV').write_text(
            '# Color Maps\nTXC_mlb26,   batskin_mlb26thejudge-color\nTXC_birdo,   batskin_birdofprey-color\n')
        live = romfs / 'CROSS' / 'LIVE'
        live.mkdir(parents=True)
        for name in ('BATSKIN_BIRDOFPREY', 'SOCK_STANCE_FLAME', 'SOCK_STANCE_THESHOW26', 'ICON_GOAT_GOLD_LG',
                     'ICON_FINEST_LG', 'ICON_SEA_RETRO_LG', 'PROFILEBANNER_SANDLOT_SM', 'PROFILEBANNER_SEA_SM'):
            (live / f'{name}.WEBP').write_bytes(b'RIFF')
        rtts = romfs / 'FRONTEND' / 'RTTS'
        rtts.mkdir(parents=True, exist_ok=True)
        (rtts / 'INVENTORYDATA.XML').write_bytes(b'<inventory>\r\n\t<brands><brand id="19" name="Bat Skin^r^"/></brands>'
                                                 b'\r\n\t<items>\r\n\t\t<item id="1" type_id="2"/>\r\n'
                                                 b'\t</items>\r\n</inventory>\r\n')
        unis = romfs / 'FRONTEND' / 'UNIFORMS'
        unis.mkdir(parents=True)
        akron = [dict(teamabb='AKR', gameid=71, assetname=a, id=i, home_away=h, hideInFE=0, dpy_name=d,
                      teamname='Akron Rubberducks') for a, i, h, d in
                 (('home', 385, 1, 'Home'), ('away', 386, 0, 'Road'), ('alt1', 1250, 1, 'Alternate 1'),
                  ('copa', 1340, 1, 'Copa'))]
        bp = dict(teamabb='AKR', gameid=71, assetname='bph', id=9999, home_away=1, hideInFE=1, dpy_name='BP')
        (unis / 'MLBUNIS.JSON').write_bytes(json.dumps({'uniforms': akron + [bp]}).encode('utf-8-sig'))
        (live / 'UNI_AKR-ALT1.WEBP').write_bytes(b'RIFF')
        audio = romfs / 'NSW' / 'AUDIO'
        audio.mkdir(parents=True)
        (audio / 'STADIUMSFX.KEY').write_bytes(
            b'<SAMPLEFILES>\r\n<SAMPLEFILE value="101">Unlockables\\63 Airplane.wav</SAMPLEFILE>\r\n'
            b'<SAMPLEFILE value="166">Unlockables\\132_Juuuust a bit outside.wav</SAMPLEFILE>\r\n</SAMPLEFILES>')
        (audio / 'STADIUMSFX.CTL').write_bytes(b'SCTL')
        (audio / 'PXP.KEY').write_bytes(
            b'<SAMPLEFILE value="44312" script="Adios pelota!">BS\\Play By Play\\Home Run Result\\Unlockable For '
            b'Approval\\PBP_HRResult_Unlockable_038.wav</SAMPLEFILE>\r\n'
            b'<SAMPLEFILE value="44291" script="Swing, and that one&apos;s hammered. Deep drive. Way back there! '
            b'Buh-bye.">BS\\Play By Play\\Hit Call\\No Doubt HR\\Unlockable For Approval\\'
            b'PBP_HC_HomeRun_AIO_Unlockable_046.wav</SAMPLEFILE>\r\n')
        common = romfs / 'FRONTEND' / 'COMMON'
        common.mkdir(parents=True)
        (common / 'CUSTOMTEAMAUDIO.XML').write_bytes(
            b'<?xml version="1.0" encoding="utf-16"?>\r\n<root><status><id>0</id><message>OK</message></status>'
            b'<response><teams total="2"><team name="Mariners" index="2129" /><team name="Sounders" index="2297" />'
            b'</teams><locations total="1"><location name="Seattle" index="1167" /></locations></response></root>')
        import dd_cosmetics
        dd_cosmetics._CACHE.clear()
        dd_cosmetics._UNIS.clear()
        dd_cosmetics._SOUNDS.clear()
        dd_cosmetics._CALLS.clear()
        import ddbridge
        ddbridge._AUDIO.clear()
        self.srv.close()
        self.start()
        self.make_team()

    def test_equipment_and_unlockables_are_owned(self):
        bats = self.call('inventory.view_collection', filter_type='Equipment', filter_special='Bat',
                         filter_series='Default').findall('items/item')
        self.assertEqual([(b.get('texture_name'), b.get('style_name')) for b in bats],
                         [('ddeq_mlb26thejudge', 'style_113'), ('BATSKIN_BIRDOFPREY', 'style_124')])
        socks = self.call('inventory.view_collection', filter_type='Equipment', filter_special='Socks').findall(
            'items/item')
        self.assertEqual([s.get('sock_type_id') for s in socks], [str(n) for n in range(1, 24)])
        self.assertEqual([b.get('servoy_equipment_id') for b in bats], ['130', '141'])
        self.assertEqual(self.call('inventory.view_collection', filter_type='Unlockable',
                                   filter_special='Walk-up Music').findall('items/item'), [])
        self.assertEqual({(b.get('brand_id'), b.get('brand_name')) for b in bats}, {('19', 'Bat Skin^r^')})

    def test_icons_and_banners_are_the_sites_items(self):
        page = self.call('inventory.view_collection', filter_type='Unlockable', filter_series='Default Series')
        icons = page.findall('items/item')                      # not ICON_FINEST, a picture without an item
        self.assertEqual([(i.get('name'), i.get('rarity_id')) for i in icons],
                         [('G.O.A.T.ER Icon', '4'), ('Seattle Mariners 1981-1986 Icon', '3')])
        self.assertEqual((icons[0].get('texture_name'), icons[0].get('texture_name_lg')), ('ICON_GOAT_GOLD', 'ICON_GOAT_GOLD_LG'))
        self.assertEqual((icons[0].get('category_name'), icons[0].get('sub_category_name')), ('Universal Profile', 'Icons'))
        tabs = page.find('dynamic_filters/filter_special')
        self.assertEqual((tabs.get('values').split(',')[:2], tabs.get('default_value')), (['Icons', 'Banners'], 'Icons'))
        page = self.call('inventory.view_collection', filter_type='Unlockable', filter_series='Default', filter_special='Banners')
        self.assertEqual([(i.get('name'), i.get('texture_name')) for i in page.findall('items/item')],
                         [('Seattle Mariners Banner', 'PROFILEBANNER_SEA_SM'), ('The Lot Banner', 'PROFILEBANNER_SANDLOT_SM')])
        self.assertEqual(page.find('dynamic_filters/filter_special').get('default_value'), 'Banners')

    def test_without_the_switch_only_earned_cosmetics_are_there(self):
        import dd_economy
        import ddbridge
        lot = next(item for item, row in dd_economy.ITEMS.items() if row[0] == 'The Lot Banner')
        ddbridge.SETTINGS['unlock_all_cosmetics'] = False
        names = lambda tab: [i.get('name') for i in self.call('inventory.view_collection', filter_type='Unlockable',     # noqa: E731
                                                              filter_special=tab).findall('items/item')]
        self.assertEqual(names('Banners'), [])
        dd = ddbridge.DD
        dd.save(dict(dd.state, owned_items={**dd.state.get('owned_items', {}), str(lot): 1}))
        self.assertEqual((names('Banners'), names('Icons')), (['The Lot Banner'], []))

    def test_what_a_pack_gives_is_there_to_equip(self):
        import dd_cosmetics
        dd = ddbridge.DD
        ddbridge.SETTINGS['unlock_all_cosmetics'] = False
        kit, sound = dd_cosmetics.UNIFORM_BASE + 1250, dd_cosmetics.SOUND_BASE + 63
        dd.save(dict(dd.state, owned_items={**dd.state.get('owned_items', {}), str(kit): 2, str(sound): 1},
                     no_sell_items={str(sound): 1}))
        kits = self.call('inventory.view_collection', filter_type='Unlockable', filter_special='Uniforms')
        self.assertEqual([(row.get('unlock_id2'), row.get('quantity'), row.get('no_sell'))
                          for row in kits.findall('items/item')], [('1250', '2', '-1')])
        sounds = self.call('inventory.view_collection', filter_type='Unlockable', filter_special='Stadium Sounds')
        self.assertEqual([(row.get('name'), row.get('texture_name'), row.get('no_sell'))
                          for row in sounds.findall('items/item')], [('Airplane', 'UNLOCKABLE_STADIUMSOUNDS', '0')])
        owned = {row.get('id') for row in self.call('inventory.view').findall('items/item')}
        self.assertEqual({str(sound), '874046'} & owned, {str(sound)})
        # a shop item takes the name of the game's own with its picture
        self.assertEqual(dd_economy.item_fields(dd, 541011)['name'], 'The Lot Banner')
        self.assertEqual(dd_economy.item_fields(dd, 541011)['category_id'], dd_cosmetics.LOOKS_CATEGORY)
        # packs draw from what the install has; with too little there, from their stand-ins
        self.assertEqual(dd_economy.offers(dd, dd_economy.PACKS[dd_economy.BATSKIN]),
                         [list(dd_economy.PACKS[dd_economy.BATSKIN].choices)])
        with mock.patch.object(dd_economy, 'randbelow', lambda chance: 0):
            self.assertIn(dd_economy.assorted_item(dd), dd_cosmetics.catalogue(dd.romfs))

    def test_uniform_selection_lists_every_kit_and_wears_the_pick(self):
        kits = self.call('inventory.view_collection', filter_type='Unlockable', filter_special='Uniforms',
                         filter_series='Default').findall('items/item')
        self.assertEqual([(k.get('unlock_id'), k.get('unlock_id2')) for k in kits],
                         [('71', '385'), ('71', '386'), ('71', '1250'), ('71', '1340')])   # not the hidden BP kit
        self.assertEqual(kits[2].get('name'), 'Akron RubberDucks Alternate 1')
        self.assertEqual(kits[2].get('sub_texture_name'), 'UNI_AKR-ALT1')
        # What the game sends: a team slot alone, or team slot, jersey, pants and cap as 16-bit fields (Akron Copa)
        packed = 71 | 1340 << 16 | 1340 << 32 | 1340 << 48
        self.call('arena_team.update_uniform_id', home_uniform_id=packed, away_uniform_id=71)
        team = self.call('arena_team.current').find('arena_team')
        self.assertEqual(team.get('home_uniform_team_id'), str(packed))
        self.assertEqual(team.get('away_uniform_team_id'), '71')
        self.call('arena_team.update_uniform_id', home_uniform_id=packed, away_uniform_id=10000)
        self.assertEqual(self.call('arena_team.current').find('arena_team').get('away_uniform_team_id'), '10001')

    def test_stadium_sounds_are_owned_by_their_unlockable_index(self):
        sounds = self.call('inventory.view_collection', filter_type='Unlockable', filter_special='Stadium Sounds',
                           filter_series='Default').findall('items/item')
        self.assertEqual([(s.get('unlock_id'), s.get('category_id'), s.get('sub_category_id')) for s in sounds],
                         [('63', '10001', '10001'), ('132', '10001', '10001')])
        self.assertEqual(sounds[0].get('name'), 'Airplane')
        calls = self.call('inventory.view_collection', filter_type='Unlockable',
                          filter_special='Home Run Calls').findall('items/item')
        self.assertEqual(sorted((c.get('sub_category_id'), c.get('unlock_id'), c.get('name')) for c in calls),
                         [('10002', '16', 'Buh Bye'), ('10003', '46', 'Adios Pelota!')])
        owned = {i.get('id') for i in self.call('inventory.view').findall('items/item')}
        self.assertTrue({'873063', '874046', '875016'} <= owned)     # unlocked on the Audio Unlockables screen
        import dd_cosmetics
        # the Audio Unlockables screen reads its rows from the catalog
        catalog = '\n'.join(dd_cosmetics.catalog_lines(self.game_dir / 'game' / 'romfs'))
        self.assertIn('sub_category_id="10001" sub_texture_name="" texture_name="" type_id="7" unlock_id="63"', catalog)
        self.assertIn('sub_category_id="10003"', catalog)

    def test_name_and_details_and_announcer_names_are_kept(self):
        audio = self.call('arena_audio.view')
        self.assertEqual([t.get('index') for t in audio.findall('teams/team')], ['2129', '2297'])
        self.assertEqual(audio.find('locations/location').get('name'), 'Seattle')
        self.call('arena_team.edit_team', arena_team_id=10001, name='Sounders', abbreviation='SBC',
                  location='Salish', primary_hue=152, audio_comm_location=1167, audio_comm_name=2297)
        team = self.call('arena_team.current').find('arena_team')
        self.assertEqual((team.get('name'), team.get('abbreviation'), team.get('location')),
                         ('Sounders', 'SBC', 'Salish'))
        self.assertEqual((team.get('audio_comm_location'), team.get('audio_comm_name')), ('1167', '2297'))
        self.call('arena_team.edit_team', arena_team_id=10001, name='', abbreviation='TOOLONG')
        team = self.call('arena_team.current').find('arena_team')
        self.assertEqual((team.get('name'), team.get('abbreviation')), ('Sounders', 'SBC'))

    def test_team_equipment_keeps_what_is_equipped(self):
        bat = self.call('inventory.view_collection', filter_type='Equipment', filter_special='Bat').find('items/item')
        self.call('arena_team.equip', item_id=bat.get('id'))
        items = self.call('arena_team.team_items', card_data=1).findall('items/item')
        self.assertEqual([i.get('id') for i in items], [bat.get('id')])

    def test_equipment_goes_into_the_game_catalog_and_the_game_setup(self):
        import xml.etree.ElementTree as ET2
        path = self.game_dir / 'game' / 'romfs' / 'FRONTEND' / 'RTTS' / 'INVENTORYDATA.XML'
        items = ET2.fromstring(path.read_bytes()).findall('items/item')
        self.assertEqual(len(items), 1 + 2 + 23 + 4)  # the game's own, 2 bat skins, 23 sock styles, 4 audio
        self.assertTrue(path.with_name('INVENTORYDATA.XML.dd-orig').exists())
        self.srv.close()
        self.start()                               # a second start leaves one block
        self.assertEqual(len(ET2.fromstring(path.read_bytes()).findall('items/item')), 30)
        sock = self.call('inventory.view_collection', filter_type='Equipment', filter_special='Socks').find('items/item')
        self.call('arena_team.equip', item_id=sock.get('id'), item_slot=14)
        team = self.call('arena_team.view', squad_type=0).find('arena_team')
        self.assertEqual(team.get('item_slot_14'), sock.get('id'))


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class LineupPositions(unittest.TestCase):
    def test_any_position_player_may_play_any_lineup_spot(self):
        import dd
        game = dd.DiamondDynasty.__new__(dd.DiamondDynasty)
        game.cards = dd.load_players(STATS)
        hitters = [c for c in game.cards.values() if c.position > 1]
        catcher = next(c for c in hitters if c.position == 2)
        squad = {'lineup': [[catcher.item, 3]], 'bench': [], 'starters': [], 'relief': []}
        self.assertTrue(all(game.cards[i].position > 0 for i, _ in squad['lineup']))


class AccessoryFields(unittest.TestCase):
    """Fastball port: the ACCESSORIES group uses the equipment column list's own field names (main+0x985698)."""

    GAME_NAMES = (
        'ArmBandNumbers LeftArmBandStyle RightArmBandStyle BaserunningWristGuard BaserunningWristGuardHands '
        'BatGripPattern BatTapeStyle BatTarAmount BattingGloveHands BattingGloves TurtleNeck GloveFingerOut '
        'CapBrimType ChestProtector CatcherMask CatcherShinGuard ChinGuard CompSleeves CompSleeveLeft '
        'CompSleeveRight ElbowGuard FeatureEyeBlack GlassesOnCap GlassesUse GlovePattern GlovesInPocket '
        'GloveWebStyle HelmetFlaps HelmetStyle HelmetTarAmount NecklaceType PantsType CompSleevesPattern '
        'ElbowGuardPattern ShinGuardPattern WristBracesPattern ShinGuard ShinGuardType LeftSleeveStyle '
        'RightSleeveStyle SockBrand WristBandNumbers LeftWristBandStyle RightWristBandStyle WristBraces '
        'WristTapeLeft WristTapeRight AccessoryColor BatGloveOnGloveHand KneeSavers WristBraceLeft '
        'WristBraceRight').split()

    def test_every_game_field_is_sent(self):
        import dd
        fields = json.loads(dd.accessories_json(bytes(86)))
        self.assertEqual(sorted(fields), sorted(self.GAME_NAMES))

    def test_fields_come_from_the_row(self):
        import dd
        row = bytearray(86)
        struct.pack_into('<3I', row, 0, 0x80000006, 0x81120080, 526546)
        row[14:74] = bytes(range(60))
        row[74:86] = bytes([0, 85, 4, 19, 19, 0, 25, 0, 3, 4, 21, 0])
        fields = json.loads(dd.accessories_json(row))
        self.assertEqual(fields['BattingGloves'], 85)
        self.assertEqual(fields['ElbowGuard'], 25)
        self.assertEqual(fields['SockBrand'], 1)
        self.assertEqual(fields['PantsType'], 3)
        self.assertEqual(fields['AccessoryColor'], list(range(60)))


class GameSettings(unittest.TestCase):
    """Fastball port: mlb.cfg's MLB_DIAMOND_DYNASTY / MLB_DD_* keys (the setup and the F1 menu's tab) win."""

    def test_mlb_cfg_keys(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            install = Path(tmp)
            data = install / 'profile' / 'offline-packages'
            data.mkdir(parents=True)
            (install / 'mlb.cfg').write_text('# the setup\nMLB_DIAMOND_DYNASTY=1\nMLB_DD_MAX_STUBS = 1 ; menu\n'
                                             'TOTK_DD_UNLOCK_ALL_CARDS=0\nDD_TRACE=1\nFULLSCREEN=1\n', encoding='utf-8')
            self.assertEqual(ddbridge.cfg_settings(data), {'enabled': True, 'max_stubs': True,
                                                           'unlock_all_cards': False, 'trace': True})
            (install / 'mlb.cfg').write_text('FULLSCREEN=1\n', encoding='utf-8')
            self.assertEqual(ddbridge.cfg_settings(data), {})


class CardSeries(unittest.TestCase):
    """Cards from a series the site has not listed yet show as a listed one and keep their own name."""
    SERIES = {'All': -1, 'Live': 1337, 'Milestone': 10022, '2026 Topps Update Series Baseball': 10073}

    def test_unlisted_series_borrow_a_listed_id(self):
        import card_import26 as imp
        self.assertEqual(imp.display_series('Live', self.SERIES), 'Live')
        self.assertEqual(imp.display_series('2026 Topps Chrome Update Series Baseball', self.SERIES),
                         '2026 Topps Update Series Baseball')
        self.assertEqual(imp.display_series('Brand New Series', self.SERIES), 'Milestone')
        for name, series in (('All', self.SERIES), ('Live', {'Milestone': 10022}), ('X', {'Live': 1337})):
            with self.subTest(name=name), self.assertRaises(ValueError):
                imp.display_series(name, series)


class PostGameProgress(DiamondDynasty):
    def test_the_post_game_gets_every_program_with_its_goals_and_nothing_else(self):
        self.make_team()
        reply = self.call('program.all_progress')
        rows = {row.get('id'): row for row in reply.findall('program')}
        programs = (*dd_programs.PROGRAMS.values(), *dd_affinity.PROGRAMS)
        self.assertEqual(len(rows), len(programs) + 1)                          # and the XP path
        for program in programs:
            goals = rows[str(program.id)].findall('stages/stage/goals')
            self.assertEqual(len(goals), 1)         # the title reads the first list only
            self.assertEqual([goal.get('name') for goal in goals[0]], [task.name for task in dd_programs.shown(program)])
            view = self.call('program.view', program_id=program.id).find('program')
            self.assertEqual({goal.get('id') for goal in goals[0]},
                             {goal.get('id') for goal in view.iter('goal')})
        self.assertIsNone(reply.find('.//item'))


class ProgramGoals(unittest.TestCase):
    def test_a_tile_counts_its_tasks_by_kind(self):
        program = next(p for p in dd_programs.PROGRAMS.values() if any(t.stat == 'moment' for t in p.tasks))
        moments = [t for t in program.tasks if t.stat == 'moment']
        counts = dd_programs.tile_counts(program, {moments[0].key: moments[0].target * moments[0].scale})
        self.assertEqual((counts['num_moments'], counts['num_moments_complete']), (len(moments), 1))
        self.assertEqual(counts['num_missions_complete'], 0)



class Affinity(DiamondDynasty):
    """Team Affinity (dd_affinity.py): SDS's rewards for each club."""

    def steps(self, club):
        """What the steps of a club's program show: "2x Pack", "Player", "Stubs 1500"."""
        path = self.call('program.view', program_id=dd_affinity.TRACKS[club].id).find('program')
        rows = []
        for row in path.findall('rewards/reward'):
            extra = row.find('extras/extra')
            count = int(row.find('item').get('quantity'))
            rows.append(f"{row.get('name')} {extra.get('amount')}" if count == 0 else
                        f'{count}x ' * (count > 1) + row.get('name'))
        return rows

    def test_the_steps_are_sds_s(self):
        self.make_team()
        tigers, orioles = self.steps(7), self.steps(0)
        self.assertEqual(tigers, [
            'Tiger Growl', 'TA Tigers', 'Detroit Tigers 1995-1997 Icon', 'Detroit Tigers Banner', 'Curtis Granderson',
            'Detroit Tigers Alternate Icon', '2x Detroit Tigers Uniform Choice Pack', 'Justin Verlander',
            'Detroit Tigers', 'Detroit Tigers Mascot Icon', 'XP 4500', 'Detroit Tigers Nike City Connect Icon',
            'Detroit Tigers Nike City Connect Banner', 'Nike City Connect Detroit Tigers', 'Hal Newhouser',
            'Detroit Tigers Uniform Choice Pack', "2x Ballin' is a Habit Pack", 'Stubs 1500',
            'Detroit Tigers Uniform Choice Pack', 'Hank Greenberg'])
        uniforms = 'Baltimore Orioles Uniform Choice Pack'
        self.assertEqual(orioles[11:], [uniforms, 'The Show Pack', "Ballin' is a Habit Pack", 'Adam Jones', uniforms,
                                        "Ballin' is a Habit Pack", 'Stubs 1500', uniforms, "Darren O'Day"])
        for program in dd_affinity.TRACKS:          # both Jolt cards without the goal that can be repeated
            self.assertEqual(sum(task.points for task in program.tasks if not task.repeatable), program.levels[-1][0])

    def test_the_bars_under_the_logos(self):
        self.make_team()

        def bars():
            reply = self.call('program.team_progress')
            return [int(row.get('progress')) for row in reply.findall('team_progress')], len(reply)

        self.assertEqual(bars(), ([0] * 30, 30))
        state, track = ddbridge.DD.state, dd_affinity.TRACKS[13]
        ddbridge.DD.save(dict(state, dd_programs={**state.get('dd_programs', {}), str(track.id): dict(
            points=track.maximum, tiers=[step for step, _ in track.levels], units={}, receipts=[])}))
        self.assertEqual({club: share for club, share in enumerate(bars()[0]) if share},
                         {13: 100 * track.maximum // (track.maximum + dd_affinity.FANS[13].maximum)})

    def test_the_fan_program_names_the_records(self):
        said = {club: [task.description for task in dd_affinity.FANS[club].tasks] for club in (1, 11, 13, 26)}
        self.assertEqual(said[1][7], "Tally 240 hits with Red Sox players to match Wade Boggs' 1985 season.")
        self.assertEqual(said[11][10], "Tally 404 home runs with Angels players to match Mike Trout's all-time Angels "
                                       "record through the 2025 season.")
        self.assertEqual(said[13][7], 'Tally 262 hits with Mariners players.')
        self.assertEqual(said[13][:2], [
            'Tally 500 Parallel XP with Jolt Mike Cameron.', 'Tally 500 Parallel XP with Contributor Adrian Beltré. '
            'Complete the Mariners Live Series Collection to unlock Adrian Beltré!'])
        self.assertEqual(said[26][8], "Tally 49 home runs with Rockies players to match Larry Walker's 1997 and Todd "
                                      "Helton's 2001 seasons.")

    def test_a_uniform_pack_offers_the_club_s_own(self):
        rows = [dict(teamabb='DET', gameid=7, id=number, assetname=name, home_away=int(home), dpy_name=shown,
                     teamname='Detroit Tigers') for number, name, home, shown in (
            (81, 'home', 1, 'Home'), (86, 'away', 0, 'Road'), (87, 'tb0a', 0, 'Road 1968'),
            (88, 'tb0h', 1, 'Home 1968'), (89, 'cc1h', 1, 'City Connect'), (90, 'alth', 1, 'Alternate Home'),
            (91, 'jul4', 1, 'MLB July 4th'))]
        path = self.game_dir / 'game' / 'romfs' / 'FRONTEND' / 'UNIFORMS' / 'MLBUNIS.JSON'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(uniforms=rows)))
        self.srv.close()
        cosmetics = dd_economy.dd_cosmetics
        cosmetics._UNIS.clear()
        cosmetics._CACHE.clear()
        self.start()
        self.make_team()
        state = dict(ddbridge.DD.state)
        pack, _ = dd_rewards.grant(ddbridge.DD, state, dd_affinity.TRACKS[7].levels[6][1][0])
        ddbridge.DD.save(state)
        offered = self.call('inventory.draft_pack_open', item_id=pack).findall('draft/picks_current/item')
        self.assertEqual([row.get('name') for row in offered], [
            'Detroit Tigers Alternate Home', 'Detroit Tigers Home 1968', 'Detroit Tigers Road 1968'])
        self.call('inventory.draft_pack_submit_picks', item_draft_pack_id=pack, current_round=0,
                  item_pick_ids=offered[2].get('id'))
        self.assertIn(str(870087), ddbridge.DD.state['owned_items'])

    def test_an_older_save_gets_the_cards_of_its_steps(self):
        self.make_team()
        state = dict(ddbridge.DD.state)
        old = str(dd_rewards.CardSpec('Orioles Future Stars Player', 'Future Stars', 83).standin)
        state.update(owned_items={**state.get('owned_items', {}), old: 1}, no_sell_items={old: 1},
                     dd_programs={'26500': dict(points=20000, tiers=[2500, 5000, 10000, 15000, 20000], units={})})
        state.pop('affinity_cards', None)
        dd_programs.adopt(state)
        ddbridge.DD.save(state)
        for _ in range(2):
            dd_affinity.adopt(ddbridge.DD)
        mussina = str(dd_rewards.resolve(ddbridge.DD, dd_affinity.TRACKS[0].levels[4][1][0].value))
        owned = ddbridge.DD.state['owned_items']
        self.assertEqual((owned.get(old), owned.get(mussina)), (None, 1))


class Wheel(DiamondDynasty):
    """The bonus wheel after a program's last level (dd_wheel.py)."""

    def past_the_path(self, xp, **path):
        self.make_team()
        self.dd = ddbridge.DD
        self.dd.save(dict(self.dd.state, packs={}, progression=dict(xp=xp, stars=0, stats={}, **path)))

    def paid(self):
        """(packs, Stubs) the wheel has paid."""
        return len(self.dd.state['packs']), self.dd.state.get('program_stubs', 0)

    def spin(self):
        game = self.call('reward_game.start', slot_count=49, program_id=26026).find('reward_game/unlimited_rewards')
        squares = [int(row.get('tier')) for row in game.findall('unlimited_reward')]
        prizes = game.findall('unlimited_reward_possibility')
        won = game.find('selected_reward')
        self.assertEqual((len(squares), [row.get('slot_id') for row in prizes]), (49, list('012345')))
        self.assertEqual(int(won.get('tier')), squares[int(won.get('index'))])
        self.assertEqual(ET.tostring(won.find('item')), ET.tostring(prizes[int(won.get('slot_id'))].find('item')))
        return won

    def test_every_30000_xp_past_the_last_level_is_one_spin(self):
        self.past_the_path(462500)
        for left in (2, 1):
            path = self.call('program.view', program_id=26026).find('program')
            self.assertEqual((path.get('has_unlimited_reward'), path.get('unlimited_tickets_earned')), ('True', '30000'))
            before = self.paid()
            won = self.spin()
            after = self.paid()
            self.assertEqual((after[0] - before[0], after[1] - before[1]),
                             (0, int(won.get('stubs'))) if int(won.get('stubs')) else (1, 0))
            self.assertEqual(self.spin().attrib, won.attrib)        # asked again: the same one, not paid twice
            self.assertEqual(self.paid(), after)
            self.call('reward_game.finish', program_id=26026)
        path = self.call('program.view', program_id=26026).find('program')
        self.assertEqual((path.get('has_unlimited_reward'), path.get('unlimited_tickets_earned')), ('False', '2500'))
        self.assertIn('Earn more XP', ddbridge.dd_reply('reward_game.start', {'slot_count': 49}))
        self.assertTrue(all(not pack['no_sell'] for pack in self.dd.state['packs'].values()))

    def test_rewards_already_given_by_an_earlier_version_count_as_spins(self):
        self.past_the_path(462500, bonus_claims=2)
        path = self.call('program.view', program_id=26026).find('program')
        self.assertEqual(path.get('has_unlimited_reward'), 'False')

    def test_the_multiplayer_program_has_its_own_wheel(self):
        self.past_the_path(0)
        last = dd_programs.PROGRAMS[dd_programs.FOREVER].levels[-1][0]
        self.dd.save(dict(self.dd.state, dd_programs={str(dd_programs.FOREVER): dict(points=last + 31000, bonus=0)}))
        row = self.call('program.view', program_id=dd_programs.FOREVER).find('program')
        self.assertEqual((row.get('has_unlimited_reward'), len(row.findall('unlimited_rewards/unlimited_reward'))),
                         ('True', 6))
        self.call('reward_game.start', slot_count=49, program_id=dd_programs.FOREVER)
        self.assertEqual(self.dd.state['dd_programs'][str(dd_programs.FOREVER)]['bonus'], 1)
        self.assertEqual(self.dd.state['progression'].get('bonus_claims', 0), 0)

    def test_the_post_game_comes_back_after_the_wheel(self):
        self.past_the_path(431000)
        first = self.call('mlb_game.view_post_game').find('post_game/program')
        self.assertEqual((first.get('is_featured_program'), len(first.findall('unlimited_rewards/unlimited_reward'))),
                         ('True', 6))
        bar = self.call('reward_game.update_xp').find('program')
        self.assertEqual((bar.get('has_unlimited_reward'), bar.get('tickets_consumed')), ('True', 'true'))
        self.spin()
        self.call('reward_game.finish')
        self.assertIsNotNone(self.call('mlb_game.view_post_game').find('post_game/program'))
        bar = self.call('reward_game.update_xp').find('program')
        self.assertEqual((bar.get('has_unlimited_reward'), bar.get('unlimited_tickets_earned')), ('False', '1000'))


class December(DiamondDynasty):
    """show26-pc 0.1.17 and 0.1.18: the Holiday Bundle and the lineup picker."""

    def test_holiday_bundle_is_free_once(self):
        import dd_economy
        self.make_team()
        offer = next(row for row in self.call('show_shop_product.view').iter('product')
                     if row.get('name') == 'Holiday Bundle')
        self.assertEqual((offer.get('cost'), offer.get('purchase_limit')), ('0', '1'))
        self.call('show_shop_product.buy', product_id=dd_economy.HOLIDAY, quantity=1)
        self.assertIn(dd_economy.HOLIDAY, [pack['product'] for pack in ddbridge.DD.state['packs'].values()])

    def test_lineup_picker_pages_through_every_owned_card(self):
        self.make_team()
        dd_ = ddbridge.DD
        extra = [item for item, card in dd_.cards.items() if card.position == 8][:20]
        dd_.save(dict(dd_.state, owned_items={**dd_.state.get('owned_items', {}), **{str(i): 1 for i in extra}}))
        first = self.call('arena_squad.filter_inventory', filt_pos=8, page=0)
        seen = []
        for page in range(4):
            cards = self.call('arena_squad.filter_inventory', filt_pos=8, page=page).findall('arena_cards/arena_card')
            self.assertLessEqual(len(cards), 7)
            seen += [card.get('item_id') for card in cards]
        self.assertGreater(len(set(seen)), 14, first.find('page_stats').attrib)


class SdsTitles(unittest.TestCase):
    """The seasons, maps and items carry the game's own titles."""

    def test_mini_seasons_are_the_sixteen_of_the_game(self):
        import dd_mini
        self.assertEqual([season.name for season in dd_mini.SEASONS.values()], [
            'Classic Mode', '2026 Finest', 'Spooky', 'Postseason', 'Moonshot', 'Pipeline', 'Trade Deadline',
            'Hall of Fame', '2026 All-Star Game', 'Gauntlet', 'Summer', 'Vintage', 'Mural', 'Cityscapes',
            'New Threads', 'World Baseball Classic'])
        self.assertEqual(dd_mini.active_id({'mini_active': 34750}), 1)      # the season that was taken out

    def test_nothing_is_called_local(self):
        import dd_conquest_catalog
        import dd_economy
        import dd_quest
        names = [board.name for board in dd_conquest_catalog.BOARDS.values()]
        self.assertEqual(len(names), len(set(names)))
        names += [quest.name for quest in dd_quest.QUESTS.values()]
        names += [row[0] for row in (*dd_economy.ITEMS.values(), *dd_economy.REWARD_CARDS.values())]
        names += [text for pack in dd_economy.PACKS.values() for text in (pack.name, pack.description)]
        names += [program.name for program in dd_programs.PROGRAMS.values()]
        self.assertEqual([name for name in names if 'local' in name.lower()], [])


# The live game's totals for each season: missions, Stubs, XP, prize cards, The Show Packs (bundles opened) and
# Ballin' packs, from showzone.gg/mini-seasons. The Mural mission count is not shown there.
SDS_SEASONS = {
    'Classic Mode': (19, 3500, 20000, 0, 53, 5), '2026 Finest': (19, 1750, 20000, 0, 20, 9),
    'Spooky': (22, 1750, 30000, 4, 60, 14), 'Postseason': (17, 1750, 30000, 0, 30, 12),
    'Moonshot': (21, 1750, 30000, 0, 26, 12), 'Pipeline': (21, 1750, 30000, 0, 21, 3),
    'Trade Deadline': (17, 1750, 30000, 0, 21, 2), 'Hall of Fame': (18, 1750, 15000, 0, 31, 3),
    '2026 All-Star Game': (19, 1750, 30000, 0, 42, 7), 'Gauntlet': (24, 1750, 15000, 1, 34, 6),
    'Summer': (22, 1750, 15000, 4, 29, 3), 'Vintage': (21, 1750, 15000, 4, 17, 5),
    'Mural': (22, 1750, 15000, 4, 32, 8), 'Cityscapes': (19, 1750, 15000, 4, 17, 3),
    'New Threads': (19, 2250, 25000, 3, 12, 7), 'World Baseball Classic': (14, 1000, 15000, 4, 34, 3),
}


class SdsMiniSeasons(unittest.TestCase):
    def test_every_choice_pack_has_something_to_choose(self):
        """The Rewind pack of the XP path: the 20 players of the first nine Innings' paths, then their 18 bosses."""
        sizes = {number: tuple(len(options) for _, options in dd_rewards.PACK_RULES[number].rounds)
                 for number, pack in dd_economy.PACKS.items() if pack.choice_sizes}
        self.assertEqual([dd_economy.PACKS[number].name for number, size in sizes.items() if not size or 0 in size], [])
        self.assertEqual(sizes[dd_economy.REWIND], (20, 18))

    def test_rewards_add_up_to_the_live_seasons(self):
        import dd_economy
        import dd_mini

        def shows(reward):
            if reward.kind != 'pack':
                return 0
            rule = dd_rewards.PACK_RULES.get(reward.value)
            return sum(map(shows, rule.contents)) if rule and rule.contents else int(reward.value == dd_economy.SHOW_PACK)

        for season in dd_mini.SEASONS.values():
            rewards = [reward for goal in season.goals for reward in goal.rewards]
            total = lambda kind: sum(reward.value for reward in rewards if reward.kind == kind)
            with self.subTest(season=season.name):
                self.assertEqual((len(season.goals), total('stubs'), total('xp'),
                                  sum(reward.kind == 'card' for reward in rewards), sum(map(shows, rewards)),
                                  sum(reward.value == dd_economy.BALLIN for reward in rewards)), SDS_SEASONS[season.name])
        numbers = [goal.id for season in dd_mini.SEASONS.values() for goal in season.goals]
        self.assertEqual(len(numbers), len(set(numbers)))


class MiniSeasonPlayoffs(DiamondDynasty):
    """A season played through to the end."""

    def play(self, identifier, won, outcome='FINISHED', runs=(4, 1), log='', **stats):
        """The next game of a season, won or lost, as the title reports it. `runs`: the user's if won and if lost."""
        import uuid
        import dd
        import dd_mini
        season, state = dd_mini.SEASONS[identifier], ddbridge.DD
        self.call('arena_mini_season.start_game', mini_run_id=identifier)
        run = dd_mini.get_run(state.state, identifier)
        home, away = dd_mini.stage(run, season)[1]
        own, other = ('home', 'away') if home == 0 else ('away', 'home')
        clubs = dict(home=home, away=away)
        report = dict(game_uuid=str(uuid.uuid4()), scheduled=run['game_length'], outcome=outcome, sub_mode=6,
                      teams={side: dd_mini.table_team(state, season, club, dd.TEAM_ID, dd.LOCAL_ACCOUNT_ID)['id']
                             for side, club in clubs.items()},
                      players={own: dd.LOCAL_ACCOUNT_ID, other: 0},
                      totals={own: dict(runs=runs[not won], hits=5, errors=0), other: dict(runs=2, hits=5, errors=0)},
                      progress_stats={own: stats}, line_score=dict(home={}, away={}), log=log)
        self.assertEqual(dd_mini.record_result(state, report, '', dd.LOCAL_ACCOUNT_ID, 'Me', '', dd.TEAM_ID), 'accepted')
        return self.call('arena_mini_season.enter', run_id=identifier).find('mini_season')

    def test_the_playoffs_are_best_of_five(self):
        self.make_team()
        self.call('arena_mini_season.enter', run_id=34100, start_new=1, game_length=3, season_length=7)
        for _ in range(7):
            mini = self.play(34100, True)
        wins = lambda: [(row.get('index'), row.get('wins')) for row in mini.findall('team')]
        self.assertEqual((mini.get('state'), len(mini.findall('team')), mini.get('cur_game')), ('3', 6, '0'))
        self.assertEqual([row.get('known') for row in mini.findall('team')], ['1'] * 4 + ['0'] * 2)
        self.assertEqual([len(series) for series in mini.findall('schedule/series')], [5, 5])
        for won in (True, False, True):
            mini = self.play(34100, won)
        self.assertEqual((mini.get('state'), mini.get('results'), wins()[0]), ('3', '1,0,1', ('0', '2')))
        mini = self.play(34100, True)                   # three wins: on to the final, with the title's "Advance"
        self.assertEqual((mini.get('state'), mini.get('user_advanced'), wins()[4]), ('4', '1', ('0', '0')))
        mini = self.call('arena_mini_season.enter', run_id=34100).find('mini_season')
        self.assertEqual(mini.get('user_advanced'), '0')
        for _ in range(3):
            mini = self.play(34100, False)
        self.assertEqual((mini.get('state'), len(mini.findall('team'))), ('5', 6))       # the bracket once more
        mini = self.call('arena_mini_season.enter', run_id=34100).find('mini_season')
        self.assertEqual(len(mini.findall('team')), 8)                                   # then the standings

    def test_a_game_that_is_quit_is_lost(self):
        """On SDS's servers it is always a loss, and players quit their last games to reach the playoffs sooner."""
        import dd_mini
        self.make_team()
        self.call('arena_mini_season.enter', run_id=34100, start_new=1, game_length=3, season_length=7)
        for won in range(4):
            self.play(34100, True, home_runs=1)
        run = lambda: ddbridge.DD.state['mini_seasons']['34100']
        goals, qualify = dd_mini.SEASONS[34100].goals, next(goal for goal in dd_mini.SEASONS[34100].goals
                                                            if goal.stat == 'qualify')
        plays = lambda: {goal.id: run()['goal_units'].get(str(goal.id), 0) for goal in goals if goal != qualify}
        before = plays()
        mini = self.play(34100, False, outcome='QUIT', runs=(0, 5), home_runs=3)         # while ahead
        self.assertEqual((mini.get('cur_game'), mini.get('results'), run()['results'][-1]['winner'] != 0),
                         ('5', '1,1,1,1,0', True))
        self.assertEqual(sorted(run()['results'][-1]['runs']), [0, 9])
        for _ in range(2):
            mini = self.play(34100, False, outcome='QUIT', runs=(0, 0))
        self.assertEqual((mini.get('state'), plays()), ('3', before))               # the playoffs, no plays counted
        self.assertIn(str(qualify.id), {**run().get('once_goals', {}), **run().get('season_goals', {})})
        for _ in range(3):
            mini = self.play(34100, False, outcome='QUIT', runs=(0, 0), log='Hitting Difficulty is All-Star.^n^')
        self.assertEqual(mini.get('state'), '5')
        summary = self.call('arena_game.summary', uuid=[*run()['receipts']][-1]).find('arena_game_summary')
        self.assertEqual([summary.get(name) for name in ('game_type', 'skill_level_name', 'skill_level_id')],
                         ['Mini Seasons (Quit)', 'All-Star', '2'])

    def test_a_season_from_before_keeps_its_best_of_three(self):
        import dd_mini
        run = dict(results=[dict(winner=0, loser=1)] * 9, season_length=7)
        self.assertEqual(dd_mini.playoffs(run, [0, 1, 2, 3, 4, 5, 6, 7]).phase, 'final')

    def test_world_baseball_classic(self):
        import dd_wbc
        self.make_team()
        season = next(row for row in self.call('arena_mini_season.view_challenges') if row.get('mission_id') == '34800')
        self.assertEqual((season.get('theme_id'), season.get('start')), ('1', '0'))      # 1: the title's WBC pages
        reply = self.call('arena_mini_season.enter', goal_id=34800, start_new=0, team_replace_index=-1)
        self.assertEqual([(row.get('name'), row.get('special_logo_id')) for row in reply.find('squads')][13],
                         ('Korea', '107'))
        self.call('arena_mini_season.enter', goal_id=34800, start_new=1, team_replace_index=13, season_length=28)
        for won in range(4):
            mini = self.play(34800, True)
        pools = mini.findall('wbc_pools/pool')
        self.assertEqual([len(pool) for pool in pools], [5] * 4)
        self.assertEqual((pools[2][0].get('team_index'), pools[2][0].get('wins')), ('0', '4'))
        self.assertTrue(all(int(row.get('wins')) + int(row.get('losses')) == 4 for pool in pools for row in pool))
        self.assertEqual((mini.get('state'), mini.get('wbc_state')), ('3', '2'))
        # The winner of pool C plays the second of pool D, in Miami, which is the title's Quarterfinal 4.
        boxes = [[row.get('team_index') for row in box] for box in mini.find('wbc_brackets')[0]]
        self.assertEqual(boxes[3], [pools[3][1].get('team_index'), '0'])
        self.assertEqual([game.get('home_team') for game in mini.find('schedule/series')], [box[1] for box in boxes])
        self.assertEqual([game.get('home_team') for game in mini.find('series')][3], '0')
        for state, rounds in (('4', '4'), ('4', '6'), ('6', '6')):
            mini = self.play(34800, True)
            self.assertEqual((mini.get('state'), mini.get('wbc_state')), (state, rounds))
        self.assertEqual(mini.find('team').get('index'), '0')
        run = ddbridge.DD.state['mini_seasons']['34800']
        self.assertEqual(sum(goal in run['once_goals'] for goal in ('34826', '34827', '34828', '34830')), 4)
        self.assertEqual(len(dd_wbc.results(run)), 40 + 7)

    def test_world_baseball_classic_quit(self):
        self.make_team()
        self.call('arena_mini_season.enter', goal_id=34800, start_new=1, team_replace_index=13, season_length=28)
        for _ in range(4):
            mini = self.play(34800, False, outcome='QUIT', runs=(0, 5))                  # while ahead
        own = next(row for pool in mini.findall('wbc_pools/pool') for row in pool if row.get('team_index') == '0')
        self.assertEqual((own.get('wins'), own.get('losses'), mini.get('state')), ('0', '4', '5'))

    def test_every_country_has_a_squad(self):
        import dd_wbc
        self.make_team()
        for number, (cards, squad) in dd_wbc.squads(ddbridge.DD).items():
            with self.subTest(country=dd_wbc.COUNTRIES[number - 1].name):
                self.assertEqual(len({card.player_id for card in cards.values()}), 26)
                self.assertEqual(sorted(spot for _, spot in squad['lineup']), list(range(1, 10)))
                self.assertEqual([len(squad[group]) for group in ('bench', 'starters', 'relief')], [4, 5, 8])

    def test_a_tournament_against_clubs_starts_again(self):
        """Before the countries came the season was played against MLB clubs."""
        self.make_team()
        state = ddbridge.DD
        run = dict(squad=state.state['squad'], results=[dict(winner=0, loser=1, home=0, away=1)] * 5, pending=5,
                   receipts={}, once_goals={'34826': 1})
        state.save(dict(state.state, mini_seasons={'34800': run}, mini_active=34800))
        self.call('arena_mini_season.view_challenges')
        self.call('arena_mini_season.enter', goal_id=34800, start_new=1, team_replace_index=1)
        run = state.state['mini_seasons']['34800']
        self.assertEqual((run['results'], run['country'], run['once_goals']), ([], 1, {'34826': 1}))


class MiniSeasonRules(DiamondDynasty):
    def test_seven_game_season(self):
        import dd_mini
        self.make_team()
        answer = self.call('arena_mini_season.enter', run_id=34100, start_new=1, game_length=3, season_length=7)
        self.assertEqual(answer.find('mini_season').get('season_length'), '7')
        run = dd_mini.get_run(ddbridge.DD.state, 34100)
        run['results'] = [dict(winner=0, loser=dd_mini.DAYS[day][0][1] or dd_mini.DAYS[day][0][0]) for day in range(7)]
        self.assertEqual(dd_mini.stage(run, dd_mini.SEASONS[34100])[0], 'semifinal')

    def test_saves_and_difficulty(self):
        import dd_mini
        import dd_mini_progress as progress
        from types import SimpleNamespace as Row
        dd_ = Row(cards={7: Row(item=7, starter=False, position=0, imported=dict(display_position='RP'))})
        squad = dict(lineup=[], bench=[], starters=[], relief=[7])
        goals = [dd_mini.SEASONS[1].goals[0]] * 3
        from dataclasses import replace
        goals = [replace(goals[0], id=1, stat='saves', target=2, repeat='once', selector=(('role', ('RP',)),), scale=1),
                 replace(goals[0], id=2, stat='wins:All-Star', target=9, repeat='once', selector=None, scale=1),
                 replace(goals[0], id=3, stat='wins:Legend', target=9, repeat='once', selector=None, scale=1)]
        run = dict(squad=squad)

        def play(own, rival, **line):
            report = dict(outcome='FINISHED', totals=dict(home=dict(hits=0, runs=own), away=dict(hits=0, runs=rival)),
                          card_stats=dict(home={7: line}))
            progress.record_goals(dd_, run, Row(goals=goals), report, 'home', frozenset(), 'Hall of Fame')

        play(5, 3, saves=1)
        play(9, 3, saves=0)
        play(2, 3, saves=0)
        self.assertEqual(run['goal_units'], {'1': 1, '2': 2, '3': 0})

    def test_choice_tiers_and_chase(self):
        from unittest import mock

        import dd_mini_catalog as catalog
        import dd_packs
        rule = dd_rewards.PACK_RULES[catalog.CHASE_29.value]
        with mock.patch.object(dd_packs, 'randbelow', return_value=0):
            self.assertEqual(dd_packs.drawn_options(ddbridge.DD, rule), [rule.chase])
        with mock.patch.object(dd_packs, 'randbelow', return_value=1):
            self.assertNotEqual(dd_packs.drawn_options(ddbridge.DD, rule), [rule.chase])


class Faces(DiamondDynasty):
    def test_game_is_told_which_faces_are_built_from_sliders(self):
        self.make_team()
        cards = ddbridge.DD.cards
        built = {card.item: struct.unpack_from('<I', card.profile, 201)[0] & 4 for card in cards.values()}
        self.assertEqual({bool(value) for value in built.values()}, {True, False})
        for item, value in built.items():
            self.assertEqual(int(cards[item].game_fields()['player_flags']) & 6, value | 2)


class Difficulty(DiamondDynasty):
    def test_numbers_are_the_games(self):
        """4 is Rookie, 6 All-Star, 7 Hall of Fame. The game shows 0 to 3 as easier levels (2 is Amateur)."""
        import json
        import dd_moments
        import dd_showdown_catalog as catalog
        self.make_team()
        raid = next(raid for raid in catalog.RAIDS if raid.name == 'Aaron Nola')
        self.call('raids.create_team', raid_id=raid.id)
        moments = ','.join(str(raid.moment(index)) for index in range(2))
        missions = list(self.call('singles_mission.view_missions_by_ids', moment_ids=moments).iter('SinglesMission'))
        self.assertEqual([json.loads(mission.get('WinningCriteriaDetail'))['outs_remaining'] for mission in missions],
                         [27, 27])                                      # the Final Showdown panel
        sent = [json.loads(mission.get('PerGameOptions'))['OptionsList'][0]['GameplaySetupData'] for mission in missions]
        self.assertEqual([(entry['HittingDifficulty'], entry['PitchingDifficulty']) for entry in sent],
                         [('6', '6'), ('7', '7')])
        self.assertLessEqual({battle.skill for raid in catalog.RAIDS for battle in raid.battles}, set(range(4, 10)))
        base = json.loads(dd_moments.options(1))['OptionsList'][0]['GameplaySetupData']
        self.assertEqual(base['HittingDifficulty'], '4')


class Gear(DiamondDynasty):
    def test_a_custom_card_can_bring_its_own(self):
        from dataclasses import replace
        import dd
        card = next(card for card in ddbridge.DD.cards.values() if card.position > 0)
        row = bytes(range(86))
        self.assertEqual(replace(card, player_id=32002, imported={}).gear(), dd.DEFAULT_ACCESSORIES)
        self.assertEqual(replace(card, player_id=32002, imported={'gear': row.hex()}).gear(), row)
        for broken in ('00', 'zz', 5):
            self.assertEqual(replace(card, imported={'gear': broken}).gear(), card.gear())


class Quirks(DiamondDynasty):
    def test_roster_players_send_their_own(self):
        cards = ddbridge.DD.cards.values()
        by_name = {f'{card.first} {card.last}': card.game_fields()['quirks'].split(',') for card in cards}
        self.assertEqual({len(quirks) for quirks in by_name.values()}, {19})
        self.assertEqual(by_name['Jacob Misiorowski'][15:17], ['1', '1'])       # Outlier I and II
        self.assertEqual(by_name['Mason Miller'][15:17], ['1', '0'])

    def test_a_card_sends_the_ones_the_site_lists(self):
        from dataclasses import replace
        card = next(card for card in ddbridge.DD.cards.values() if '1' in card.game_fields()['quirks'])
        listed = replace(card, imported={'quirks': ['Pick Off Artist', 'First-Pitch Hitter', 'Outlier II', 'Unknown']})
        self.assertEqual([index for index, on in enumerate(listed.quirks()) if on], [2, 7, 16])
        self.assertEqual(sum(replace(card, imported={'quirks': []}).quirks()), 0)
        self.assertEqual(replace(card, imported={}).quirks(), card.quirks())

    def test_import_keeps_the_names(self):
        import card_import26
        entry = dict(type='mlb_card', uuid='0' * 32, name='A', series='Live', rarity='Gold', team='Mets',
                     team_short_name='NYM', display_position='RP', ovr=80,
                     quirks=[{'name': 'Stopper', 'description': '', 'img': ''}])
        self.assertEqual(card_import26.normalize(entry, {'Live': 1})['quirks'], ['Stopper'])
        del entry['quirks']
        self.assertNotIn('quirks', card_import26.normalize(entry, {'Live': 1}))


class PictureNames(unittest.TestCase):
    def test_uniforms_find_their_pictures(self):
        import dd_cosmetics
        pictures = {'UNI_ATHLETICS-HOME', 'UNI_SEA-ALT1', 'UNI_ONFIRE', 'UNI_CHICKEN-HOME', 'UNI_WBC_JPN_AWAY'}
        rows = [dict(teamabb=club, assetname=kind, dpy_name=kind, teamname=name, home_away=home)
                for club, kind, name, home in (
                    ('ATH', 'home', 'Sacramento Athletics', 1), ('SEA', 'alt1', 'Seattle Mariners', 1),
                    ('AD', 'OnFire/home', 'Actor Dudes', 1), ('AD', 'chicken/home', 'Actor Dudes', 1),
                    ('JPN', 'away', 'Japan Japan', 0), ('SEA', 'stpat', 'Seattle Mariners', 1))]
        self.assertEqual([dd_cosmetics.uniform_art(row, pictures) for row in rows],
                         ['UNI_ATHLETICS-HOME', 'UNI_SEA-ALT1', 'UNI_ONFIRE', 'UNI_CHICKEN-HOME', 'UNI_WBC_JPN_AWAY',
                          ''])
        self.assertEqual(dd_cosmetics.uniform_name(dict(rows[2], dpy_name='Journey On Fire')), 'On Fire')

    def test_uniforms_of_clubs_that_share_letters(self):
        import dd_cosmetics
        pictures = {'UNI_COL-HOME', 'UNI_COL-COPA', 'UNI_COLUMBUS-HOME', 'UNI_MIS-HOME', 'UNI_BOW-COPA', 'UNI_AKR-THM1',
                    'UNI_TEX-HOME', 'UNI_CAI-AWAY'}
        rows = [dict(uniform_path=folder, teamabb=club, teamname=name, assetname=kind, dpy_name=text)
                for folder, club, name, kind, text in (
                    ('NL/COL', 'COL', 'Colorado Rockies', 'home', 'Home'),
                    ('AAA/COL', 'COL', 'Columbus Clippers', 'home', 'Home'),
                    ('AAA/COL', 'COL', 'Columbus Clippers', 'copa', 'Copa'),
                    ('AA/MIS', 'COL', 'Columbus Clingstones', 'home', 'Home'),
                    ('AA/BOW', 'CHE', 'Chesapeake Baysox', 'copa', 'Copa'),
                    ('AA/AKR', 'AKR', 'Akron Rubberducks', 'alt1', 'Alternate 1'),
                    ('NCAA/UTEX', 'TEX', 'Texas Longhorns', 'home', 'Home'),
                    ('MINIS/CAIRO', 'CAIRO', 'Cairo Cats', 'away', 'Road'))]
        self.assertEqual([(dd_cosmetics.uniform_art(row, pictures), dd_cosmetics.uniform_name(row)) for row in rows], [
            ('UNI_COL-HOME', 'Colorado Rockies Home'), ('UNI_COLUMBUS-HOME', 'Columbus Clippers Home'),
            ('UNI_COL-COPA', 'Columbus Clippers - Copa de la Diversion'), ('UNI_MIS-HOME', 'Columbus Clingstones Home'),
            ('UNI_BOW-COPA', 'Cangrejos Fantasmas de Chesapeake - Copa de la Diversion'),
            ('UNI_AKR-THM1', 'Akron RubberDucks Alternate 1'), ('', 'Texas Longhorns Home'),
            ('UNI_CAI-AWAY', 'Cairo Cats Road')])

    def test_bats_by_their_makers(self):
        import dd_cosmetics
        bats = ('jones', 'yelich', 'trinitystar', 'lsbaberuth', 'aquarium', 'cooperstownpow', 'seoulseries')
        with tempfile.TemporaryDirectory() as folder:
            romfs, site = Path(folder) / 'romfs', Path(folder) / 'site'
            parts, live, rtts = (romfs / name for name in ('PS4/CHARACTERS/MASTERFILES/ACCESSORIES', 'CROSS/LIVE',
                                                           'FRONTEND/RTTS'))
            for path in (parts, live, rtts, site):
                path.mkdir(parents=True)
            (parts / 'ACCPARTS_BATSKINS.CSV').write_text(''.join(
                f'TXC_{bat}, batskin_{bat}-color\n' for bat in bats))
            (parts / 'ACCMODELS_BATSKINS.CSV').write_text(''.join(
                f'T, SKIN, {n}, 0, DG_BAT, TXC_{bat}, TXN_{bat}, TX_NOP, TX_FLAT, style_{n}\n'
                for n, bat in enumerate(bats)))
            for name in ('BATSKIN_LS_TACO', 'BAT3_LS_YELICH', 'BATSKIN_STAR', 'BATSKIN_LSBABERUTH',
                         'BATSKIN_SEADEPTHS', 'BATSKIN_COOPERSTOWNPOW'):
                (live / f'{name}.WEBP').write_bytes(b'RIFF')
            (rtts / 'INVENTORYDATA.XML').write_text(
                '<brand id="1" name="Louisville Slugger^r^"/><brand id="13" name="Trinity Bat Co^r^"/>'
                '<brand id="19" name="Bat Skin"/><brand id="33" name="Birdman Bats^r^"/>')
            (site / 'match.json').write_text('{}')
            (site / 'equipment.json').write_text(json.dumps([dict(
                uuid='a' * 32, slot='Bat', name='Star', brand='Trinity Bat Co&reg;', rarity='Diamond',
                description='Reach for the stars.')]))
            with mock.patch.object(dd_cosmetics, 'SITE', site):
                rows = [row for row in dd_cosmetics.catalogue(romfs).values() if row.get('slot_type_id') == 0]
        self.assertEqual([(row['name'], row['texture_name'], row['brand_id']) for row in rows], [
            ('Pro Prime Maple AJ10 Taco', 'BATSKIN_LS_TACO', 1),
            ('Pro Prime Maple S318 Zuma Beach', 'BAT3_LS_YELICH', 1), ('Star', 'BATSKIN_STAR', 13),
            ("1914-1935 George 'Babe' Ruth R43 Hickory", 'BATSKIN_LSBABERUTH', 1),
            ('Sea Depths', 'BATSKIN_SEADEPTHS', 19), ('Pow', 'BATSKIN_COOPERSTOWNPOW', 33),
            ('Seoul Series', 'ddeq_seoulseries', 19)])
        self.assertEqual(rows[2]['description'], 'Reach for the stars.')
        self.assertEqual(dd_cosmetics.bare_bats(romfs),
                         {'seoulseries': ('ddeq_seoulseries', dd_cosmetics.BAT_BASE + 6)})

    @unittest.skipUnless(importlib.util.find_spec('PIL'), 'needs Pillow')
    def test_a_bat_without_a_picture_gets_one(self):
        import io
        from PIL import Image
        import dd_bat_pictures
        tiled = bytearray(0x20000)                  # red up to the barrel, blue to the tip, in 4 x 4 blocks
        for y in range(64):
            for x in range(256):
                at = x // 8 * 4096 + y // 8 * 512 + x % 8 // 4 * 256 + y % 8 // 2 * 64 + x % 4 // 2 * 32 + y % 2 * 16
                struct.pack_into('<HHI', tiled, at + x % 2 * 8, *[0xf800 if x < 192 else 0x1f] * 2, 0)
        packed = codec.lz4_block_compress(bytes(tiled))
        entry = bytearray(0x140)
        struct.pack_into('64s', entry, 0, b'batskin_seoulseries-color')
        struct.pack_into('<HH', entry, 0x54, 1024, 256)
        struct.pack_into('<II', entry, 0xc0, len(tiled), len(packed))
        struct.pack_into('<I', entry, 0x124, 0x170)
        entry[0x12c] = dd_bat_pictures.BC1
        with tempfile.TemporaryDirectory() as folder:
            pack = Path(folder) / 'NSW' / 'OBJECTS' / 'BATSKINS.TEX'
            pack.parent.mkdir(parents=True)
            pack.write_bytes(b'TX12NSW'.ljust(0x14, b'\0') + struct.pack('<I', 1).ljust(0x1c, b'\0') + entry + packed)
            found = dd_bat_pictures.designs(Path(folder), {'seoulseries'})
            self.assertEqual(dd_bat_pictures.designs(Path(folder), {'galaxy'}), {})
        design = found['seoulseries']
        self.assertEqual([design.getpixel(at) for at in ((0, 0), (767, 255), (768, 0), (1023, 128))],
                         [(255, 0, 0, 255)] * 2 + [(0, 0, 255, 255)] * 2)
        with Image.open(io.BytesIO(dd_bat_pictures.picture(design))) as drawn:
            corner, barrel, handle = (drawn.convert('RGBA').getpixel(at) for at in ((20, 20), (380, 90), (110, 470)))
        self.assertEqual((drawn.size, corner[3], barrel[3], handle[3]), ((512, 512), 0, 255, 255))
        self.assertGreater(barrel[2], barrel[0] + 100)
        self.assertGreater(handle[0], handle[2] + 100)

    def test_as_the_game_writes_them(self):
        from card_art_runtime import game_binding
        for first, last, name in (('Pete', 'Crow-Armstrong', 'as_crowarmstrong_pete_7'),
                                  ('José', 'Ramírez', 'as_ramirez_jose_7'), ('J.D.', 'Davis Jr.', 'as_davisjr_jd_7'),
                                  ('Óscar', 'Mercado', 'as_mercado_ scar_7')):
            self.assertEqual(game_binding(first, last, 7).name, name)

    def test_pictures_move_to_the_games_names(self):
        import tempfile
        import card_art_runtime as art
        webp = b'RIFF' + struct.pack('<I', 12) + b'WEBPVP8 ' + bytes(4)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            packages = root / 'packages'
            packages.mkdir()
            cards = {'1' * 32: art.game_binding('Pete', 'Crow-Armstrong', 11), '2' * 32: art.game_binding('A', 'B', 12)}
            for card in cards:
                (packages / f'{card}.zip').write_bytes(art.texture_archive(art.web_binding(card).name, webp))

            def load(**options):
                store = art.TextureCache(root / 'cache')
                bundle = art.ArtBundle.load(packages, store, coverage=root / 'none', active=cards.keys(), **options)
                return bundle, store.written, sorted(path.name for path in (root / 'cache' / 'UI_DOWNLOAD').iterdir())

            load()
            bundle, written, files = load(names=cards)
            self.assertEqual((bundle.bindings, written), (cards, 2))
            self.assertEqual(files, sorted(art.cache_filename(binding.name) for binding in cards.values()))
            self.assertNotIn('l26_', (root / 'cache' / 'TEXTURE_CACHE.XML').read_text())

    def test_pictures_that_are_there_are_not_read_again(self):
        """Reading them all took 29 seconds on a PC that was just switched on. The game waits 30 for the server."""
        import tempfile
        import card_art_runtime as art

        def webp(size=4):
            return b'RIFF' + struct.pack('<I', size + 8) + b'WEBPVP8 ' + bytes(size)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'packages').mkdir()
            cards = {digit * 32: art.game_binding('A', letter, 10 + int(digit)) for digit, letter in zip('123', 'xyz')}
            package = {card: root / 'packages' / f'{card}.zip' for card in cards}
            for card, path in package.items():
                path.write_bytes(art.texture_archive(art.web_binding(card).name, webp()))

            def load(**options):
                read, real = [], art.packed_archive
                with mock.patch.object(art, 'packed_archive',
                                       lambda path, *names: read.append(path.stem[0]) or real(path, *names)):
                    bundle = art.ArtBundle.load(root / 'packages', art.TextureCache(root / 'cache'), names=cards,
                                                coverage=root / 'none', extra_textures=[('bat', 5, webp())], **options)
                names = [row.get('name') for row in ET.fromstring(bundle.textures)]
                self.assertEqual((names[0], len(names)), ('bat', bundle.count))
                self.assertEqual({binding.name for binding in bundle.bindings.values()}, set(names[1:]))
                return read, bundle.count, bundle.late, bundle.over

            self.assertEqual(load(until=0), ([], 1, 3, 0))              # no time: the pictures wait, the server doesn't
            self.assertEqual(load(), (['1', '2', '3'], 4, 0, 0))
            self.assertEqual(load(until=0), ([], 4, 0, 0))
            package['2' * 32].write_bytes(art.texture_archive(art.web_binding('2' * 32).name, webp(6)))
            (root / 'cache' / 'UI_DOWNLOAD' / art.cache_filename(cards['3' * 32].name)).unlink()
            self.assertEqual(load(), (['2', '3'], 4, 0, 0))             # one is new, one is gone
            (root / 'cache' / 'TEXTURE_CACHE.XML').write_text('<files><file name="as_x')
            self.assertEqual(load()[0], ['1', '2', '3'])                # the game was ended while it wrote its list
            with mock.patch.object(art, 'NATIVE_CACHE_SLOTS', 3):       # too many: the last in the order stay out
                self.assertEqual(load(), ([], 3, 0, 1))
                self.assertEqual(len(list((root / 'cache' / 'UI_DOWNLOAD').iterdir())), 3)


class Showdowns(DiamondDynasty):
    def begin(self, raid):
        team = self.call('raids.create_team', raid_id=raid.id).findtext('TeamId')
        self.call('raids.pay_entry_fees', raid_id=raid.id, raid_team_id=team)
        return team

    def draft(self, team):
        """Pick the first card of every round and return the rounds as the draft screen counts them."""
        seen = []
        for _ in range(40):
            lineup = self.call('raids.view_lineup', raid_team_id=team).find('arena_lineups')
            seen.append((int(lineup.get('draft_state')), int(lineup.get('draft_max'))))
            offers = self.call('raids.get_picks', raid_team_id=team).findall('arena_cards/arena_card')
            if seen[-1][0] >= seen[-1][1]:
                self.assertEqual(offers, [])
                return seen
            self.assertEqual(len(offers), 4)
            self.call('raids.pick_card', raid_team_id=team, item_mlb_player_id=offers[0].get('id'))
        self.fail('the draft never ends')

    def play(self, raid, team, index, won):
        account = __import__('dd').LOCAL_ACCOUNT_ID
        self.call('raids.start_node', team_id=team, raid_team_id=team, node_index=index)
        club = raid.battles[index].club
        self.assertEqual(self.call('arena_team.view', team_id=club).find('arena_team').get('id'), str(club))
        return self.call('raids.update_progress', raid_id=raid.id, team_id=team, node_index=index, player_id=account,
                         raid_success=int(won))

    def test_the_eleven_of_the_game(self):
        import dd_showdown_catalog as catalog
        stubs = {'Aaron Nola': 250, '2026 Home Run Derby': 300, '2026 All-Star Game': 800, 'Sonny Gray': 250,
                 'Max Scherzer': 250, 'Jacob deGrom': 250, 'Astros No-Hitter': 300, 'Kevin Gausman': 250,
                 'Jackie Robinson Day': 400, 'World Baseball Classic': 400, 'Starter': 300}
        steps = {'Aaron Nola': 2, '2026 Home Run Derby': 2, '2026 All-Star Game': 7, 'Sonny Gray': 2,
                 'Max Scherzer': 2, 'Jacob deGrom': 2, 'Astros No-Hitter': 3, 'Kevin Gausman': 2,
                 'Jackie Robinson Day': 6, 'World Baseball Classic': 6, 'Starter': 2}
        self.assertEqual({raid.name: sum(battle.stubs for battle in raid.battles) for raid in catalog.RAIDS}, stubs)
        self.assertEqual({raid.name: len(raid.battles) for raid in catalog.RAIDS}, steps)
        self.make_team()
        shown = self.call('raids.enter')
        self.assertEqual([raid.get('Name') for raid in shown.iter('Raid')], list(stubs))
        for raid in shown.iter('Raid'):                 # every step but the last leads to a draft
            self.assertEqual([len(step.findall('Rewards/RaidItems/item')) for step in raid.findall('Node')],
                             [1] * (steps[raid.get('Name')] - 1) + [0])

    def test_every_draft_ends(self):
        import dd_showdown_catalog as catalog
        self.make_team()
        for raid in catalog.RAIDS:
            with self.subTest(raid=raid.name):
                self.assertEqual(self.draft(self.begin(raid)), [(done, 10) for done in range(11)])

    def test_runs_carry_to_the_final_boss(self):
        import dd_showdown_catalog as catalog
        self.make_team()
        raid = next(raid for raid in catalog.RAIDS if raid.name == 'Jacob deGrom')

        def target():
            mission = self.call('singles_mission.view_missions_by_ids', moment_ids=str(raid.moment(1)))
            return json.loads(mission.find('.//SinglesMission').get('WinningCriteriaDetail'))['stat_conditions'][0]['value']

        team = self.begin(raid)
        self.draft(team)
        self.assertEqual(target(), 49)
        self.play(raid, team, 0, True)                  # 4 runs and 30 bonus runs
        self.assertEqual(target(), 15)
        self.draft(team)
        situation = self.call('singles_mission.view_situations', situation_ids=raid.moment(1)).find('Situation')
        self.assertEqual(json.loads(situation.get('data'))['scoreUser'], 34)
        before = ddbridge.DD.state['solo_stubs']
        progress = self.play(raid, team, 1, True).find('RaidProgress')
        self.assertEqual(progress.get('State'), '3')
        self.assertEqual(ddbridge.DD.state['solo_stubs'], before + 150)

    def test_losing_to_a_mini_boss(self):
        import dd_showdown_catalog as catalog
        self.make_team()
        for name, state in (('Jacob deGrom', '0'), ('World Baseball Classic', '3')):
            raid = next(raid for raid in catalog.RAIDS if raid.name == name)
            team = self.begin(raid)
            self.draft(team)
            nodes = self.play(raid, team, 0, False).findall('RaidProgress/Data/Node')
            with self.subTest(raid=name):               # passed by, or played again
                self.assertEqual(nodes[0].get('State'), state)
        self.play(raid, team, 0, True)

    def raid(self, name):
        import dd_showdown_catalog as catalog
        self.make_team()
        return next(raid for raid in catalog.RAIDS if raid.name == name)

    def needs_draft(self, team):
        return self.call('raids.check_for_draft', raid_team_id=team).find('raid').get('needs_draft')

    def test_every_one_can_be_won(self):
        import dd_perks
        import dd_showdown
        import dd_showdown_catalog as catalog
        self.make_team()
        for raid in catalog.RAIDS:
            team = self.begin(raid)
            self.draft(team)
            for index, battle in enumerate(raid.battles):
                with self.subTest(raid=raid.name, step=index):
                    shown = self.play(raid, team, index, True).find('RaidProgress')
                    run = dd_showdown.run_for(ddbridge.DD.state, raid)
                    if battle.kind == catalog.FINAL:
                        self.assertEqual(shown.get('State'), '3')
                        continue
                    self.assertEqual((shown.get('State'), self.needs_draft(team)), ('2', '1'))
                    self.refuses('raids.start_node', team_id=team, raid_team_id=team, node_index=index + 1)
                    rounds = len(run['offers']) - run['draft_from']
                    self.assertEqual(rounds, 1 if battle.kind == catalog.BOOST else 2)
                    state = self.call('raids.get_picks', raid_team_id=team).find('draft_state')
                    self.assertEqual((state.get('is_first_draft'), state.get('round'), state.get('max_round')),
                                     ('0', '1', str(rounds)))
                    self.draft(team)
                    self.assertEqual(self.needs_draft(team), '0')
            run = dd_showdown.run_for(ddbridge.DD.state, raid)
            minis = sum(battle.kind == catalog.MINI for battle in raid.battles)
            self.assertEqual(len(run['perks']), 1 + minis)
            self.assertEqual(len(set(run['perks'])), 1 + minis)         # never the same one twice
            self.assertEqual(run['equipped'], run['perks'][:dd_perks.SLOTS])

    def refuses(self, service, **params):
        with self.assertRaisesRegex(AssertionError, 'Invalid service request'):
            self.call(service, **params)

    def test_perks_are_swapped(self):
        raid = self.raid('World Baseball Classic')
        team = self.begin(raid)
        self.draft(team)
        for index in range(5):
            self.play(raid, team, index, True)
            self.draft(team)

        def shown():
            progress = self.call('raids.get_progress', raid_team_id=team).find('RaidProgress')
            return progress.get('EquippedPerks').split(','), [item.get('id') for item in progress.findall('items/item')]

        equipped, have = shown()
        self.assertEqual((equipped, len(have)), (have[:3], 5))
        for _ in range(2):                              # asked twice: once
            self.call('raids.swap_equipped_perk', raid_team_id=team, add_item_id=have[4], remove_item_id=have[1])
            self.assertEqual(shown()[0], [have[0], have[4], have[2]])
        self.refuses('raids.swap_equipped_perk', raid_team_id=team, add_item_id=99, remove_item_id=have[0])
        self.assertEqual(shown()[0], [have[0], have[4], have[2]])

    def test_skipping_ahead(self):
        raid = self.raid('2026 All-Star Game')
        team = self.begin(raid)
        self.draft(team)
        self.play(raid, team, 0, True)
        self.draft(team)
        before = ddbridge.DD.state['solo_stubs']
        progress = self.call('raids.skip_ahead', team_id=team).find('RaidProgress')
        self.assertEqual([step.get('State') for step in progress.findall('Data/Node')], ['1', *'66666', '3'])
        self.assertEqual(ddbridge.DD.state['solo_stubs'], before)
        self.assertEqual(self.needs_draft(team), '0')
        self.play(raid, team, 6, False)
        progress = self.call('raids.get_progress', raid_team_id=team).find('RaidProgress')
        self.assertEqual((progress.get('State'), progress.findall('Data/Node')[-1].get('State')), ('4', '0'))

    def test_steps_end_in_the_ninth(self):
        raid = self.raid('Jacob deGrom')
        self.draft(self.begin(raid))
        innings = [json.loads(self.call('singles_mission.view_situations', situation_ids=raid.moment(index))
                              .find('Situation').get('data'))['inning'] for index in range(2)]
        self.assertEqual(innings, [5, 1])               # 15 and 27 outs

    def test_the_squad_can_be_managed(self):
        import dd_showdown
        raid = self.raid('Astros No-Hitter')
        team = self.begin(raid)
        self.draft(team)
        own = json.dumps(ddbridge.DD.state['squad'])

        def squad():
            return dd_showdown.run_for(ddbridge.DD.state, raid)['squad']

        def cards(**params):
            return [int(card.get('id')) for card in self.call('raids.filter_inventory', raid_team_id=team, page=0, **params)
                    .findall('arena_cards/arena_card')]

        self.assertEqual(cards(filt_pos=-1), [])        # everybody plays
        self.play(raid, team, 0, True)
        old = [item for item, _ in squad()['lineup']]
        self.draft(team)
        new = [item for item, _ in squad()['lineup']]
        slot = next(index for index in range(9) if old[index] != new[index])
        self.assertEqual(sum(a != b for a, b in zip(old, new, strict=True)), 1)
        self.assertEqual(cards(filt_pos=-1), [old[slot]])
        reply = self.call('raids.assign_player', raid_team_id=team, type='lineup', slot=slot, item_mlb_player_id=old[slot])
        self.assertEqual(reply.findall('arena_lineups/lineup/position')[slot].get('id'), str(old[slot]))
        self.assertEqual(cards(filt_pos=-1), [new[slot]])
        first, bench = squad()['lineup'][0], squad()['bench'][0]
        self.call('raids.swap_player', raid_team_id=team, type1='lineup', slot_from=0, type2='bench', slot_to=0)
        self.assertEqual((squad()['lineup'][0], squad()['bench'][0]), ([bench, first[1]], first[0]))
        self.call('raids.generate_lineup', raid_team_id=team)
        self.assertEqual(len(dd_showdown.players(dd_showdown.run_for(ddbridge.DD.state, raid))), 27)
        counts = self.call('raids.rarity_counts', raid_team_id=team)
        self.assertEqual(sum(int(cell.get('amount')) for cell in counts.iter('rarity')), 27)
        self.assertIsNotNone(self.call('raids.get_filter', raid_team_id=team).find('player_filters/search_filter'))
        self.assertEqual(json.dumps(ddbridge.DD.state['squad']), own)       # the player's own squad is not touched


class Perks(DiamondDynasty):
    def test_every_word_of_a_text_is_understood(self):
        import dd_perks as perks
        filler = {'a', 'after', 'an', 'and', 'are', 'at-bat', 'be', 'bonus', 'boost', 'during', 'guaranteed', 'has', 'in',
                  'increased', 'is', 'makes', 'more', 'normal', 'of', 'on', 'opponent', 'opposing', 'pitcher', 'pitches',
                  'speed', 'strike', 'swings', 'team', 'the', 'there', 'to', 'when', 'while', 'with', 'your',
                  'decreased'}
        for perk in (*perks.QUEST, *perks.SHOWDOWN, perks.NERVE):
            with self.subTest(perk=perk.name, rarity=perk.rarity):
                rest = perk.text.lower()
                effect = next(pattern for pattern, _ in perks.EFFECTS if re.search(pattern, rest))
                rest = re.sub('contact (.*)outside the strike zone' if 'strike zone' in effect else
                              effect.replace('.*', '(.*)'), lambda found: ' '.join(found.groups()), rest)
                for row in perks.TRIGGERS:
                    rest = re.sub(row[0], ' ', rest)
                rest = re.sub('^(slight|massive|significant|ludicrous)(ly)?|slightly more|significantly more| slightly $',
                              ' ', rest.strip() + ' ')
                self.assertEqual(set(rest.split()) - filler - {'slightly'}, set())

    def test_four_versions_each_stronger_than_the_last(self):
        import dd_perks as perks
        by_name = {}
        for perk in perks.SHOWDOWN:
            by_name.setdefault(perk.name, {})[perk.rarity] = perks.numbers(perk.text)['strength']
        self.assertEqual((len(perks.SHOWDOWN), len(by_name)), (85, 24))
        for name, strengths in by_name.items():
            self.assertEqual(list(strengths.values()), sorted(strengths.values()), name)
        self.assertEqual(sorted(name for name, strengths in by_name.items() if len(strengths) < 4),
                         ['Lucky 7', 'On Fire', 'Spark Plug', 'Wake Up'])
        self.assertEqual(len(perks.BY_ID), len(perks.SHOWDOWN) + len(perks.QUEST))

    def test_what_some_of_them_do(self):
        import dd_perks as perks

        def does(table, name, rarity):
            text = next(perk.text for perk in table if (perk.name, perk.rarity) == (name, rarity))
            return {field: value for field, value in perks.numbers(text).items() if value}

        for name, rarity, effect, strength, triggers in (
                ('Hero Time', perks.DIAMOND, 33, 3, dict(active_situation=2)),
                ('Rally Time', perks.GOLD, 33, 2, dict(active_score=2, active_outs=2)),
                ('Inner Peace', perks.DIAMOND, 3, 4, {}),
                ('Off the Radar', perks.BRONZE, 2, 1, dict(active_counts=6)),
                ('Off the Radar', perks.GOLD, 2, 2, {}),        # "slightly outside" is a place, not a strength
                ('Leadoff Magic', perks.SILVER, 33, 1, dict(active_runner_situation=1)),
                ('Heart Attack', perks.BRONZE, 1, 1, dict(active_score=2, active_runner_situation=5)),
                ('Defibrillator', perks.SILVER, 1, 2, dict(active_counts=9)),
                ('Clear for Takeoff', perks.BRONZE, 33, 2, dict(active_counts=10)),
                ('Jump Start', perks.GOLD, 1, 2, dict(active_counts=8)),
                ('Running on Fumes', perks.DIAMOND, 33, 3, dict(active_score=4)),
                ('Rattled', perks.SILVER, 7, 2, dict(active_outs=1)),
                ('Wake Up', perks.BRONZE, 1, 2, dict(active_score=8))):
            with self.subTest(perk=name, rarity=rarity):
                self.assertEqual(does(perks.SHOWDOWN, name, rarity), dict(behavior=effect, strength=strength, **triggers))
        self.assertEqual(does(perks.QUEST, 'Life Line', perks.GOLD),
                         dict(behavior=1, strength=2, active_runner_situation=7, active_outs=1))
        # Losing on the mound means that the team at bat is winning.
        self.assertEqual(does(perks.QUEST, 'Pulse Pounder', perks.SILVER), dict(behavior=15, strength=2, active_score=1))
        self.assertEqual(perks.numbers(perks.NERVE.text)['strength'], -5)

    def test_four_to_choose_from(self):
        import dd_perks as perks
        for rarity in (perks.BRONZE, perks.SILVER, perks.GOLD, perks.DIAMOND):
            offer = [perks.BY_ID[item] for item in perks.draw(4, rarity)]
            self.assertEqual([perk.rarity for perk in offer], [rarity] * 4)
            self.assertEqual(len({perk.name for perk in offer}), 4)
            owned = [perk.id for perk in perks.SHOWDOWN if perk.rarity == rarity][2:]
            offer = [perks.BY_ID[item] for item in perks.draw(4, rarity, owned)]
            self.assertEqual(sum(perk.rarity == rarity for perk in offer), 2)
            self.assertFalse({perk.id for perk in offer} & set(owned))

    def test_diamond_quest_shows_its_chances(self):
        import dd_quest
        self.make_team()
        reply = self.call('coachs_run.view_challenges')
        clubs = reply.find('team_filters')
        self.assertEqual((clubs.get('selected_filter'), clubs[0].get('id'), clubs[0].get('name')),
                         ('All Teams', '-1', 'All Teams'))
        self.assertEqual(len(reply.findall('challenges/challenge')), len(dd_quest.QUESTS))
        guardians = self.call('coachs_run.view_challenges', filter_team_id=dd_quest.CLEVELAND)
        self.assertEqual(guardians.find('team_filters').get('selected_filter'), 'Guardians')
        self.assertEqual([row.get('id') for row in guardians.findall('challenges/challenge')],
                         [str(dd_quest.GRICH_QUEST_ID)])

        def chances():
            rows = self.call('coachs_run.view').find('coachs_runs/coachs_run/difficulties')
            return [[int(row.get(key)) for key in ('base_drop_rate', 'rare_drop_rate', 'base_arrow_display',
                                                   'rare_arrow_display')] for row in rows]

        self.call('coachs_run.update_active', challenge_id=dd_quest.QUEST_ID)
        table = dd_quest.ODDS_TABLES[dd_quest.QUESTS[dd_quest.QUEST_ID].table]
        self.assertEqual(chances(), [[rare, epic, 0, 0] for rare, epic in table])
        for modifier, arrow in ((dd_quest.WIN_MOD, 1), (-2 * dd_quest.WIN_MOD, 2)):
            run = json.loads(json.dumps(ddbridge.DD.state['diamond_quest']))
            dd_quest.adjust_odds(run, modifier)
            ddbridge.DD.save(dict(ddbridge.DD.state, diamond_quest=run))
            self.assertEqual(chances()[0][2:], [arrow, arrow])

    def test_diamond_quest_gives_them_to_the_game(self):
        import dd
        import dd_quest
        import xml.etree.ElementTree as ET
        parent = ET.Element('parent')
        perk = dd_quest.perk_or_yip(dd.node, parent, 'perk', 26634)
        self.assertEqual((perk.get('name'), perk.get('behavior'), perk.get('strength'), perk.get('type_id')),
                         ('Rally Time', '33', '2', '8'))
        for item in dd_quest.PERKS:
            dd_quest.perk_or_yip(dd.node, parent, 'perk', item)
        self.assertEqual({row.get('texture_name')[:14] for row in parent.findall('perk')}, {'perks_icon_dq_'})
        yip = dd_quest.perk_or_yip(dd.node, parent, 'yip', dd_quest.NERVE_ID)
        self.assertEqual((yip.get('behavior'), yip.get('strength'), yip.get('games_remaining')), ('14', '-5', '1'))


class SdsConquest(DiamondDynasty):
    def board(self, name):
        import dd_conquest
        return next(board for board in dd_conquest.BOARDS.values() if board.name == name)

    def finish(self, board, tiles=None):
        """Own the given tiles (all of them by default) and save, as the last capture would."""
        from copy import deepcopy

        import dd_conquest
        dd_ = ddbridge.DD
        run = deepcopy(dd_conquest.current_run(dd_.state, board) or dd_conquest.fresh(board))
        for tile in board.coords if tiles is None else tiles:
            run['cells'][str(tile)] = [dd_conquest.MINE, max(1, run['cells'][str(tile)][1])]
        run['revision'] += 1
        dd_conquest.save(dd_, board, run)
        return dd_conquest.current_run(dd_.state, board)

    def grants(self):
        """Every reward handed out from here on, by kind."""
        from unittest import mock
        paid, grant = [], dd_rewards.grant

        def count(dd_, state, reward, *args, **options):
            if dd_ is not None:                 # the steps of the XP path have none
                paid.append(reward.kind)
            return grant(dd_, state, reward, *args, **options)

        patch = mock.patch.object(dd_rewards, 'grant', count)
        patch.start()
        self.addCleanup(patch.stop)
        return paid

    def test_real_boards(self):
        import dd_conquest
        import dd_conquest_catalog as catalog
        boards = {board.name: board for board in catalog.BOARDS.values()}
        self.assertEqual(catalog.LAYOUTS.keys(), boards.keys())
        self.assertEqual(len(catalog.GRID), 387)
        for name, layout in catalog.LAYOUTS.items():
            board = boards[name]
            drawn = ''.join(layout.rows)
            self.assertEqual((len(layout.clubs.split()), len(layout.hidden)),
                             (sum(map(drawn.count, 'SXc')), sum(map(drawn.count, '?X'))), name)
            self.assertEqual(layout.hidden.count('*'), len(catalog.EXTRAS.get(name, ())), name)
            reached, queue = {board.start}, [board.start]
            for tile in queue:
                for other in set(dd_conquest.neighbors(board, tile)) - reached:
                    reached.add(other)
                    queue.append(other)
            mine = {tile for tile, (owner, _) in board.opening.items() if owner == dd_conquest.MINE}
            self.assertLessEqual(board.coords.keys() - mine, reached, name)
        # The game's own opening figures.
        for name, territories, fans in (('USA East', 26, 30), ('USA Central', 35, 37), ('USA West', 25, 34),
                                        ('April Showers', 6, 17), ('Egg Map', 1, 14), ('Batter Up 1', 10, 18)):
            tally = dd_conquest.counts(boards[name], dd_conquest.fresh(boards[name]))
            self.assertEqual((tally['territories'], tally['fans'], tally['enemy']), (territories, fans, 0), name)

    def test_every_goal_shows_all_that_it_pays_and_can_be_reached(self):
        import dd_conquest
        for board in dd_conquest.BOARDS.values():
            whole = dict(territories=len(board.coords), enemy=len(board.strongholds) - 1, strongholds=len(board.strongholds))
            start = dd_conquest.counts(board, dd_conquest.fresh(board))
            self.assertEqual(len({(goal.key, goal.target, goal.again) for goal in board.goals}), len(board.goals), board.name)
            for goal in board.goals:
                with self.subTest(board=board.name, goal=goal.description):
                    self.assertLessEqual(len({reward for reward in goal.rewards if reward.kind != 'xp'}), 1)
                    self.assertLess(start[goal.key], goal.target)
                    self.assertLessEqual(goal.target, whole.get(goal.key, len(board.coords)))

    def test_users_club_keeps_its_own_logo(self):
        import dd_conquest_catalog as catalog
        self.make_team()
        board = next(iter(catalog.BOARDS.values()))
        self.call('arena_quests.update_active', challenge_id=board.id)
        teams = self.call('arena_quests.view', challenge_id=board.id).findall('quests/teams/team')
        self.assertEqual({team.get('jersey_team_id') for team in teams}, {'-1'})
        self.assertIn('10001', {team.get('team_id') for team in teams})

    def test_run_of_an_earlier_version(self):
        import dd_conquest
        board = self.board('Mom')
        state = {'conquest_active': board.id, 'conquest_local': {}}

        def saved(**changes):
            state['conquest_local'][str(board.id)] = dict(dd_conquest.fresh(board), receipts={'game': {}}, turn=9,
                                                          pending={'uuid': 'game'}, **changes)
            return dd_conquest.current_run(state, board)

        # Another board: from the start, and the battle that was open on the old one holds nothing up.
        run = saved(cells={'36': [dd_conquest.MINE, 5]})
        self.assertEqual((run['turn'], run['receipts'], len(run['cells'])), (1, {'game': {}}, len(board.coords)))
        self.assertIsNone(run['pending'])
        # Other goals: on with it, and those already reached are not paid again.
        cells = dd_conquest.fresh(board)['cells']
        hidden = next(iter(board.hidden))
        for tile in [hidden, *board.coords][:board.goals[0].target]:
            cells[str(tile)][0] = dd_conquest.MINE
        run = saved(cells=cells, targets=[1, 2], paid=[1], found=[])
        self.assertEqual((run['turn'], 0 in run['paid'], len(board.goals) - 1 in run['paid']), (9, True, False))
        self.assertIn(hidden, run['found'])
        self.assertEqual(run['targets'], [goal.target for goal in board.goals])
        self.assertEqual(saved(), dict(state['conquest_local'][str(board.id)], pending=None))

    def test_field_of_dreams_run_of_an_earlier_version_is_filed_with_the_others(self):
        import dd_conquest
        board = self.board('Field of Dreams')
        state = {'conquest_field': {'cells': {'194': [30, 20]}, 'receipts': {'one': {'digest': 'a'}}, 'pending': {}},
                 'conquest': {'cells': {}, 'receipts': {'two': {'digest': 'b'}}, 'pending': None}}
        dd_conquest.adopt(state)
        self.assertEqual(state.keys(), {'conquest_local'})
        self.assertEqual([dd_conquest.report_receipt(state, game)['digest'] for game in ('one', 'two')], ['a', 'b'])
        self.assertEqual(len(dd_conquest.current_run(state, board)['cells']), 186)

    def test_hidden_item(self):
        import dd_conquest_catalog as catalog
        self.make_team()
        for name, extras in catalog.EXTRAS.items():
            board = self.board(name)
            self.call('arena_quests.update_active', challenge_id=board.id)
            hidden = [tile for tile, rewards in board.hidden.items() if rewards[0] in extras]
            self.assertEqual(len(hidden), len(extras), name)
            self.finish(board, hidden)
            found = self.call('arena_quests.view', challenge_id=board.id).findall('quests/completed_goals/goal')
            self.assertEqual([goal.get('description') for goal in found].count('You found a hidden reward!'), len(extras))

    def test_goals_hidden_packs_and_replay(self):
        self.make_team()
        for name, cards in (('Dog', 1), ('May Flowers', 1), ('Turkey', 0)):
            with self.subTest(board=name):
                board, paid = self.board(name), self.grants()
                self.call('arena_quests.update_active', challenge_id=board.id)
                once, again = (sum(reward.kind == 'pack' for goal in board.goals if goal.again == repeat
                                   for reward in goal.rewards) for repeat in (False, True))
                packs = sum(reward.kind == 'pack' for rewards in board.hidden.values() for reward in rewards)
                first = next(tile for tile, rewards in board.hidden.items() if rewards[0].kind == 'pack')
                self.finish(board, [first])
                self.assertEqual(paid, ['pack'] * len(board.hidden[first]))
                found = self.call('arena_quests.view', challenge_id=board.id).findall('quests/completed_goals/goal')
                self.assertIn('You found a hidden reward!', [goal.get('description') for goal in found])
                self.finish(board)
                self.finish(board)                                      # nothing is paid twice
                self.assertEqual((paid.count('pack'), paid.count('card')), (packs + once + again, cards))
                items = paid.count('item')
                self.call('arena_quests.restart')
                run = self.finish(board)        # the hidden packs once more, and the goals marked repeatable
                self.assertEqual((paid.count('pack'), paid.count('card'), paid.count('item')),
                                 (2 * packs + once + 2 * again, cards, items))
                self.assertEqual(len(run['paid']), len(board.goals))
                self.call('arena_quests.restart')
                self.call('arena_quests.restart')                       # an unfinished map brings nothing back
                self.assertEqual(paid.count('pack'), 2 * packs + once + 2 * again)

    def test_a_map_that_cannot_be_repeated_pays_once(self):
        self.make_team()
        board, paid = self.board('Lou Gehrig Day'), self.grants()
        self.call('arena_quests.update_active', challenge_id=board.id)
        self.finish(board)
        before = len(paid)
        self.call('arena_quests.restart')
        self.finish(board)
        self.assertEqual(len(paid), before)

    def test_maps_that_complete_a_program_mission(self):
        self.make_team()
        for name in ('Field of Dreams', 'Spooky'):
            board = self.board(name)
            program, task = next((program, task) for program in dd_programs.PROGRAMS.values() for task in program.tasks
                                 if task.stat == 'conquest' and task.link == name)
            self.assertEqual(dd_programs.NUMBERS['conquest', name], board.id)
            self.call('arena_quests.update_active', challenge_id=board.id)
            for tiles, done in (([*board.coords][:-1], 0), (None, 1)):
                self.finish(board, tiles)
                units = dd_programs.saved_program(ddbridge.DD.state, program).get('units', {})
                self.assertEqual(units.get(task.key, 0), done, name)

    def battlefield(self, name):
        """The map, and what the tests look at and change on it."""
        import dd_conquest
        self.make_team()
        board, dd_ = self.board(name), ddbridge.DD
        self.call('arena_quests.update_active', challenge_id=board.id)

        def view():
            quests = self.call('arena_quests.view', challenge_id=board.id).find('quests')
            quest = quests.find('quest')
            # (owner, garrison, fans) of every tile, as the game takes a word apart
            tiles = [(word >> 14 & 63, word & 127, word >> 7 & 127) for word in map(int, quest.get('bits').split(','))]
            return quest, tiles, quests.find('container')

        def fans(tile):
            return sum(view()[1][tile][1:])

        def owner(tile):
            return view()[1][tile][0]

        def change(changes, **fields):
            run = dd_conquest.current_run(dd_.state, board)
            for tile, value in changes.items():
                run['cells'][str(tile)] = list(value)
            dd_conquest.save(dd_, board, dict(run, revision=run['revision'] + 1, **fields))
            view()

        return board, view, fans, owner, change

    def played(self, club, won=True, home=False, outcome='FINISHED'):
        """A game against a club, as the title reports and then settles it."""
        import dd_conquest
        side, other = ('home', 'away') if home else ('away', 'home')
        number = str(uuid.uuid4())
        runs = {side: 2 if won else 0, other: 0 if won else 2}
        ddbridge.DD.record_cpu_report(dict(
            game_type='ARENA', sub_mode=dd_conquest.SUB_MODE, outcome=outcome, game_uuid=number, scheduled=3,
            teams={side: 10001, other: club}, players={side: 1, other: 0}, log='', progress_stats={}, card_stats={},
            line_score={place: {'1': runs[place]} for place in runs},
            totals={place: dict(runs=runs[place], hits=1, errors=0) for place in runs}), 'digest', 1, 'Me', 0)
        self.assertEqual(ddbridge.DD.record_cpu_report(dict(game_type='ARENA', sub_mode=dd_conquest.SUB_MODE,
                                                            game_uuid=number), 'digest', 1, 'Me', 0), 'duplicate')
        self.call('arena_quests.fight', uuid=number, terr_from=-1, terr_id=-1, action=1, skill_level=4)
        return self.call('arena_game.summary', uuid=number).find('arena_game_summary')

    def options(self, skill):
        return self.call('game_option.view', game_type='ARENACONQ', skill_level=skill).find('game_options')

    def test_a_turn(self):
        """Attack, a game for a Stronghold, Steal Fans, Reinforce and Move on the Field of Dreams map."""
        import dd_conquest
        import dd_conquest_rules as rules
        board, view, fans, owner, change = self.battlefield('Field of Dreams')
        quest, tiles, container = view()
        self.assertEqual((quest.get('cap_tally'), quest.get('fan_tally'), quest.get('num_goals')), ('1', '20', '9'))
        self.assertEqual((container.get('empty'), owner(board.start)), ('1', dd_conquest.MINE))
        # To the nearest Stronghold, tile by tile, and take it.
        path, queue = {board.start: None}, [board.start]
        for tile in queue:
            for other in rules.neighbors(board, tile):
                if other not in path:
                    path[other] = tile
                    if tile == board.start or tile not in board.strongholds:
                        queue.append(other)
        target = next(tile for tile in path if tile in board.strongholds and tile != board.start)
        way = [target]
        while path[way[-1]] is not None:
            way.append(path[way[-1]])
        way.reverse()
        for source, step in zip(way, way[1:-1]):
            self.call('arena_quests.attack_empty', hex_id_from=source, hex_id_to=step)
            self.assertEqual(owner(step), dd_conquest.MINE)
        row = self.call('arena_quests.challenge_team_view', terr_id_from=way[-2], terr_id_to=target).find('challenge')
        self.assertRegex(row.get('win_chance_desc'), r'^\d+%$')
        self.assertEqual(view()[2].get('empty'), '1')           # nothing to defend
        self.assertIn(int(row.get('bar_pos')), range(11))
        locks = [entry.get('locked') for entry in row]
        self.assertEqual(locks, ['1', '1', '0', '0', '0'])
        options = self.options(4 + locks.index('0'))
        self.assertEqual((options.get('innings'), options.get('hitting_difficulty')), ('3', 'All-Star'))
        club, crowd = owner(target), fans(way[-2])
        self.assertEqual(self.call('arena_team.view', team_id=club).find('arena_team').get('id'), str(club))
        summary = self.played(club, won=False, outcome='QUIT')            # a game that is lost costs a fan
        self.assertEqual((summary.get('wins'), owner(target), fans(way[-2])), ('0', club, crowd - 1))
        self.call('arena_quests.challenge_team_view', terr_id_from=way[-2], terr_id_to=target)
        self.played(club)
        self.assertEqual((owner(target), fans(target), fans(way[-2])), (dd_conquest.MINE, crowd - 2, 1))
        self.assertEqual(int(view()[0].get('cap_tally')), len(way))

        with mock.patch.object(dd_conquest, 'cpu_turn', return_value=([], None)):
            self.assertEqual(len(self.call('arena_quests.skip_phase').find('stories')), 0)
        self.assertEqual(view()[0].get('phase'), '3')
        teams = self.call('arena_quests.steal_fans_view').findall('steal_fans/teams/team')
        self.assertEqual(len(teams), len(board.strongholds) - 2)
        rival = max(teams, key=lambda team: int(team.get('mlb_own_cnt')))
        rows, crowd = rival.findall('skill'), int(rival.get('mlb_own_cnt'))
        self.assertEqual([int(row.get('value')) for row in rows], [min(step, crowd - 1) for step in range(1, 6)])
        # Nothing announces this game but the club's roster and the difficulty.
        roster = self.call('arena_team.view', team_id=rival.get('team_id')).find('arena_team')
        self.assertEqual(roster.get('id'), rival.get('team_id'))
        self.options(5)
        self.played(int(rival.get('team_id')))
        quest = view()[0]
        self.assertEqual((quest.get('phase'), int(quest.get('reinforcements'))), ('4', len(way) // 3 + 2))
        self.assertEqual(fans(int(rows[0].get('terr_id'))), crowd - 2)

        before = fans(target)
        self.assertIn(target, [int(row.get('id')) for row in self.call('arena_quests.get_connected_capital')[0]])
        self.call('arena_quests.reinforce', terr_id=target, amount=2)
        self.assertEqual((fans(target), view()[0].get('reinforce')), (before + 2, str(len(way) // 3)))
        self.call('arena_quests.skip_phase')
        view()
        near = [int(row.get('id')) for row in self.call('arena_quests.get_connected_terr', terr_id=target)[0]]
        self.assertEqual(sorted(near), sorted(set(way) - {target}))
        self.call('arena_quests.move', terr_from_id=target, terr_to_id=board.start, amount=1)
        self.assertEqual((fans(target), fans(board.start)), (before + 1, 2))
        self.call('arena_quests.skip_phase')
        self.call('arena_quests.skip_phase')            # without a look at the board it doesn't go on
        quest = view()[0]
        self.assertEqual((quest.get('turn'), quest.get('phase')), ('2', '0'))

    def test_the_cpu_teams_move(self):
        """What the game plays back from the old board ends in the new one."""
        import random

        import dd_conquest
        board, view, fans, owner, change = self.battlefield('Egg Map')
        random.seed(26)
        moves = attacks = 0
        for _ in range(12):
            _, old, _ = view()
            tiles = [list(tile) for tile in old]
            stories = self.call('arena_quests.skip_phase').findall('stories/story')
            clubs = set()
            for story in stories:
                source, target, gone, stay, winner = (int(story.get(name)) for name in (
                    'att_hex_id', 'def_hex_id', 'att_hex_result', 'def_hex_result', 'def_owner_res'))
                self.assertNotIn(tiles[source][0], (*clubs, dd_conquest.MINE, dd_conquest.NEUTRAL))    # one move each
                self.assertIn(winner, (tiles[source][0], tiles[target][0]))
                clubs.add(tiles[source][0])
                attacks += tiles[target][0] != dd_conquest.NEUTRAL
                tiles[source][2], tiles[target][0], tiles[target][2] = gone, winner, stay
            moves += len(stories)
            quest, new, _ = view()
            self.assertEqual(quest.get('phase'), '3')
            for tile in board.coords:
                if new[tile][0] != dd_conquest.NEUTRAL:         # a club that is out leaves its ground
                    self.assertEqual(new[tile][0], tiles[tile][0])
                    self.assertGreater(sum(new[tile][1:]), 0)
                    if tile not in board.strongholds:
                        self.assertEqual(new[tile], tuple(tiles[tile]))
            for _ in range(3):
                self.call('arena_quests.skip_phase')
                view()
            change({}, phase=0, pending=None)
        self.assertGreater(moves, 12)
        self.assertGreater(attacks, 0)

    def test_the_dice(self):
        import dd_conquest_rules as rules
        for attackers, defenders in ((2, 1), (4, 2), (6, 6), (9, 3)):
            won = sum(not rules.roll(attackers, defenders)[1] for _ in range(4000)) / 4000
            self.assertAlmostEqual(won, rules.win_chance(attackers, defenders), delta=.05)
        self.assertEqual([rules.lowest_skill(own, 3) for own in (2, 3, 6, 9, 12)], [8, 7, 6, 5, 4])

    def test_simulating_an_attack(self):
        import dd_conquest
        import dd_conquest_rules as rules
        board, view, fans, owner, change = self.battlefield('Batter Up 2')
        near, other = [*rules.neighbors(board, board.start)][:2]
        change({board.start: (dd_conquest.MINE, 9), near: (5, 3), other: (5, 2)})
        self.call('arena_quests.challenge_team_view', terr_id_from=board.start, terr_id_to=near)
        with self.assertRaises(AssertionError):                     # more fans than there were
            self.call('arena_quests.sim', attacker_id=board.start, defender_id=near, attacker_score=9, defender_score=0)
        self.call('arena_quests.sim', attacker_id=board.start, defender_id=near, attacker_score=6, defender_score=0)
        self.assertEqual((owner(near), fans(near), fans(board.start)), (dd_conquest.MINE, 6, 1))
        change({board.start: (dd_conquest.MINE, 4)})
        self.call('arena_quests.challenge_team_view', terr_id_from=board.start, terr_id_to=other)
        self.call('arena_quests.sim', attacker_id=board.start, defender_id=other, attacker_score=0, defender_score=1)
        self.assertEqual((owner(other), fans(other), fans(board.start)), (5, 1, 1))

    def test_defending_a_stronghold(self):
        import dd_conquest
        import dd_conquest_rules as rules
        board, view, fans, owner, change = self.battlefield('Mom')
        near = next(rules.neighbors(board, board.start))
        club = next(club for club in board.strongholds.values() if club != dd_conquest.MINE)

        def attacked(guard):
            change({board.start: (dd_conquest.MINE, guard), near: (club, 9)}, phase=0, pending=None)
            with mock.patch.object(dd_conquest, 'cpu_turn', return_value=([], (near, board.start))):
                self.call('arena_quests.skip_phase')
            quest, _, container = view()
            self.assertEqual((quest.get('phase'), container.get('empty')), ('3', '0'))
            raid = container.find('hash')
            self.assertEqual((raid.get('terr_id_them'), raid.get('terr_id_me')), (str(near), str(board.start)))
            row = self.call('arena_quests.challenge_team_view', terr_id_from=near, terr_id_to=board.start)
            locks = [entry.get('locked') for entry in row.find('challenge')]
            self.assertEqual(4 + locks.index('0'), int(raid.get('difficulty')))
            self.assertEqual(self.call('arena_team.view', team_id=club).find('arena_team').get('id'), str(club))
            return int(raid.get('difficulty')), raid.get('difficulty_name')

        self.assertEqual(attacked(4), (8, 'Legend'))
        self.call('arena_quests.sim', attacker_id=near, defender_id=board.start, attacker_score=0, defender_score=2)
        self.assertEqual((fans(board.start), fans(near), view()[2].get('empty')), (2, 1, '1'))
        self.assertEqual(attacked(16), (6, 'All-Star'))
        self.options(6)
        summary = self.played(club, home=True)
        self.assertEqual((summary.get('is_winning_team'), summary.get('home_won')), ('true', '1'))
        self.assertEqual((fans(board.start), fans(near), view()[2].get('empty')), (16, 1, '1'))
        # Lost, and it was the last one.
        attacked(1)
        self.played(club, won=False, home=True)
        self.assertEqual((owner(board.start), fans(board.start), view()[0].get('phase')), (club, 8, '7'))
        self.call('arena_quests.restart')
        self.assertEqual((owner(board.start), view()[0].get('phase')), (dd_conquest.MINE, '0'))

    def test_a_club_without_a_stronghold_is_out(self):
        import dd_conquest
        import dd_conquest_rules as rules
        board, view, fans, owner, change = self.battlefield('Batter Up 2')
        target = next(tile for tile in board.strongholds if tile != board.start)
        club, near = board.strongholds[target], next(rules.neighbors(board, target))
        land = [tile for tile in board.coords if tile not in (*board.strongholds, near)]
        change({**{tile: (dd_conquest.MINE, 1) for tile in land}, land[0]: (club, 2), near: (dd_conquest.MINE, 30)})
        self.call('arena_quests.challenge_team_view', terr_id_from=near, terr_id_to=target)
        self.played(club)
        self.assertEqual((owner(target), owner(land[0]), view()[0].get('phase')),
                         (dd_conquest.MINE, dd_conquest.NEUTRAL, '0'))
        change({land[0]: (dd_conquest.MINE, 1)})
        self.assertEqual(view()[0].get('phase'), '8')           # "you've conquered the map"

    def test_goal_numbers_differ(self):
        self.make_team()
        numbers = [goal.get('id') for goal in self.call('arena_quests.view_challenges').iter('goal')]
        self.assertEqual(len(numbers), len(set(numbers)))


class DailyLogin(DiamondDynasty):
    def log_in(self, *when):
        import datetime
        import dd_daily

        class Clock(datetime.datetime):
            @classmethod
            def now(cls):
                return cls(*when)

        with mock.patch.object(dd_daily, 'datetime', Clock):
            days = self.call('program.stat_dashboard').find('daily_login') if ddbridge.DD.has_team else None
            reply = self.call('mlb_login.check_daily')
            return reply.find('login_data'), days, reply.find('items/item')

    def test_nothing_without_a_team(self):
        row = self.log_in(2026, 12, 24, 10)[0]
        self.assertEqual((row.get('is_first_login'), row.get('is_daily_login')), ('false', 'false'))
        self.make_team()
        self.assertEqual(self.log_in(2026, 12, 24, 10)[0].get('is_daily_login'), 'true')

    def test_a_stamp_a_day_and_a_pack_on_the_ninth(self):
        self.make_team()
        packs = len(ddbridge.DD.state['packs'])
        for day in range(1, 9):
            row, _, item = self.log_in(2026, 12, day, 18, 37)
            self.assertEqual((row.get('is_daily_login'), row.get('login_stamp_index')), ('true', str(day - 1)))
            self.assertEqual(item.get('type_id'), '0')
        self.assertEqual(row.get('time_till_daily_reset'), '5 h 23 m')
        self.assertEqual(self.log_in(2026, 12, 8, 23)[0].get('is_daily_login'), 'false')     # once a day
        self.assertEqual(sum(ddbridge.DD.state['owned_items'].values()), 8)
        self.assertEqual(len(ddbridge.DD.state['packs']), packs)
        row, _, item = self.log_in(2026, 12, 10, 9)         # a day missed keeps the card
        self.assertEqual((row.get('login_stamp_index'), item.get('name')), ('8', 'The Show Pack'))
        self.assertEqual(len(ddbridge.DD.state['packs']), packs + 1)
        self.assertEqual(self.log_in(2026, 12, 11, 9)[0].get('login_stamp_index'), '0')

    def test_the_progress_tabs_calendar(self):
        self.make_team()
        for day in (1, 2, 4, 5, 6):
            self.log_in(2026, 12, day)
        box = self.log_in(2026, 12, 7)[1]
        self.assertEqual((box.get('month'), box.get('streak'), len(box.find('days'))), ('December', '3', 31))

        def marked(key):
            return [day for day, row in enumerate(box.find('days'), 1) if row.get(key) == '1']

        self.assertEqual((marked('logged_in'), marked('is_today')), ([1, 2, 4, 5, 6], [7]))
        self.assertEqual(marked('login_reward'), [10, 19, 28])          # the ninth stamp, played daily from today on
        self.log_in(2026, 12, 8)
        self.assertEqual(self.log_in(2026, 12, 10)[1].get('streak'), '0')


class Handbook(DiamondDynasty):
    def test_topics_by_category(self):
        self.make_team()
        rows = self.call('document.view', page=1, document_category='ARENA').findall('documents/document')
        self.assertEqual((rows[0].get('title'), len({row.get('title') for row in rows})), ('Diamond Dynasty', len(rows)))
        for row in rows:
            self.assertGreater(len(row.get('content')), 100)
            self.assertNotRegex(row.get('content'), r'\n|  |\^n\^\^n\^$')
        rows = self.call('document.view', page=1, document_category='CONQUEST').findall('documents/document')
        self.assertEqual([row.get('title') for row in rows], ['Conquest'])
        self.assertIsNone(self.call('document.view', page=1, document_category='LEAGUE').find('documents'))


class PlayerUpdates(DiamondDynasty):
    def test_every_page_has_its_list(self):
        """Roster Updates and Inside Edge read the list's filter_list whether or not there is one: without, they crash."""
        for team in (False, True):
            if team:
                self.make_team()
            for route in ('mlb_players.player_changes', 'arena_matchups.list'):
                self.assertEqual(self.call(route, page=1).find('list').get('filter_list'), '')
            self.assertIsNotNone(self.call('arena_player_augments.view').find('augments'))


class Exchanges(DiamondDynasty):
    COMMON, SILVER = 721012, 721010

    def setUp(self):
        super().setUp()
        self.make_team()
        self.dd = ddbridge.DD

    def give(self, low, high, count, each=1):
        items = [card.item for card in self.dd.cards.values() if low <= card.rank <= high
                 and card.item not in self.dd.base_owned(self.dd.state)][:count]
        self.dd.save(dict(self.dd.state, owned_items={str(item): each for item in items}))
        return items

    def hand_in(self, exchange, items, each=1):
        reply = self.call('mission.advance', mission_id=exchange, item_ids=''.join(f'{item},' for item in items),
                          item_qtys=f'{each},' * len(items))
        return reply.find('advancement_results').get('state_id')

    def progress(self, exchange):
        return int(self.call('mission.view_exchange', mission_id=exchange, page=1).find('feed/mission').get(
            'current_progress'))

    def test_a_half_filled_exchange_keeps_its_points(self):
        items = self.give(75, 79, 5)
        packs = len(self.dd.state['packs'])
        self.assertEqual((self.hand_in(self.SILVER, items[:2]), self.progress(self.SILVER)), ('0', 2))
        self.assertEqual(len(self.dd.state['packs']), packs)
        self.assertNotIn(str(items[0]), self.dd.state['owned_items'])       # handed in all the same
        self.assertEqual((self.hand_in(self.SILVER, items[2:4]), self.progress(self.SILVER)), ('1', 0))
        self.assertEqual(len(self.dd.state['packs']), packs + 1)

    def test_the_same_cards_count_again(self):
        items = self.give(75, 79, 3, each=2)
        packs = len(self.dd.state['packs'])
        self.assertEqual([self.hand_in(self.SILVER, items), self.hand_in(self.SILVER, items)], ['1', '1'])
        self.assertEqual(len(self.dd.state['packs']), packs + 2)

    def test_cards_that_are_gone_are_not_an_error(self):
        items = self.give(75, 79, 3)
        self.hand_in(self.SILVER, items[:1])
        self.assertEqual((self.hand_in(self.SILVER, items), self.progress(self.SILVER)), ('0', 1))

    def test_more_than_a_page_of_different_cards(self):
        items = self.give(0, 60, 110)
        self.assertEqual(self.hand_in(self.COMMON, items), '1')


class Collections(DiamondDynasty):
    ORIOLES, AL_EAST = 27200, 27230

    def setUp(self):
        super().setUp()
        self.make_team()
        self.dd = ddbridge.DD

    def give(self, *items):
        owned = dict(self.dd.state.get('owned_items', {}))
        for item in items:
            owned[str(item)] = owned.get(str(item), 0) + 1
        self.dd.save(dict(self.dd.state, owned_items=owned))
        return list(items)

    def members(self, number):
        return list(dd_collections.members(self.dd, dd_collections.COLLECTIONS[number]))

    def view(self, number, **params):
        return self.call('collection.view', collection_id=number, **params).find('collection')

    def collect(self, number, items):
        return self.call('collection.advance', collection_id=number, item_ids=','.join(map(str, items)))

    def finish(self, number):
        reply = None
        items = self.give(*self.members(number))
        for start in range(0, len(items), 100):
            reply = self.collect(number, items[start:start + 100])
        return reply

    def test_cards_that_go_in_count_and_pay(self):
        items = self.give(*self.members(self.ORIOLES))
        before = self.view(self.ORIOLES)
        self.assertEqual((before.get('progress_current'), before.get('complete')), ('0', '0'))
        needed = [int(row.get('qty_required')) for row in before.find('rewards')]
        self.assertEqual(needed, sorted(needed))            # the page takes the last one for the big prize
        self.assertEqual([row.get('has_collected') for row in before.find('rewards')], ['0'] * 4)
        stubs = self.dd.state.get('program_stubs', 0)
        reply = self.collect(self.ORIOLES, items[:needed[0]])
        self.assertEqual([[row.get(key) for key in ('id', 'complete', 'is_complete', 'is_live_series')]
                          for row in reply.findall('collection')], [['27200', '0', 'false', '1']])
        self.assertEqual(self.dd.state['program_stubs'] - stubs, 100)
        after = self.view(self.ORIOLES)
        self.assertEqual(int(after.get('progress_current')), needed[0])
        self.assertEqual([row.get('has_collected') for row in after.find('rewards')], ['1', '0', '0', '0'])
        self.assertEqual({row.get('collected') for row in after.find('items')
                          if int(row.get('id')) in items[:needed[0]]}, {'1'})
        spare = next(item for item in items[:needed[0]] if item not in self.dd.base_owned(self.dd.state))
        with self.assertRaisesRegex(AssertionError, 'cannot be sold'):
            self.call('inventory.quick_sell', item_ids=str(spare))

    def test_five_teams_finish_their_division(self):
        for team in range(27200, 27204):
            reply = self.finish(team)
            self.assertEqual((reply.find('collection').get('complete'), reply.find('division_al_east').get('complete')),
                             ('1', '0'))
        row = self.call('collection.view_live_series').find('divisions/division')
        self.assertEqual([row.get(key) for key in ('collected', 'collection_max', 'complete')], ['4', '5', '0'])
        stubs = self.dd.state['program_stubs']
        reply = self.finish(27204)
        self.assertEqual([(row.tag, row.get('id')) for row in reply
                          if row.tag != 'collection' and row.get('complete') == '1'], [('division_al_east', '27230')])
        self.assertEqual(self.dd.state['program_stubs'] - stubs, 600 + 5000)
        show = self.call('collection.celebration', collection_id=self.AL_EAST, collection_type=1).find('collection')
        self.assertEqual([row.get('name') for row in show.find('items')],
                         ['Zack Britton', 'Fred Lynn', 'Graig Nettles', 'Zach Eflin', 'Tony Fernandez'])
        prize = show.find('rewards/reward')
        self.assertEqual([prize.get(key) for key in ('name', 'stubs', 'type_id')], ['Dustin Pedroia', '5000', '0'])
        # Asked again, as the page does for a division that wasn't finished with its last team: nothing twice.
        again = self.call('collection.advance', collection_id=self.AL_EAST, item_ids='')
        self.assertEqual({row.get('complete') for row in again}, {'0'})

    def test_collect_all_takes_the_five_teams_of_a_division(self):
        first, second = self.members(27200)[:2], self.members(27201)[:1]
        self.give(*first, *second)
        items = self.call('collection.view_collect_all', collection_id=self.AL_EAST, division_id=91).find('items')
        base = self.dd.base_owned(self.dd.state)
        rows = [(row.get('collection_id'), int(row.get('id'))) for row in items.find('available')
                if int(row.get('id')) not in base]
        self.assertEqual(rows, [*(('27200', item) for item in first if item not in base),
                                *(('27201', item) for item in second if item not in base)])
        self.assertEqual((items.get('have_collectable_cards'), items.get('have_locked_cards')), ('1', '0'))
        self.assertEqual(sum(int(items.get(f'rarity_{grade}')) for grade in range(6)), len(items.find('available')))
        self.call('collection.toggle_is_collectable', item_id=second[0])
        items = self.call('collection.view_collect_all', collection_id=self.AL_EAST, division_id=91).find('items')
        self.assertEqual([row.get('id') for row in items.find('locked')], [str(second[0])])
        self.call('collection.toggle_is_collectable', item_id=second[0])
        reply = self.call('collection.advance', collection_ids='27200,27201', item_counts='2,1',
                          item_ids=','.join(map(str, first + second)))
        self.assertEqual([row.get('id') for row in reply.findall('collection')], ['27200', '27201'])
        self.assertEqual([self.view(number).get('progress_current') for number in (27200, 27201)], ['2', '1'])

    def test_the_collect_tab(self):
        groups = {row.get('id'): row for row in self.call('collection.view_groups').find('collection_groups')}
        self.assertEqual(groups['10010'].get('name'), 'Live Series')    # the page behind it opens for this number alone
        self.assertEqual(groups['10010'].get('total_collections'), '39')
        for number in groups:
            self.assertTrue(len(self.call('collection.view_collections', collection_group_id=number).find('collections')))

    def test_sds_numbers(self):
        self.assertEqual((len(dd_collections.SERIES_COLLECTIONS),
                          sum(entry.tiers[-1][0] for entry in dd_collections.SERIES_COLLECTIONS)), (42, 1428))
        self.assertEqual([len(entry.members) for entry in dd_collections.FEATURED], [22, 26, 32, 32, 35])
        names = [dd_economy.ITEMS[made.value][0] for _, made in dd_collections.VOUCHERS]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn('Zobrist & Beltran & Martinez Contributor Series Voucher', names)

    def test_the_inning_bosses_give_a_voucher_for_the_path(self):
        bosses, voucher = 27600, 27601
        self.assertEqual([row.get('name') for row in self.view(bosses).find('items')], ['Chipper Jones', 'Ted Williams'])
        self.finish(bosses)
        xp = dd_progression.current(self.dd.state)['xp']
        self.assertEqual(self.view(bosses).find('rewards/reward').get('name'), '10th Inning XP Path Voucher')
        self.assertEqual(self.dd.state['owned_items'].get(str(self.members(voucher)[0])), 1)    # it is paid out
        self.collect(voucher, self.members(voucher))
        self.assertEqual(dd_progression.current(self.dd.state)['xp'] - xp, 30000)

    def test_spotlight_players(self):
        """A month's two collections, and the ones that its programs ask for."""
        groups = [row.get('name') for row in self.call('collection.view_groups').find('collection_groups')]
        self.assertEqual([name for name in groups if name.endswith('Spotlight')], [f'{month} Spotlight' for month in (
            'September', 'August', 'July', 'June', 'May', 'April')])
        may = next(entry for entry in dd_collections.COLLECTIONS.values() if entry.name == 'May Retro Lightning')
        self.assertEqual([step for step, _ in may.tiers], [5, 10, 15])
        player = dd_economy.PACKS[may.tiers[0][1][0].value].name
        self.assertEqual(player, 'May Spotlight Player Pack')
        packs = lambda: sum(pack['product'] == may.tiers[0][1][0].value for pack in self.dd.state['packs'].values())
        self.collect(may.id, self.give(*self.members(may.id)[:5]))
        self.assertEqual(packs(), 1)
        program = next(program for program in dd_programs.PROGRAMS.values() if program.name == 'May Spotlight Drop 1')
        task = next(task for task in program.tasks if task.link == 'Spotlight in May Spotlight Week 1 Pack')
        number = dd_programs.NUMBERS['collection', task.link]
        self.collect(number, self.give(*self.members(number)[:task.target]))
        self.assertEqual(dd_programs.saved_program(self.dd.state, program)['points'], task.points)

    def test_equipment_from_packs_counts(self):
        self.give(541006, 541006, 541031)
        bats, sounds = 27412, 27411
        self.assertEqual({row.get('name'): row.get('quantity') for row in self.view(bats).find('items')
                          if row.get('quantity') != '0'}, {'Victus Pencil Bat Skin': '2'})
        self.assertEqual(self.view(sounds).find('items/item').get('name'), 'Stadium Horn')  # what is owned comes first
        self.collect(bats, [541006])
        self.assertEqual(self.view(bats).get('progress_current'), '1')

    def test_saves_of_the_released_version(self):
        infield = 26101
        cards = [self.dd.cards[item] for item in self.members(infield)]
        saved = dict(locked=[card.fields()['uuid'] for card in cards[:2]], claimed=False)
        self.dd.save(dict(self.dd.state, starter_collection=saved))
        self.assertEqual(self.view(infield).get('progress_current'), '2')
        self.dd.save(dict(self.dd.state, starter_collection=dict(saved, claimed=True)))
        self.assertEqual(self.view(infield).get('complete'), '1')
        # It paid a voucher for a team and took five of them for a division.
        voucher = dd_collections.OLD_VOUCHERS[0].value
        self.give(voucher)
        done = {'27200': dict(locked=self.members(27200)[:26], paid=[10, 20, 30, 40]), '27230': dict(locked=[voucher], paid=[])}
        self.dd.save(dict(self.dd.state, dd_collections=done))
        self.assertEqual(self.view(27200).get('complete'), '1')
        division = self.call('collection.view_live_series').find('divisions/division')
        self.assertEqual((division.get('collected'), division.get('complete')), ('1', '0'))
        self.assertTrue(self.call('arena.enter').find('recently_earned/items') is not None)
        self.call('inventory.view_item', item_id=voucher)


@unittest.skipUnless(STATS and (STATS / 'PLAYERS_LIVE.BIN').is_file(), 'DD_TEST_STATS: no roster files')
class Newcomers(unittest.TestCase):
    """Cards of people that the game's roster doesn't have (dd_newcomers.py)."""
    CARD = dict(uuid='7' * 32, name='Ben Zobrist', series='MLBx', team_short_name='CHC', display_position='2B', ovr=99,
                height='6\'3"', weight='210 lbs', born='Illinois', age=35, bat_hand='S', throw_hand='R',
                jersey_number='18', contact_left=120)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.romfs = Path(folder.name) / 'romfs'
        self.stats = shutil.copytree(STATS, self.romfs / 'FRONTEND' / 'STATS')

    def cards(self, *records):
        found, _ = dd.map_imported_cards(self.stats, list(records))
        return sorted(found.values(), key=lambda card: card.imported['uuid'])

    def write(self, path, text=''):
        path = self.romfs / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode('cp1252'))

    def test_he_plays_with_his_own_name_and_body(self):
        other = dict(self.CARD, uuid='8' * 32, display_position='LF', ovr=90)
        first, second = self.cards(self.CARD, other)
        bio = first.biography()
        self.assertEqual((first.first, first.last, first.team, first.position, first.rank),
                         ('Ben', 'Zobrist', 20, 3, 99))
        self.assertEqual([bio[key] for key in ('height', 'weight', 'age', 'jersey_number')], [75, 210, 35, 18])
        self.assertEqual(first.hands(), dict(bat_hand='S', throw_hand='R'))
        self.assertTrue(bio['player_flags'] & 4)                            # a built face: there is no scan of him
        self.assertEqual(first.attributes[dd.RATINGS['contact_left']], 120)
        self.assertEqual(second.player_id, first.player_id)                 # the same person can't be in a squad twice
        self.assertIn(first.player_id, dd_newcomers.NUMBERS)

    def test_nobody_else_has_his_number(self):
        roster = {card.player_id for card in dd.load_players(STATS, include_non_mlb=True).values()}
        self.assertFalse(roster & set(dd_newcomers.NUMBERS))
        names = {f'player{index}': '' for index in range(1500)}
        numbers = dd_newcomers.roster_numbers(names, ())
        self.assertEqual(len(set(numbers.values())), 1500)
        self.assertEqual(numbers, dd_newcomers.roster_numbers(dict(reversed(names.items())), ()))

    def test_the_announcers_know_him(self):
        """Their names go by the roster's numbers: a Legend's before that of his younger self, or a surname's."""
        self.write('NSW/AUDIO/PXP.KEY', '<PARAMETERLIST value="786" name="PlayerID">' + ''.join(
            f'<PARAMETER value="{number}">{name}</PARAMETER>' for number, name in (
                (16874, 'Zobrist Ben2009'), (8035, 'Zobrist Ben'), (24387, 'Zobrist BenL'), (6684, 'Williams'),
                (24401, 'Williams SmokeyJoeL'), (4377, 'Adams')))
                   + '</PARAMETERLIST><PARAMETER value="1">Adams Zeke</PARAMETER>')
        league = dict(self.CARD, series='The Negro Leagues', display_position='SP')
        man, legend, other = self.cards(self.CARD, dict(league, uuid='8' * 32, name='Smokey Joe Williams'),
                                        dict(self.CARD, uuid='9' * 32, name='Zeke Adams'))
        self.assertEqual([card.player_id for card in (man, legend, other)], [24387, 24401, 4377])
        self.assertEqual((legend.first, legend.last), ('Smokey Joe', 'Williams'))
        self.assertTrue(dd_newcomers.flags(legend) & dd_newcomers.BUILT_FACE)
        self.assertEqual([dd_newcomers.flags(card) & (dd_newcomers.BUILT_FACE | dd_newcomers.LEGEND)
                          for card in (man, legend, other)], [0x40004, 0x40004, 4])
        # The scans of the faces, whose folders go by the number or the name. Arms and neck need the title's own list.
        self.write('PS4/CHARACTERS/ASSETNAMES.CSV', '3011,Robinson_Jackie,-1\n24401,Williams_SmokeyJoeL,-1\n')
        for folder in ('WILLIAMS_SMOKEYJOEL', 'ZOBRIST_BEN', 'ADAMS_ZEKE'):
            for path in ('AND/CHARACTERS/HEADS/{0}/{0}_HEAD.MOD', 'NSW/CHARACTERS/HEADS/{0}/{0}-COLOR.TEX'):
                self.write(path.format(folder))
        self.assertFalse(dd_newcomers.scans(self.romfs)(4377, 'Zeke', 'Adams'))
        self.write('PS4/CHARACTERS/MASTERFILES/PLAYERTUNE.BIN',
                   b''.join(bytes(72) + struct.pack('<Hxx', number) for number in (8035, 24401)))
        for name, number in (('BTTRSTRM', 8035), ('PITCHERSTREAM', 24401)):        # his own stance, his own motion
            self.write(f'PS4/ANIMATION/{name}.BBS', struct.pack('<8I', 1, 1, 32, 0, 0, 0, 72, 0) + bytes(32)
                       + struct.pack('<Q', number))
        people = self.cards(self.CARD, dict(league, uuid='8' * 32, name='Smokey Joe Williams'),
                            dict(self.CARD, uuid='9' * 32, name='Zeke Adams'))
        self.assertEqual([(card.player_id, dd_newcomers.flags(card) & dd_newcomers.BUILT_FACE) for card in people],
                         [(8035, 0), (24401, 0), (4377, 4)])
        styles = [(bio['anim_batting_style'], bio['anim_pitching_style']) for bio in
                  (card.biography() for card in people)]
        self.assertEqual((styles[0][0], styles[1][1]), (8035, 24401))
        self.assertNotIn(4377, styles[2])

    def test_a_pitcher_without_a_control_rating(self):
        pitches = dict(pitches=[dict(name=name, control=control, velocity=70, movement=80, usage=50)
                                for name, control in (('Palmball', 0), ('Sinker', 55))])
        row = dd.imported_attributes(None, dict(ovr=85, bb_per_bf=104, pitches=pitches))
        self.assertEqual((list(row[48:51]), list(row[72:75])), ([99, 55, 0], [11, 1, 255]))


class PackCards(DiamondDynasty):
    def setUp(self):
        super().setUp()
        self.make_team()
        self.dd = ddbridge.DD

    def test_the_no_sell_mark(self):
        """The cards show the red "No Sell" for 0 and none for -1; the menus only sell what has -1."""
        items = [card.item for card in self.dd.cards.values() if card.item not in self.dd.base_owned(self.dd.state)][:2]
        self.dd.save(dict(self.dd.state, owned_items={str(item): 1 for item in items}, no_sell_items={str(items[1]): 1}))
        base = self.dd.base_owned(self.dd.state)
        self.assertEqual([self.dd.card_ownership(item, base)['no_sell'] for item in (*items, min(base))], [-1, 0, 0])
        packs = {row.get('name'): row.get('no_sell') for row in self.call('inventory.view_packs').iter('item')}
        self.assertEqual((packs['The Show Pack'], packs['DD Starter Pack']), ('-1', '0'))
        self.dd.unlock_all_cards = True             # a card that is only lent has none
        lent = next(item for item in self.dd.cards if item not in base and item not in items)
        self.assertEqual(self.dd.card_ownership(lent, base), dict(quantity=1, no_sell=-1))
        self.assertEqual([dd_economy.sale_mark(value) for value in (True, 0)], [0, -1])

    def test_the_show_pack_gives_no_uniform_without_a_picture(self):
        import dd_cosmetics
        kit = dict(rarity_id=2, sub_category_id=dd_cosmetics.UNIFORM_SUB)
        pool = {1: dict(kit, texture_name=''), 2: dict(kit, texture_name='UNI_SEA-HOME'),
                3: dict(kit, texture_name='', sub_category_id=dd_cosmetics.SOUND_CATEGORY)}     # sounds share one
        with mock.patch.object(dd_cosmetics, 'catalogue', lambda romfs: pool), mock.patch.object(
                dd_economy, 'randbelow', lambda top: 1):
            self.assertEqual({dd_economy.assorted_item(self.dd) for _ in range(60)}, {2, 3})

    def test_a_choice_pack_says_what_is_new(self):
        self.dd.save(dict(self.dd.state, program_stubs=50000, owned_items={'541023': 2}))
        self.call('show_shop_product.buy', product_id=dd_economy.TOPPS_BATS, quantity=1)
        pack = next(row.get('id') for row in self.call('inventory.view_packs').iter('item')
                    if row.get('name') == dd_economy.PACKS[dd_economy.TOPPS_BATS].name)
        rows = self.call('inventory.draft_pack_open', item_id=pack).findall('draft/picks_current/item')
        self.assertEqual([(row.get('name'), row.get('quantity')) for row in rows],
                         [('2026 Topps Autumn Ascensions', '2'), ('2026 Topps Black Gold', '0'),
                          ('2026 Topps Heavy Lumber', '0')])
        self.assertTrue(all(row.find('item_exclusives') is not None and row.get('slot_type_name') == 'Bat'
                            for row in rows))
        picked = self.call('inventory.draft_pack_submit_picks', item_draft_pack_id=pack, current_round=0,
                           item_pick_ids='541024').find('draft/picks_previous/item')
        self.assertEqual((picked.get('quantity'), picked.get('no_sell')), ('1', '0'))

    def test_a_free_pack_leaves_the_home_tab_once_taken(self):

        def tiles():
            return [row.get('id') for row in self.call('dynamic_tiles.view', tile_group='DD').iter('Tiles')]

        offer = str(dd_economy.TOPPS_BATS)
        self.assertIn(offer, tiles())
        self.call('show_shop_product.buy', product_id=offer, quantity=1)
        self.assertNotIn(offer, tiles())
        row = next(row for row in self.call('show_shop_product.view', filter='PACKS').iter('product')
                   if row.get('id') == offer)
        self.assertEqual((row.get('purchase_limit_tab'), row.get('purchase_limit_used'), row.get('quantity_remaining')),
                         ('1', '1', '0'))

    def test_the_shop_button_says_free_while_something_is(self):
        def tag():
            products = self.call('show_shop_product.get_status').find('products')
            return products.get('free_or_sale'), products.get('show_tag')

        free = {str(number): product.limit for number, product in dd_economy.SHOP.items() if not product.cost}
        last = free.popitem()
        self.dd.save(dict(self.dd.state, shop_purchase_counts=free))
        self.assertEqual(tag(), ('1', '1'))
        self.dd.save(dict(self.dd.state, shop_purchase_counts=dict([*free.items(), last])))
        self.assertEqual(tag(), ('1', '0'))


class Logos(DiamondDynasty):
    """What the Logo Editor saves (dd_logo): it goes into the stock logo file, the only one the game can read here."""
    def setUp(self):
        super().setUp()
        self.file = self.game_dir / 'game' / 'romfs' / 'CROSS' / 'DEFAULTLOGO' / 'DD_DEFAULTLOGO.BIN'
        self.file.parent.mkdir(parents=True)
        self.stock = self.packed('--S------')       # the game itself fills the team logo and the helmets
        self.file.write_bytes(self.stock)
        self.make_team()

    @staticmethod
    def packed(marks):
        """Nine logos, a letter each: team, home jersey, cap, helmet and jacket, away jersey, cap, helmet and jacket."""
        return dd_logo.zlib.compress(b''.join(mark.encode() * dd_logo.SIZE for mark in marks)) + b'\0'

    def in_game(self):
        """The nine logos the game has after opening Diamond Dynasty."""
        self.call('arena_team.check_arena_state')
        return ''.join(chr(logo[0]) for logo in dd_logo.read(self.file))

    def save(self, marks):
        out = ET.fromstring(ddbridge.route(mock.Mock(), 'arena_team.upload_creation', dict(
            arena_team_id=10001, logo_version=1, uniform_favorite_colors='1,2,3,'), {'data': self.packed(marks)}, None))
        return out.findtext('status/id'), out.findtext('status/message')

    def test_a_saved_logo_is_there_next_time(self):
        self.assertEqual(self.in_game(), 'S-SS---S-')
        self.assertEqual(self.save('TJSS---S-'), ('1', dd_logo.SAVED))
        self.assertEqual(ddbridge.DD.state['team']['uniform_favorite_colors'], '1,2,3,')
        # a game puts back what was read at the start: only what was changed since counts
        self.save('S-SS-A-S-')
        self.assertEqual(self.in_game(), 'TJTT-A-T-')
        self.save('TJCT-A-T-')                      # now the home cap's own logo: the last one changed
        self.assertEqual(self.in_game(), 'CJCC-A-C-')
        self.save('UJCC-A-C-')
        self.assertEqual(self.in_game(), 'UJUU-A-U-')

    def test_the_game_files_keep_their_original(self):
        self.save('TJSS---S-')
        saved = self.file.read_bytes()
        original = self.file.with_name('DD_DEFAULTLOGO.BIN.dd-orig')
        self.assertEqual(original.read_bytes(), self.stock)
        self.file.write_bytes(self.stock)           # the setup put the game's files back
        dd_logo.install(ddbridge.DD)
        self.assertEqual(self.file.read_bytes(), saved)
        (self.data / 'dd-logo.bin').unlink()        # a new profile
        dd_logo.install(ddbridge.DD)
        self.assertEqual(self.file.read_bytes(), self.stock)

    def test_with_the_patch_set_every_logo_is_its_own(self):
        """Fastball's patch set dd_logos: the game takes the file as it is, and reads it again after a save."""
        with mock.patch.object(dd_logo, 'EXACT', True):
            dd_logo.install(ddbridge.DD)
            self.assertEqual(self.in_game(), 'S-SS---S-')           # as the game fills its own logos
            out = ddbridge.route(mock.Mock(), 'arena_team.upload_creation', {}, {'data': self.packed('TJCH-A-K-')},
                                 None)
            self.assertIsNotNone(ET.fromstring(out).find('response/arena_team'))    # saved, and no message
            self.assertEqual(''.join(chr(logo[0]) for logo in dd_logo.read(self.file)), 'TJCH-A-K-')
            self.save('UJCH-A-K-')
            self.assertEqual(self.in_game(), 'UJCH-A-K-')
        dd_logo.install(ddbridge.DD)                                # back to a game without it
        self.assertEqual(self.in_game(), 'UJUU-A-U-')
        self.save('VJUU-A-U-')
        self.assertEqual(self.in_game(), 'VJVV-A-V-')
        with mock.patch.object(dd_logo, 'EXACT', True):             # what the caps showed stays until it is changed
            dd_logo.install(ddbridge.DD)
            self.assertEqual(self.in_game(), 'VJVV-A-V-')
            self.save('VJCV-A-V-')
            dd_logo.install(ddbridge.DD)
            self.assertEqual(self.in_game(), 'VJCV-A-V-')

    def test_the_runtime_says_that_it_has_the_patch_set(self):
        import server
        lines = 'romfs a\ndata b\nlog c\n{}start\n'
        self.assertIs(server.child_settings(io.BytesIO(lines.format('logos 1\n').encode()))['logos'], True)
        self.assertNotIn('logos', server.child_settings(io.BytesIO(lines.format('').encode())))

    def test_a_broken_logo_changes_nothing(self):
        for data in (b'', b'no logo', dd_logo.zlib.compress(b'x' * 100)):
            out = ddbridge.route(mock.Mock(), 'arena_team.upload_creation', {}, {'data': data}, None)
            self.assertEqual(ET.fromstring(out).findtext('status/message'), 'The logo could not be saved.')
        self.assertEqual(self.file.read_bytes(), self.stock)


# The shared tests run once, in DiamondDynasty itself.
for _class in [c for c in globals().values() if isinstance(c, type) and issubclass(c, DiamondDynasty)
               and c is not DiamondDynasty]:
    for _name in [n for n in vars(DiamondDynasty) if n.startswith('test_') and n not in vars(_class)]:
        setattr(_class, _name, None)
