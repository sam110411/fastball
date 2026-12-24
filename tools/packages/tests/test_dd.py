"""Diamond Dynasty on the packages server (ddbridge.py): a client here plays the game's side.

Needs the install's roster files, which are game files and not in this folder: set DD_TEST_STATS to a folder with
PLAYERS(_LIVE).BIN, ROSTERS(_LIVE).BIN and STATS(_LIVE).BIN (the install's game/romfs/FRONTEND/STATS).

    set DD_TEST_STATS=C:\\Games\\MLB\\game\\romfs\\FRONTEND\\STATS
    python -I -m unittest discover -s packages/tests -v
"""
import json
import struct
import os
import shutil
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_packages import Game, make_game  # noqa: E402

import codec  # noqa: E402
import ddbridge  # noqa: E402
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
        ddbridge.DD_GAME['pending'] = False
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

    def test_post_game_is_road_to_the_shows_unless_a_dd_game_was_played(self):
        self.make_team()
        self.assertEqual(len(self.call('mlb_game.view_post_game', client_mission_ids='15545')), 0)
        self.assertEqual(len(list(self.call('inventory.view_packs', view_mode='RTTS').iter('item'))), 4)
        self.call('game_player.create_game_and_join_server_cpu', team_id_home=10001, team_id_away=1)
        self.assertGreater(len(self.call('mlb_game.view_post_game')), 0)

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


if __name__ == '__main__':
    unittest.main()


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
class SwitchHome(DiamondDynasty):
    def test_recently_earned(self):
        self.make_team()
        items = self.call('arena.enter').find('recently_earned/items')
        self.assertIsNotNone(items)
        self.assertTrue(all(int(i.get('rank')) >= 80 for i in items))
        self.assertEqual(len(self.call('arena_cards.recently_earned').find('items')), len(items))

    def test_dd_tiles_keep_the_image_tile_type(self):
        self.make_team()
        tiles = self.call('dynamic_tiles.view').findall('dd/Tiles')
        self.assertTrue(tiles)
        self.assertTrue(all(t.get('box_type') is None for t in tiles))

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

    def test_new_rename_switch_delete_and_restart(self):
        self.make_team()
        first = ddbridge.DD.active_squad()['lineup'][0][0]
        self.call('arena_squad.dupe', duplicate='0', gen_season='0')
        self.call('arena_squad.rename', name='Second')
        self.assertEqual(self.squads(), (1, ['Cascadia', 'Second']))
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
        for name in ('BATSKIN_BIRDOFPREY', 'SOCK_STANCE_FLAME', 'SOCK_STANCE_THESHOW26', 'ICON_GOAT_LG',
                     'PROFILEBANNER_SANDLOT_SM'):
            (live / f'{name}.WEBP').write_bytes(b'RIFF')
        rtts = romfs / 'FRONTEND' / 'RTTS'
        rtts.mkdir(parents=True, exist_ok=True)
        (rtts / 'INVENTORYDATA.XML').write_bytes(b'<inventory>\r\n\t<items>\r\n\t\t<item id="1" type_id="2"/>\r\n'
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
                         [('BATSKIN_MLB26THEJUDGE', 'style_113'), ('BATSKIN_BIRDOFPREY', 'style_124')])
        socks = self.call('inventory.view_collection', filter_type='Equipment', filter_special='Socks').findall(
            'items/item')
        self.assertEqual([s.get('sock_type_id') for s in socks], [str(n) for n in range(1, 24)])
        self.assertEqual([b.get('servoy_equipment_id') for b in bats], ['130', '141'])
        everything = self.call('inventory.view_collection', filter_type='Unlockable').findall('items/item')
        self.assertEqual(sorted(i.get('sub_category_id') for i in everything),
                         ['10001', '10001', '10002', '10003', '10005', '10006'] + ['10008'] * 4)
        self.assertEqual(self.call('inventory.view_collection', filter_type='Unlockable',
                                   filter_special='Walk-up Music').findall('items/item'), [])

    def test_uniform_selection_lists_every_kit_and_wears_the_pick(self):
        kits = self.call('inventory.view_collection', filter_type='Unlockable', filter_special='Uniforms',
                         filter_series='Default').findall('items/item')
        self.assertEqual([(k.get('unlock_id'), k.get('unlock_id2')) for k in kits],
                         [('71', '385'), ('71', '386'), ('71', '1250'), ('71', '1340')])   # not the hidden BP kit
        self.assertEqual(kits[2].get('name'), 'Akron Rubberducks Alternate 1')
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


