"""The Diamond Dynasty hub: the Play, Build, Collect and Progress tabs, the stats pages, the game history and a card's
"Where to Get". The fields sent are the ones the menus read (FRONTEND.NSW and FRONTEND.LANG_EN); the hub's own request,
arena.enter, holds every tab at once (main+0x8fb708)."""
from datetime import datetime
import time

import dd_daily
import dd_economy as economy
import dd_growth
import dd_programs
import dd_rewards

ROUTES = {'arena_play.single_player_progress', 'arena_player_update.view', 'program.overview',
          'program.recently_progressed', 'program.stats_standings', 'program.stat_dashboard', 'arena_player.view_stats',
          'arena_team_stats.view', 'mlb_game.view', 'mlb_game.view_details'}
# The Play tab's own order; Recently Played goes by these names. The fifth one has no rings there.
MODES = ('Diamond Quest', 'Mini Seasons', 'Conquest', 'Showdown')
VS_CPU = 'Play VS CPU'
GROUP_NAMES = {dd_programs.THEMED: 'Assorted Programs', dd_programs.PLAYER: 'Player Programs',
               dd_programs.SPOTLIGHT: 'Spotlight Programs', dd_programs.LEGACY: 'My Legacy',
               dd_programs.MULTIPLAYER: 'Multiplayer Program'}
RECENT_PROGRAMS = 10
SEASON = 2026


# ---- When each mode and program last moved, for Recently Played and Recently Progressed
def parts(state):
    """What the save holds of each mode and program, by '<kind>:<id>'."""
    import dd_mini
    import dd_progression
    import dd_quest
    yield f'{VS_CPU}:0', state.get('cpu_receipts')
    yield f'Mini Seasons:{dd_mini.CLASSIC.id}', state.get('mini_season')
    for kind, key in (('Mini Seasons', 'mini_seasons'), ('Conquest', 'conquest_local'), ('Showdown', 'showdowns')):
        for identifier, run in state.get(key, {}).items():
            yield f'{kind}:{identifier}', run
    run = state.get('diamond_quest')
    if run:
        yield f"Diamond Quest:{run.get('challenge_id', dd_quest.QUEST_ID)}", run
    for identifier, saved in state.get('dd_programs', {}).items():
        yield f'program:{identifier}', saved.get('points')
    progress = state.get('progression', {})
    yield f'program:{dd_progression.XP_PATH}', progress.get('xp')


RECENT, RECENT_RANK = 10, 80                # the Home tab's Recently Earned: "earned cards that are 80 OVR or greater"


def stamp(dd, before, after):
    before = before or {}
    old = dict(parts(before))
    moved = [key for key, value in parts(after) if value and value is not old.get(key) and value != old.get(key)]
    if moved:
        after = dict(after, touched={**after.get('touched', {}), **dict.fromkeys(moved, int(time.time()))})
    had, has = before.get('owned_items', {}), after.get('owned_items', {})
    earned = [item for item, count in has.items() if count > had.get(item, 0)
              and int(item) in dd.cards and dd.cards[int(item)].rank >= RECENT_RANK] if has is not had else []
    if earned:
        earned.reverse()
        kept = [item for item in after.get('recently_earned', ()) if item not in earned]
        after = dict(after, recently_earned=(earned + kept)[:RECENT])
    return after


def modes(dd):
    """(mode, id, name, percent) of every quest, season, map and Showdown."""
    import dd_conquest
    import dd_mini
    import dd_quest
    import dd_showdown
    state = dd.state
    runs = {int(identifier): run for identifier, run in state.get('diamond_quest_parked', {}).items()}
    if state.get('diamond_quest'):
        runs[state['diamond_quest'].get('challenge_id', dd_quest.QUEST_ID)] = state['diamond_quest']
    for quest in dd_quest.QUESTS.values():
        run = runs.get(quest.id, {})
        beaten = len(run.get('stadiums_defeated', ()))
        yield 'Diamond Quest', quest.id, quest.name, (100 if run.get('status') == 'finished' else
                                                      100 * beaten // max(1, quest.stadium_count))
    for season in dd_mini.SEASONS.values():
        yield 'Mini Seasons', season.id, season.name, dd_mini.percent(dd_mini.get_run(state, season.id) or {}, season)
    for board in dd_conquest.BOARDS.values():
        run = dd_conquest.current_run(state, board) or dd_conquest.fresh(board)
        yield ('Conquest', board.id, board.name,
               100 * dd_conquest.counts(board, run)['territories'] // len(run['cells']))
    for raid in dd_showdown.BY_ID.values():
        run = dd_showdown.run_for(state, raid) or {}
        yield 'Showdown', raid.id, raid.name, 100 * len(run.get('results', ())) // len(raid.battles)
    yield VS_CPU, 0, VS_CPU, 0


def single_player(dd, node, parent):
    """[SINGLE_PLAYER.mode[tab].data[0..2]]: the three latest of each mode. Rows with a time are Recently Played, where
    the title puts the lowest number first (main+0xb07340): it's how long ago that was, in seconds."""
    touched, now = dd.state.get('touched', {}), int(time.time())
    rows = list(modes(dd))
    for mode in MODES if f'{VS_CPU}:0' not in touched else (*MODES, VS_CPU):
        holder = node(parent, 'mode', name=mode)
        mine = sorted((row for row in rows if row[0] == mode), key=lambda row: -touched.get(f'{mode}:{row[1]}', 0))
        for _, identifier, name, percent in mine[:3]:
            last = touched.get(f'{mode}:{identifier}')
            node(holder, 'data', id=identifier, name=name, mode_name=mode, percent_complete=percent,
                 updated=max(1, now - last) if last else 0)


# ---- The Progress tab
def all_programs(dd):
    """(id, name, group, levels, value) of every program, the XP path included."""
    import dd_affinity
    import dd_progression
    yield (dd_progression.XP_PATH, dd_progression.NAME, dd_programs.THEMED, dd_progression.LEVELS,
           dd_progression.current(dd.state).get('xp', 0))
    for program in (*dd_programs.PROGRAMS.values(), *dd_affinity.PROGRAMS):
        yield (program.id, program.name, program.group, program.levels,
               dd_programs.saved_program(dd.state, program).get('points', 0))


def percent(levels, value):
    return 100 * min(value, levels[-1][0]) // levels[-1][0]


def emit(dd, node, parent, identifier):
    import dd_affinity
    import dd_progression
    if identifier == dd_progression.XP_PATH:
        return dd_progression.program(dd, node, parent, dd_progression.current(dd.state), tiers=False)
    program = dd_programs.PROGRAMS.get(identifier) or next(row for row in dd_affinity.PROGRAMS if row.id == identifier)
    return dd_programs.emit_program(dd, node, parent, program)


def recently_progressed(dd, node, parent):
    touched = dd.state.get('touched', {})
    rows = sorted(((touched.get(f'program:{identifier}', 0), percent(levels, value), identifier)
                   for identifier, _, _, levels, value in all_programs(dd) if value), reverse=True)
    holder = node(parent, 'programs', has_new_programs=0)
    for _, _, identifier in rows[:RECENT_PROGRAMS]:
        emit(dd, node, holder, identifier)


def reward_cards(dd, levels):
    """A program's reward cards, the last one first."""
    for _, rewards in reversed(levels):
        for reward in rewards:
            if reward.kind in ('card', 'catalogue'):
                yield dd_rewards.resolve(dd, reward.value) if reward.kind == 'card' else reward.value


def overview(dd, node, parent):
    """The four tiles of Programs Overview (XP Inning Path, Assorted Programs, Team Affinity, Multiplayer), each with the
    cards of its programs (main+0xb09eb0 stashes them as CARD_<tile>_<n>)."""
    import dd_affinity
    import dd_progression
    multiplayer = dd_programs.PROGRAMS[dd_programs.FOREVER]
    assorted = [program for program in dd_programs.PROGRAMS.values() if program.group == dd_programs.THEMED]
    tiles = ((dd_progression.XP_PATH, dd_progression.NAME, [dd_progression.LEVELS]),
             (dd_programs.THEMED, 'Assorted Programs', [program.levels for program in assorted]),
             (dd_affinity.AFFINITY, 'Team Affinity', [program.levels for program in dd_affinity.PROGRAMS]),
             (multiplayer.id, multiplayer.name, [multiplayer.levels]))
    holder = node(parent, 'programs')
    for identifier, name, groups in tiles:
        tile = node(holder, 'program', id=identifier, name=name)
        shown = []
        queues = [reward_cards(dd, levels) for levels in groups]
        while queues and len(shown) < 5:
            for queue in list(queues):
                item = next((item for item in queue if item not in shown), None)
                if item is None:
                    queues.remove(queue)
                elif len(shown) < 5:
                    shown.append(item)
        for item in shown:
            economy.profile_item(node, tile, economy.item_fields(dd, item), 1, False)


def standings(dd, node, parent):
    """My Legacy and the programs nearest to their next reward."""
    legacy = [percent(levels, value) for _, _, group, levels, value in all_programs(dd) if group == dd_programs.LEGACY]
    node(parent, 'my_legacy', completion_percentage=sum(legacy) // max(1, len(legacy)))
    near = []
    for identifier, name, _, levels, value in all_programs(dd):
        level = next((row for row in levels if row[0] > value), None)
        if value and level:
            near.append((level[0] - value, identifier, name, percent(levels, value), level[1]))
    holder = node(parent, 'programs')
    for left, identifier, name, done, rewards in sorted(near, key=lambda row: (-row[3], row[0]))[:5]:
        row = node(holder, 'program', id=identifier, name=name, completion_percentage=done, tickets_to_next_reward=left)
        dd_programs.tile_reward(dd, node, node(row, 'rewards'), 'next_reward', rewards)


# ---- Games: every finished game's receipt, whichever mode kept it
def receipts(state):
    played = [('Play vs. CPU', state.get('cpu_receipts', {})),
              *(('Conquest', run['receipts']) for run in state.get('conquest_local', {}).values()),
              *(('Mini Seasons', (run or {}).get('receipts', {}))
                for run in (state.get('mini_season'), *state.get('mini_seasons', {}).values())),
              ('Diamond Quest', state.get('diamond_quest_receipts', {}))]
    pitchers = state.get('decisions', {})
    for mode, rows in played:
        for uuid, row in rows.items():
            yield dict(row, uuid=uuid, mode=mode, pitchers=pitchers.get(uuid, ' '))


def date(row):
    moment = when(row.get('created_at'))
    return datetime.fromtimestamp(moment).strftime('%m/%d/%Y') if moment else ' '


def when(created_at):
    """A receipt's time in seconds, 0 without one."""
    return int(created_at) if str(created_at).isdigit() else 0


def games(state, team_id):
    """The games with a score, the latest first: (receipt, the user's side, won)."""
    rows = []
    for row in receipts(state):
        if not {'totals', 'teams'} <= row.keys():
            continue
        side = next((side for side in ('home', 'away') if row['teams'][side].get('id') == team_id), None)
        if side is None:
            continue
        rows.append((row, side, dd_growth.winner(row, side) == side))
    return sorted(rows, key=lambda entry: -when(entry[0].get('created_at')))


def career(state):
    """Every card's stats added up."""
    total = {}
    for row in state.get('card_growth', {}).values():
        for key, value in row.get('stats', {}).items():
            total[key] = total.get(key, 0) + value
    return total


def years(dd, node, parent, team_id):
    """My Profile's Online Stats (universal_profile.view), a row a year with their total last. The only games there are
    here are Diamond Dynasty's, all of one season."""
    played = games(dd.state, team_id)
    if not played:
        return
    values = dd_growth.stat_list(career(dd.state))
    wins = sum(won for _, _, won in played)
    row = dict(wins=wins, loses=len(played) - wins, hr=values[137], stolen_bases=values[176],
               batting_average=values[181], era=values[84], whip=values[91], k_per_9=values[96],
               runs_per_game=f"{sum(row['totals'][side]['runs'] for row, side, _ in played) / len(played):.1f}")
    holder = node(parent, 'player_history')
    for year in (SEASON, 0):
        node(holder, 'year', year=year, **row)


def dashboard(dd, node, parent, team_id):
    """The Stats & Standings Dashboard. What only exists online (Co-Op, ranked) says so by has_stats="0"."""
    import dd_collections
    state = dd.state
    dd_daily.month(dd, node, parent)
    programs = list(all_programs(dd))
    earned = sum(threshold <= value for _, _, _, levels, value in programs for threshold, _ in levels)
    available = sum(len(levels) for _, _, _, levels, _ in programs)
    finished = sum(value >= levels[-1][0] for _, _, _, levels, value in programs)
    node(parent, 'programs', rewards_earned=earned, rewards_available=available,
         percent_complete=100 * finished // len(programs))
    owned = len([item for item in dd.owned(state) if item in dd.cards])
    done = sum(dd_collections.complete(dd, state, entry) for entry in dd_collections.COLLECTIONS.values())
    node(parent, 'collections', owned_cards=owned, total_cards=len(dd.cards),
         percent_complete=100 * done // len(dd_collections.COLLECTIONS))
    record = {}
    for row, _, won in games(state, team_id):
        wins, losses = record.get(row['mode'], (0, 0))
        record[row['mode']] = (wins + won, losses + (not won))
    stats = dd_growth.stat_list(career(state))
    for tag in ('game_history', 'lifetime_stats'):
        holder = node(parent, tag)
        for mode, (wins, losses) in sorted(record.items(), key=lambda entry: -sum(entry[1])):
            node(holder, 'mode', name=mode, wins=wins, losses=losses, era=stats[84], obp=stats[193], has_stats=1)
    node(parent, 'online_stats')
    for tag in ('coop_season', 'current_season'):
        node(parent, tag, name='', avg=0, obp=0, online_rating=0, has_stats=0)


# ---- The stats pages: (field, heading, number in the title's stat list, higher is better)
HITTING = (('g', 'G', 114), ('ab', 'AB', 97), ('r', 'R', 105), ('h', 'H', 102), ('hr', 'HR', 137), ('rbi', 'RBI', 106),
           ('bb', 'BB', 159), ('so', 'SO', 107), ('sb', 'SB', 176), ('avg', 'AVG', 181), ('obp', 'OBP', 193),
           ('slg', 'SLG', 192), ('ops', 'OPS', 194))
PITCHING = (('g', 'G', 22), ('w', 'W', 30), ('l', 'L', 33), ('sv', 'SV', 43), ('ip', 'IP', 19), ('h', 'H', 4),
            ('er', 'ER', 9), ('bb', 'BB', 62), ('k', 'SO', 12), ('era', 'ERA', 84), ('whip', 'WHIP', 91),
            ('k9', 'K/9', 96), ('k_bb', 'K/BB', 219))
LOW_IS_BEST = {'era', 'whip'}
PAGE_ROWS = 25


def amount(text):
    try:
        return float(text)
    except ValueError:
        return None


def table(node, parent, columns, rows, params, *, ascending, mine):
    """leaderboard_columns, my_stats and a page of the leaderboard, as both stats pages take them."""
    column = str(params.get('sort_column') or '')
    if column not in {field for field, _, _ in columns}:
        column = 'era' if ('era', 'ERA', 84) in columns else 'ops'
    down = column not in LOW_IS_BEST if ascending is None else not ascending
    # What there is no number for (an ERA without an inning) goes last either way.
    rows = sorted(rows, key=lambda row: ((value := amount(row[column])) is None, -(value or 0) if down else value or 0))
    pages = max(1, -(-len(rows) // PAGE_ROWS))
    page = min(pages, max(1, int(params.get('page') or 1)))
    headings = node(parent, 'leaderboard_columns')
    for field, heading, _ in columns:
        node(headings, 'column', name=field, display_name=heading)
    node(parent, 'my_stats', **mine)
    board = node(parent, 'leaderboard', page=page, total_pages=pages, total=len(rows))
    for place, row in enumerate(rows[(page - 1) * PAGE_ROWS:page * PAGE_ROWS], (page - 1) * PAGE_ROWS + 1):
        node(board, 'player', **{**row, 'rank': place})


def flag(value):
    return str(value).casefold() in ('1', 'true')


def player_stats(dd, node, response, params):
    """dd_Statistics: the cards that have played, one position group at a time (0 is the pitchers)."""
    position = int(params.get('position') or 0)
    online = 'is_cpu' in params and not flag(params['is_cpu'])
    columns = HITTING if position else PITCHING
    rows, total = [], {}
    for item, saved in () if online else dd.state.get('card_growth', {}).items():
        card, stats = dd.cards.get(int(item)), saved.get('stats')
        if card is None or not stats or (card.position == 0) != (position == 0):
            continue
        if position and position < 10 and card.position != position:
            continue
        values = dd_growth.stat_list(stats)
        fields = dd.grown(card).fields()
        rows.append({**fields, 'pos': fields['display_position'], 'mlb_team_id': fields['team_id'],
                     **{field: values[number] for field, _, number in columns}})
        for key, value in stats.items():
            total[key] = total.get(key, 0) + value
    values = dd_growth.stat_list(total)
    table(node, response, columns, rows, params, ascending=flag(params['sort_order']) if 'sort_order' in params else None,
          mine=dict({field: values[number] for field, _, number in columns}, has_stats=int(bool(rows))))


FIELDING = 'fielding_pct_bamuce'            # named for its hash, 0x9277716c, all that is known of it
TEAM_COLUMNS = (('wins', 'W', 0), ('losses', 'L', 0), ('avg', 'AVG', 181), ('obp', 'OBP', 193), ('slg', 'SLG', 192),
                ('hr', 'HR', 137), ('runs', 'R', 105), ('era', 'ERA', 84), ('whip', 'WHIP', 91), ('k', 'SO', 12))


def team_stats(dd, node, response, params, team_id):
    """dd_Standings: the only team here is the user's own, against the CPU."""
    state = dd.state
    played = games(state, team_id)
    values = dd_growth.stat_list(career(state))
    team = dd.team_attrs()
    row = dict({field: values[number] for field, _, number in TEAM_COLUMNS if number}, wins=sum(won for _, _, won in played),
               losses=sum(not won for _, _, won in played), games=len(played), has_stats=int(bool(played)), rank=1,
               name=dd_growth.club_name(dd), location=team['location'], username=dd_growth.club_name(dd),
               arena_team_id=team_id, tokbavg=values[181], tokbobp=values[193], tokbslugging=values[192],
               pera=values[84], pwhip=values[91], **{FIELDING: values[195]})
    row.update({key: value for key, value in squad_ratings(dd).items() if key in ('ovr', 'con', 'pwr', 'spd', 'def', 'pit')})
    table(node, response, TEAM_COLUMNS, [row] if played else [], params,
          ascending=flag(params['sort_asc']) if 'sort_asc' in params else None, mine=row)


def squad_ratings(dd):
    from dd import ET
    holder = ET.Element('response')
    dd.lineup(holder)
    return dict(holder.find('arena_lineups/stats').attrib)


def history(dd, node, response, params, team_id):
    """ol_GameHistory (mlb_game.view)."""
    played = games(dd.state, team_id)
    pages = max(1, -(-len(played) // PAGE_ROWS))
    page = min(pages, max(1, int(params.get('page') or 1)))
    holder = node(response, 'games', page=page, total_pages=pages)
    for row, side, _ in played[(page - 1) * PAGE_ROWS:page * PAGE_ROWS]:
        game_row(node, holder, row, side)


# The list draws the opponent's logo by a field that is only known by its hash, 0x8358676e; this name has that hash.
OPPONENT_LOGO = 'opponent_team_da0fxu'


def game_row(node, parent, row, side):
    teams, other = row['teams'], 'home' if side == 'away' else 'away'
    fields = dict(id=row['uuid'], uuid=row['uuid'], game_mode='ARENA', mode_name=row['mode'],
                  display_date=date(row),
                  display_pitcher_info=row['pitchers'])
    for place, team in teams.items():
        fields.update({f'{place}_name': team['name'], f'{place}_full_name': f"{team['location']} {team['name']}",
                       f'{place}_player_id': team['owner_id'], f'{place}_mlb_team_id': team['id'],
                       **{f'{place}_{stat}': value for stat, value in row['totals'][place].items()}})
        line = row.get('line_score', {}).get(place, {})
        innings = max(9, *(int(number) for number in line), 0) if line else 9
        first = max(1, innings - 8)             # the box has nine columns
        for column in range(9):
            fields[f'{place}_runs_{column + 1}'] = line.get(str(first + column), '-')
            fields[f'inning_{column + 1}'] = first + column
    return node(parent, 'game', **fields, **{OPPONENT_LOGO: teams[other]['id']})


# ---- Where to Get, on the card page: theshow.com's own list for the card, with the names of what is served here
PLACES = {'THE SHOW PACK': (15, 'The Show Pack'), 'MULTIPLAYER': (9, 'Multiplayer'), 'MISSION': (12, 'Mission'),
          'CONQUEST': (10, 'Conquest'), 'DIAMOND QUEST': (21, 'Diamond Quest'), 'SHOWDOWN': (13, 'Showdown'),
          'EXCHANGE': (7, 'Exchange'), 'FEATURED IN PACK': (14, 'Pack'), 'COLLECTION': (6, 'Collection')}


def sources(dd):
    """{card: [(place, id, name, group, picture)]} of every reward served here; worked out once per card list."""
    kept = dd.__dict__.setdefault('_dd_sources', {})
    if kept.get('cards') is dd.cards:
        return kept['rows']
    import dd_affinity
    import dd_collections
    import dd_conquest
    import dd_exchanges
    import dd_progression
    import dd_quest
    import dd_showdown
    rows = {}

    def add(rewards, place, identifier, name, group='', picture=''):
        for reward in rewards:
            if reward is None or reward.kind not in ('card', 'catalogue'):
                continue
            item = dd_rewards.resolve(dd, reward.value) if reward.kind == 'card' else reward.value
            entry = (place, identifier, name, group, picture)
            if entry not in rows.setdefault(item, []):
                rows[item].append(entry)

    add([reward for _, rewards in dd_progression.LEVELS for reward in rewards], 3, dd_progression.XP_PATH,
        dd_progression.NAME, 'XP Reward Path')
    for program in (*dd_programs.PROGRAMS.values(), *dd_affinity.PROGRAMS):
        group = 'Team Affinity' if program.club is not None else GROUP_NAMES.get(program.group, '')
        rewards = [reward for _, rewards in program.levels for reward in rewards]
        add([*rewards, *(task.reward for task in program.tasks)], 3, program.id, program.name, group)
    for board in dd_conquest.BOARDS.values():
        rewards = [reward for goal in board.goals for reward in goal.rewards]
        add([*rewards, *(reward for found in board.hidden.values() for reward in found)], 10, board.id, board.name, '',
            dd_conquest.COVERS.get(board.id, ''))
    for quest in dd_quest.QUESTS.values():
        add([*quest.epic, *quest.rare], 21, quest.id, quest.name)
    for raid in dd_showdown.BY_ID.values():
        add([battle.prize for battle in raid.battles], 13, raid.id, raid.name, '', raid.cover)
    for rule in dd_exchanges.EXCHANGES.values():
        add([rule.reward], 7, rule.id, rule.name)
    names = {row[0]: row[1] for row in dd_collections.GROUPS}
    for entry in dd_collections.COLLECTIONS.values():
        add([reward for _, rewards in entry.tiers for reward in rewards], 6, entry.id, entry.name,
            names.get(entry.group, ''), entry.art)
    kept.update(cards=dd.cards, rows=rows)
    return rows


def locations(dd, node, parent, card):
    """[DATA_LOCATIONS.location[n]]: `loc` picks the page's own wording; 3 and 6 link to the program and collection."""
    known = sources(dd).get(card.item, [])
    labels = {place: label for place, label in PLACES.values()} | {3: 'Program'}
    rows = [(place, identifier, labels[place], name, group, picture) for place, identifier, name, group, picture in known]
    have = {place for place, *_ in known}
    for text in (card.imported or {'locations': ('THE SHOW PACK',)}).get('locations') or ():
        if text.startswith('PROGRAM (') and 3 not in have:
            rows.append((3, 0, 'Program', text[9:-1], '', ''))
        elif text in PLACES and PLACES[text][0] not in have:
            place, label = PLACES[text]
            rows.append((place, 0, label, label, '', 'PACK_THESHOW' if place == 15 else ''))
    holder = node(parent, 'locations')
    for place, identifier, label, name, group, picture in rows:
        node(holder, 'location', loc=place, id=identifier, label=label, name=name, group=group, p_group=group,
             texture_name=picture)


# ---- Replies
def enter(dd, node, response):
    """arena.enter's part for the Play, Build and Progress tabs."""
    single_player(dd, node, node(response, 'single_player_progress'))
    # Nothing in it, but without it the title makes no list and the Play tab opens with "Suggested Modes".
    node(response, 'multiplayer_progress')
    overview(dd, node, node(response, 'program_overview'))
    recently_progressed(dd, node, node(response, 'program_recently_progressed'))
    standings(dd, node, node(response, 'program_stats_standings'))
    dd_growth.pxp_cards(dd, node, node(response, 'program_pxp'), 10)
    updates(node, node(response, 'player_updates'))


def updates(node, parent):
    """The Build tab's roster updates, Supercharged players and Inside Edge: none without SDS's servers."""
    info = node(parent, 'info', num_supercharged=0, num_boosted=0, num_reduced=0, num_impacted=0,
                roster_updated_date='')
    for name in ('impacteds', 'super_charges', 'inside_edges'):
        node(info, name)


# The pages behind it. The first two read filter_list out of <list> without looking whether there is one, which closes
# the game; then they say "No Results" and "No Data".
UPDATE_PAGES = {'mlb_players.player_changes': 'list', 'arena_matchups.list': 'list',
                'arena_player_augments.view': 'augments'}


def update_page(node, response, route):
    row = node(response, UPDATE_PAGES[route])
    if row.tag == 'list':
        row.attrib.update(page='1', total_pages='1', filter_list='')
        node(row, 'items')


def reply(dd, node, response, route, params, team_id):
    if route == 'arena_play.single_player_progress':
        single_player(dd, node, response)
    elif route == 'arena_player_update.view':
        updates(node, response)
    elif route == 'program.overview':
        overview(dd, node, response)
    elif route == 'program.recently_progressed':
        recently_progressed(dd, node, response)
    elif route == 'program.stats_standings':
        standings(dd, node, response)
    elif route == 'program.stat_dashboard':
        dashboard(dd, node, response, team_id)
    elif route == 'arena_player.view_stats':
        player_stats(dd, node, response, params)
    elif route == 'arena_team_stats.view':
        team_stats(dd, node, response, params, team_id)
    elif route == 'mlb_game.view':
        history(dd, node, response, params, team_id)
    else:
        found = next(((row, side) for row, side, _ in games(dd.state, team_id)
                      if row['uuid'] == str(params.get('game_id') or params.get('id') or params.get('uuid'))), None)
        if found:
            game_row(node, response, *found)