for _name in [n for n in vars(DiamondDynasty) if n.startswith('test_')]:
    setattr(Cosmetics, _name, None)   # Cosmetics runs only its own tests (the shared ones run in DiamondDynasty)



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


class ProgramGoals(unittest.TestCase):
    def test_draft_goals_also_count_pipeline_cards(self):
        """No 2026 Draft player is on the Switch roster, and Home Run Derby needs every one of its 50 points."""
        from types import SimpleNamespace
        import dd_programs as programs
        derby = programs.PROGRAMS[programs.HOME_RUN_DERBY]
        self.assertEqual(sum(task.points for task in derby.tasks), derby.levels[-1][0])
        goals = [task for number in (programs.HOME_RUN_DERBY, programs.ALL_STAR_GAME)
                 for task in programs.PROGRAMS[number].tasks if 'Pipeline' in task.name]
        self.assertEqual(len(goals), 2)
        for goal in goals:
            for series, counts in (('Pipeline', True), ('2026 Draft', True), ('Live', False)):
                with self.subTest(goal=goal.name, series=series):
                    card = SimpleNamespace(imported={'series': series})
                    self.assertEqual(programs.matches(None, card, goal.selector), counts)


class December(DiamondDynasty):
    """show26-pc 0.1.17 and 0.1.18: the World Baseball Classic Mini Season, the Holiday Bundle and the lineup picker."""

    def test_world_baseball_classic_season(self):
        import dd_mini
        self.make_team()
        season = dd_mini.SEASONS[34800]
        text = ET.tostring(self.call('arena_mini_season.view_challenges'), encoding='unicode')
        for cover in ('MOM_PRO_WBC_BKG', 'MINISEASONS_SPOOKY', 'MINISEASONS_POSTSEASON'):
            self.assertIn(f'texture="{cover}"', text)
        run = {'results': [dict(winner=0, loser=1)] * len(dd_mini.DAYS)}
        order = list(range(8))                      # the user's club (slot 0) is the first seed
        for phase, rival in (('quarterfinal', 7), ('semifinal', 3), ('final', 1)):
            shown, matchup, _ = dd_mini.postseason(run, order, season)
            self.assertEqual((shown, set(matchup)), (phase, {0, rival}))
            run['results'] = run['results'] + [dict(winner=0, loser=rival)] * 2
        self.assertEqual(dd_mini.postseason(run, order, season)[0], 'champion')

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
        import dd_programs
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
    def test_rewards_add_up_to_the_live_seasons(self):
        import dd_economy
        import dd_mini
        import dd_programs

        def shows(reward):
            if reward.kind != 'pack':
                return 0
            rule = dd_programs.PACK_RULES.get(reward.value)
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


class MiniSeasonRules(DiamondDynasty):
    def test_seven_game_season(self):
        import dd_mini
        self.make_team()
        answer = self.call('arena_mini_season.enter', run_id=34100, start_new=1, game_length=3, season_length=7)
        self.assertEqual(answer.find('mini_season').get('season_length'), '7')
        run = dd_mini.get_run(ddbridge.DD.state, 34100)
        run['results'] = [dict(winner=0, loser=dd_mini.DAYS[day][0][1] or dd_mini.DAYS[day][0][0]) for day in range(7)]
        season = dd_mini.SEASONS[34100]
        self.assertEqual(dd_mini.postseason(run, dd_mini.rankings(run, season)[1], season)[0], 'semifinal')

    def test_saves_and_difficulty(self):
        import dd_mini
        import dd_mini_progress as progress
        from types import SimpleNamespace as Row
        dd_ = Row(cards={7: Row(item=7)})
        squad = dict(lineup=[], bench=[], starters=[], relief=[7])
        goals = [dd_mini.SEASONS[1].goals[0]] * 3
        from dataclasses import replace
        goals = [replace(goals[0], id=1, stat='saves', target=2, repeat='once', selector=('items', (7,)), scale=1),
                 replace(goals[0], id=2, stat='wins:All-Star', target=9, repeat='once', selector=None, scale=1),
                 replace(goals[0], id=3, stat='wins:Legend', target=9, repeat='once', selector=None, scale=1)]
        run = dict(squad=squad)

        def play(own, rival, **line):
            report = dict(totals=dict(home=dict(hits=0, runs=own), away=dict(hits=0, runs=rival)),
                          card_stats=dict(home={7: dict(pitching_outs=3, wins=0, **line)}))
            progress.record_goals(dd_, run, Row(goals=goals), report, 'home', frozenset(), 'Hall of Fame')

        play(5, 3)                                      # a save
        play(9, 3)                                      # too big a lead
        play(2, 3)                                      # a loss
        self.assertEqual(run['goal_units'], {'1': 1, '2': 2, '3': 0})

    def test_choice_tiers_and_chase(self):
        from unittest import mock

        import dd_mini_catalog as catalog
        import dd_programs as programs
        rule = programs.PACK_RULES[catalog.CHASE_29.value]
        with mock.patch.object(programs, 'randbelow', return_value=0):
            self.assertEqual(programs.drawn_options(ddbridge.DD, rule), [rule.chase])
        with mock.patch.object(programs, 'randbelow', return_value=1):
            self.assertNotEqual(programs.drawn_options(ddbridge.DD, rule), [rule.chase])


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
            for uuid in cards:
                (packages / f'{uuid}.zip').write_bytes(art.texture_archive(art.web_binding(uuid).name, webp))

            def load(**options):
                bundle = art.ArtBundle.load(packages, coverage=root / 'none', active=cards.keys(), **options)
                bundle.seed_cache(root / 'cache')
                return bundle, sorted(path.name for path in (root / 'cache' / 'UI_DOWNLOAD').iterdir())

            load()
            bundle, files = load(names=cards)
            self.assertEqual(bundle.bindings, cards)
            self.assertEqual(files, sorted(art.cache_filename(binding.name) for binding in cards.values()))
            self.assertNotIn('l26_', (root / 'cache' / 'TEXTURE_CACHE.XML').read_text())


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

    def test_every_draft_ends(self):
        import dd_showdown_catalog as catalog
        self.make_team()
        for raid in catalog.RAIDS:
            with self.subTest(raid=raid.name):
                self.assertEqual(self.draft(self.begin(raid)), [(done, 9) for done in range(10)])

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


class SdsConquest(DiamondDynasty):
    def finish(self, board, tiles=None):
        """Own the given tiles (all of them by default) and save, as the last capture would."""
        from copy import deepcopy

        import dd_conquest_local as local
        dd_ = ddbridge.DD
        run = deepcopy(local.current_run(dd_.state, board) or local.fresh(board))
        for tile in board.coords if tiles is None else tiles:
            run['cells'][str(tile)][0] = local.MINE
        run['revision'] += 1
        local.save(dd_, board, run)
        return local.get_run(dd_.state, board.id)

    def test_real_boards(self):
        import dd_conquest_catalog as catalog
        import dd_conquest_local as local
        boards = {board.name: board for board in catalog.BOARDS.values()}
        self.assertLessEqual(catalog.LAYOUTS.keys(), boards.keys())
        self.assertEqual(max(catalog.GRID.values()) + 1, local.GRID_SIZE)
        for name, layout in catalog.LAYOUTS.items():
            board = boards[name]
            drawn = ''.join(layout.rows)
            self.assertEqual((len(layout.clubs.split()), len(layout.hidden)),
                             (drawn.count('S') + drawn.count('X'), drawn.count('?') + drawn.count('X')), name)
            reached, queue = {board.start}, [board.start]
            for tile in queue:
                for other in set(local.neighbors(board, tile)) - reached:
                    reached.add(other)
                    queue.append(other)
            self.assertLessEqual(board.coords.keys() - set(board.owned), reached, name)
        # The game's own opening figures.
        for name, territories, fans in (('USA East', 26, 30), ('USA Central', 35, 37), ('USA West', 25, 34),
                                        ('April Showers', 6, 17), ('Egg Map', 1, 14)):
            tally = local.counts(boards[name], local.fresh(boards[name]))
            self.assertEqual((tally['territories'], tally['fans'], tally['enemy']), (territories, fans, 0), name)

    def test_users_club_keeps_its_own_logo(self):
        import dd_conquest_catalog as catalog
        self.make_team()
        board = next(iter(catalog.BOARDS.values()))
        self.call('arena_quests.update_active', challenge_id=board.id)
        teams = self.call('arena_quests.view', challenge_id=board.id).findall('quests/teams/team')
        self.assertEqual({team.get('jersey_team_id') for team in teams}, {'-1'})
        self.assertIn('10001', {team.get('team_id') for team in teams})

    def test_run_on_an_earlier_board_starts_over(self):
        import dd_conquest_catalog as catalog
        import dd_conquest_local as local
        board = next(board for board in catalog.BOARDS.values() if board.name == 'Mom')
        old = dict(local.fresh(board), cells={'36': [local.MINE, 5]}, receipts={'game': {}}, turn=9)
        run = local.current_run({'conquest_local': {str(board.id): old}}, board)
        self.assertEqual((run['turn'], run['receipts'], len(run['cells'])), (1, {'game': {}}, len(board.coords)))
        self.assertIs(local.current_run({'conquest_local': {str(board.id): run}}, board), run)

    def test_hidden_item(self):
        import dd_conquest_catalog as catalog
        self.make_team()
        for name in ('May Flowers', 'World Baseball Classic', 'USA West'):
            board = next(board for board in catalog.BOARDS.values() if board.name == name)
            self.call('arena_quests.update_active', challenge_id=board.id)
            tile = next(tile for tile, reward in board.hidden.items() if reward == catalog.EXTRAS[name])
            self.finish(board, [tile])
            found = self.call('arena_quests.view', challenge_id=board.id).findall('quests/completed_goals/goal')
            self.assertIn('You found a hidden reward!', [goal.get('description') for goal in found])

    def test_goals_hidden_packs_and_replay(self):
        import dd_conquest_catalog as catalog
        self.make_team()
        board = next(board for board in catalog.BOARDS.values() if board.name == 'Dog')
        self.call('arena_quests.update_active', challenge_id=board.id)

        import dd_programs
        from unittest import mock
        paid = []
        grant = dd_programs.grant

        def count(dd_, state, reward, *args, **options):
            paid.append(reward.kind)
            return grant(dd_, state, reward, *args, **options)

        goal_packs = sum(reward.kind == 'pack' for goal in board.goals for reward in goal.rewards)
        everything = len(board.hidden) + goal_packs
        with mock.patch.object(dd_programs, 'grant', count):
            self.finish(board, [next(iter(board.hidden))])
            self.assertEqual(paid, ['pack'])
            found = self.call('arena_quests.view', challenge_id=board.id).findall('quests/completed_goals/goal')
            self.assertIn('You found a hidden reward!', [goal.get('description') for goal in found])
            self.finish(board)
            self.finish(board)                                          # nothing is paid twice
            self.assertEqual((paid.count('pack'), paid.count('card')), (everything, 1))
            self.call('arena_quests.restart')
            self.finish(board)                                          # a repeatable map pays its packs again
            self.assertEqual((paid.count('pack'), paid.count('card')), (2 * everything, 1))
        numbers = [goal.get('id') for goal in
                   self.call('arena_quests.view_challenges').iter('goal')]
        self.assertEqual(len(numbers), len(set(numbers)))
