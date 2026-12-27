"""Storylines: the pages of the Negro Leagues mode and its levels (dd_storylines_catalog.py).

A level is played like a Moment (singles_mission.*): the title asks for its rules, for both teams and for the result.
It locks the user to the one player, goes from one of his plays to the next, and counts only what he does. A finished
level opens the next one, and so does one that is skipped, but the card is for all seven.
"""

import json
import re
import uuid
from dataclasses import replace
from statistics import median

import dd_economy as economy
import dd_moments as moments
import dd_newcomers as newcomers
import dd_rewards
from dd_progression import end_game, mutable_inventory
from dd_storylines_catalog import (
    BEGINNING, CAPTAIN, CAPTAIN_TITLE, GROUP, INTRO_FILM, MISSIONS, SERIES, STORYLINES,
)

OPEN, LOCKED, DONE, SKIPPED = range(4)      # episode_status
INTRO = GROUP * 10                          # the season's film, and OUTRO + a storyline's number is the closing one
OUTRO = 200000
LINES = {line.id: line for line in STORYLINES}
TEAMS = {mission * 10 + side for mission in MISSIONS for side in (1, 2)}
SKILL = '5'                                 # Veteran
BADGES = dict(xp_texture='ICON_XP_256X256', stubs_texture='ICON_STUB_256X256')      # two of the menus' own pictures
# The men that fill the teams up, fifty of each era: surnames that the announcers can say, or else roster numbers from
# NUMBERS on.
NUMBERS = 27800
FIRST_NAMES = ('Walter Clarence Albert Elmer Roscoe Floyd Otis Percy Edgar Chester Homer Virgil Luther Rufus Herman '
               'Alonzo Clyde Vernon Wilbur Leroy').split()
LAST_NAMES = (
    'Adams Alexander Andrews Armstrong Bailey Banks Barnes Bennett Berry Boyd Bradley Brooks Bryant Burke Burton '
    'Butler Caldwell Carter Chapman Coleman Collins Cunningham Curtis Daniels Dawson Douglas Duncan Dunn Edwards '
    'Elliott Ellis Evans Fields Fisher Fleming Fletcher Ford Fowler Franklin Freeman Gardner Gordon Graham Grant '
    'Graves Greene Griffin Hale Hamilton Harper Harris Hawkins Hayes Henderson Hicks Holmes Hudson Hughes Hunter '
    'Jacobs Jenkins Jennings Jordan Kelly Lambert Lane Lawson Lewis Logan Marshall Mason Matthews Mitchell Morgan '
    'Morris Murphy Nelson Newman Norris Palmer Parker Patterson Perkins Perry Phillips Porter Powell Price Reed '
    'Reynolds Richardson Rogers Russell Sanders Shaw Simmons Stewart Tucker Walker Watson').split()


# ---- how far the player is -------------------------------------------------------------------------------------------
def saved(dd):
    return (dd.state or {}).get('storylines', {})


def save(dd, state=None, **changes):
    state = state or (dd.state if dd.state is not None else economy.new_profile())
    dd.save(dict(state, storylines={**state.get('storylines', {}), **changes}))


def status(book, line, number):
    kept = book.get('levels', {})
    own = kept.get(str(line.mission(number)), {}).get('state')
    if own:
        return own
    return OPEN if number == 1 or kept.get(str(line.mission(number - 1)), {}).get('state') else LOCKED


def done(book, line):
    """How many of its levels were won."""
    return sum(status(book, line, number) == DONE for number in range(1, len(line.levels) + 1))


def finished(book, line):
    return done(book, line) == len(line.levels)


def film(line, number):
    return f'{line.film}{line.films.index(number) + 1}' if number in line.films else ''


def unpaid(book, line, number):
    """The reward that a level still has to pay, or None."""
    kept = book.get('levels', {}).get(str(line.mission(number)), {})
    return None if kept.get('paid') else line.prizes[number - 1]


def yes(value):
    return 'true' if value else 'false'


# ---- the pages -------------------------------------------------------------------------------------------------------
def groups(dd, node, response):
    watched = int(bool(saved(dd).get('intro')))
    node(node(response, 'storyline_groups', intro_watched=watched, new_storyline=0), 'storyline_group', id=GROUP,
         new_storyline=0, intro_watched=watched)


def position(dd, line):
    card = person(dd, line.player, line.rank)
    return card.lineup_text(card.position)['display_new_position'] if card else ''


def main_page(dd, node, response):
    book = saved(dd)
    complete = [finished(book, line) for line in STORYLINES]
    page = node(response, 'storylines', id=GROUP, name=SERIES, intro_mission_id=INTRO,
                intro_watched=yes(book.get('intro')), completed_storylines=sum(complete),
                all_storylines_complete=int(book.get('captain', 0)), captain_card_title='NGL_TITLE_CAPTAIN',
                captain_background='NGL_BACKGROUND_CAPTAIN',
                captain_description=f'Complete these Storylines to earn {CAPTAIN_TITLE}.')
    dd_rewards.reward_face(dd, node, page, CAPTAIN, tag='captain_card')
    progress = node(page, 'captain_progress')
    for line in BEGINNING:
        node(progress, 'required_storyline', name=line.title, complete=int(finished(book, line)))
    for line in STORYLINES:
        won = done(book, line)
        row = node(page, 'storyline', id=line.id, name=line.title, name_texture=f'NGL_TITLE_{line.art}',
                   description=line.text, position=position(dd, line), background_texture=f'NGL_BACKGROUND_{line.art}',
                   storyline_image=f'NGL_STORYLINE_{line.art}', is_new_storyline=0,
                   narrative_thumbnail=f'NGL_EPISODE_{line.episodes}_RECAP',
                   accolade_card_rewards=f'NGL_REWARDS_{line.rewards or line.art}',
                   outro_title=line.title, outro_description=line.text,
                   outro_thumbnail=f'NGL_EPISODE_{line.episodes}_RECAP', storyline_video=f'{line.film}4',
                   completed_episodes=won, total_episodes=len(line.levels),
                   storyline_complete=int(won == len(line.levels)), outro_watched=yes(won == len(line.levels)),
                   received_storyline_reward=yes(line.id in book.get('paid', ())),
                   any_episode_skipped=int(any(status(book, line, number) == SKIPPED
                                               for number in range(1, len(line.levels) + 1))))
        for number, level in enumerate(line.levels, 1):
            node(row, 'episode', id=line.mission(number), episode_number=number, name=level.name,
                 description=level.text, episode_status=status(book, line, number),
                 image=f'NGL_EPISODE_{line.episodes}_{number:02}', video=film(line, number),
                 team_a_city=level.club.city, team_a_name=level.club.name,
                 team_b_city=level.rival.city, team_b_name=level.rival.name)
    for line in STORYLINES:
        dd_rewards.reward_face(dd, node, page, line.card, tag='accolade_card')


def films(dd, node, response, params):
    """video_type: 0 the season's film, 1 the one before a level, 2 the storyline_video, which ends a storyline, 3 the
    list and then the storyline_video."""
    if int(params.get('video_type') or 0) == 0:
        node(response, 'storyline_group', intro_mission_id=INTRO, intro_video=INTRO_FILM, storyline_video=INTRO_FILM)
        return
    line = LINES[int(params['storyline_id'])]
    page = node(response, 'storyline', outro_mission_id=OUTRO + line.id, storyline_video=f'{line.film}4',
                storyline_complete=int(finished(saved(dd), line)))
    rows = node(page, 'episode_list')
    for number in line.films:
        node(rows, 'episode', episode_video=film(line, number))
    _, number, _ = MISSIONS.get(int(params.get('episode_id') or 0), (line, 1, None))
    node(page, 'current_episode', episode_number=number, current_episode_video=film(line, number))


def after_level(dd, node, response, params):
    book, line = saved(dd), LINES[int(params['storyline_id'])]
    _, number, level = MISSIONS[int(params['episode_id'])]
    page = node(response, 'storyline_group', captain_background='NGL_BACKGROUND_CAPTAIN',
                storyline_group_title='NGL_TITLE_CAPTAIN')
    dd_rewards.reward_face(dd, node, page, CAPTAIN, tag='captain_card')
    row = node(page, 'storyline', id=line.id, name=line.title, name_texture=f'NGL_TITLE_{line.art}',
               background_texture=f'NGL_BACKGROUND_{line.art}', position=position(dd, line),
               storyline_complete=int(finished(book, line)),
               received_storyline_reward=int(line.id in book.get('paid', ())))
    dd_rewards.reward_face(dd, node, row, line.card, tag='accolade_card')
    current = node(row, 'current_episode', id=line.mission(number), name=level.name, episode_number=number, **BADGES)
    if (prize := line.prizes[number - 1]).kind not in ('xp', 'stubs'):
        dd_rewards.reward_face(dd, node, current, prize, tag='episode_item_reward')
    if number < len(line.levels):
        node(row, 'next_episode', id=line.mission(number + 1), name=line.levels[number].name,
             episode_number=number + 1, image=f'NGL_EPISODE_{line.episodes}_{number + 1:02}')


def complete(dd, node, response, line):
    """The card of a finished storyline, and the captain's with the last of the four that the season began with."""
    book, state = saved(dd), dd.state
    paid, captain = book.get('paid', []), book.get('captain', 0)
    crowned = False
    if finished(book, line) and line.id not in paid:
        state = mutable_inventory(dict(state))
        dd_rewards.grant(dd, state, line.card, source='Storylines')
        paid = [*paid, line.id]
        crowned = not captain and all(other.id in paid for other in BEGINNING)
        if crowned:
            dd_rewards.grant(dd, state, CAPTAIN, source='Storylines')
        save(dd, state, paid=paid, captain=int(captain or crowned))
    node(response, 'storyline', id=line.id, storyline_group_complete=yes(crowned))


# ---- the levels ------------------------------------------------------------------------------------------------------
def length(level):
    """Innings count from the one it begins in. One is enough to see whether a ball was caught, a win takes a game."""
    if 'WIN' in dict(level.wins):
        return dict(Type='game', Value=1)
    return dict(Type='innings', Value=1 if level.role == 'field' else
                dict(level.wins).get('IP', 2) if level.role == 'pitch' else 9)


def on_base(line, level):
    """{base: whose place in the order it is}: the last three, the one who batted last on the lowest base. Where he
    steals he is there himself, and the next one bats."""
    return {base: 0 if name == line.player else 8 - back for back, (base, name) in enumerate(level.runners.items())}


def options(mission, line, level):
    data = json.loads(moments.options(mission * 10 + 1, situation_id=mission))
    game = data['OptionsList'][0]
    game['GameplaySetupData'].update(HittingDifficulty=SKILL, PitchingDifficulty=SKILL, Stadium=str(level.park),
                                     Time='2000' if level.night else '1300')
    game['OpponentTeamData'] = dict(TeamType='custom_team', TeamId=mission * 10 + 2)
    # He is the first in his order, or his club's first starter.
    game['UsersTeamData'].update(isPlayerLock=True, isBaserunningOn=level.role == 'run',
                                 isFieldingOn=level.role == 'field', Player=0, PlayerLocation=int(level.pitches))
    game['StartingSituationData'].update(
        userCurrentBatter=int(level.role == 'run'),
        **{('firstBase', 'secondBase', 'thirdBase')[base - 1]: place for base, place in on_base(line, level).items()})
    game['DurationData'] = length(level)
    return moments.title_json(data)


def mission(dd, node, parent, number, line, level, order):
    """A level's rules. The page after it takes the reward from what they were before the game."""
    mode = 'pitching' if level.role == 'pitch' else 'batting'
    prize = unpaid(saved(dd), line, order)
    kind, value = (prize.kind, prize.value) if prize else ('', 0)
    goods = kind not in ('xp', 'stubs', '')
    row = node(
        parent, 'SinglesMission', Id=number, GroupId=GROUP, SetsId=line.id, Name=level.name, Description=level.text,
        Large_Texture=f'NGL_BACKGROUND_{line.art}', Order=order, StartDate=0, EndDate=0, Timed='false', TimeText='',
        Repeatable='true', NumGames=1, NumRepeats=0, RewardsXp=value * (kind == 'xp'),
        RewardsStubs=value * (kind == 'stubs'), RewardsTix=0, RewardsItem=value * goods, RewardsItemQty=int(goods),
        RewardsItemNoSell=yes(goods), BuyInCostStubs=0, BuyInCostTix=0, ShowBeforeStart='false',
        UnlockCriteriaInitialState=moments.AVAILABLE, UnlockCriteriaType=0, UnlockCriteriaDesc='',
        UnlockCriteriaDetail='{}', WinningCriteriaType=0, WinningCriteriaDetail=moments.goals(mode, level.wins),
        LosingCriteriaType=0, LosingCriteriaDetail=moments.goals(mode, level.limits, losing=True),
        PerGameOptions=options(number, line, level), UserAbbreviation=level.club.abbreviation,
        OppAbbreviation=level.rival.abbreviation, UserJerseyTeamId=level.club.team, OppJerseyTeamId=level.rival.team,
        # The scoreboard takes the clubs from these two, and a missing one closes the title (main+0x8e2118).
        UserLogoIds=level.club.logo, OppLogoIds=level.rival.logo,
        SpecialTeamType=2)          # the title's old-time umpires and equipment, and its page after the level
    if goods:
        dd_rewards.reward_face(dd, node, row, prize)


def missions(dd, node, response, chosen):
    for line in STORYLINES:
        rows = [(line.mission(number), level, number) for number, level in enumerate(line.levels, 1)
                if line.mission(number) in chosen]
        if rows:
            parent = node(response, 'SinglesMissionSet', set_id=line.id)
            for number, level, order in rows:
                mission(dd, node, parent, number, line, level, order)


def situations(node, response, chosen):
    for number in chosen:
        _, _, level = MISSIONS[number]
        node(response, 'Situation', id=number, data=moments.title_json(dict(
            version=1, name=level.name, inning=level.inning, inningIsTop=level.top, scoreCPU=level.score[1],
            scoreUser=level.score[0], userIsHome=not level.road, balls=0, strikes=0, outs=level.outs,
            runnerOnFirst=1 in level.runners, runnerOnSecond=2 in level.runners, runnerOnThird=3 in level.runners)))


def progress(dd, node, response, chosen):
    parent = node(response, 'SinglesMissionProgress')
    for number in chosen:
        kept = saved(dd).get('levels', {}).get(str(number), {})
        won = kept.get('state') == DONE
        node(parent, 'Mission', mission_id=number, state=moments.COMPLETE if won else moments.AVAILABLE,
             games_completed=0, attempts=kept.get('attempts', 0),          # see moments.result
             data=moments.title_json(kept.get('data', moments.EMPTY_RESULT)))


def settle(dd, params):
    number, outcome = int(params['mission_id']), params.get('game_state')
    game = str(uuid.UUID(str(params.get('game_uuid', ''))))
    if outcome not in ('FINISHED', 'QUIT', 'QUIT_ON'):
        raise economy.DDRequestError('Invalid Storylines result.')
    data = moments.totals(params)
    book, (line, order, level) = saved(dd), MISSIONS[number]
    kept = book.get('levels', {}).get(str(number), {})
    if kept.get('game') != game:            # the title sends a result again when it had no answer
        won = outcome == 'FINISHED' and moments.reached(data, level.wins)
        state = dict(dd.state if dd.state is not None else economy.new_profile())
        prize = unpaid(book, line, order) if won else None
        if prize:
            dd_rewards.grant(dd, mutable_inventory(state), prize, source='Storylines')
        kept = dict(state=DONE if won else kept.get('state', OPEN), attempts=kept.get('attempts', 0) + 1, data=data,
                    game=game, won=won, paid=kept.get('paid', False) or won)
        save(dd, state, pending=None, levels={**book.get('levels', {}), str(number): kept})
    return kept


def skip(dd, number):
    levels = saved(dd).get('levels', {})
    kept = levels.get(str(number), {})
    if kept.get('state') != DONE:
        save(dd, levels={**levels, str(number): dict(kept, state=SKIPPED)})


# ---- the two teams ---------------------------------------------------------------------------------------------------
def person(dd, name, rank=0):
    """A man's card: the one of the Negro Leagues with this rank, else the lowest of his. Without the card list his
    line in the roster, or None."""
    key = dd_rewards.normalized(name)
    cards = dd_rewards.card_index(dd).get(key, ())
    own = [card for card in cards if card.imported['series'] == SERIES] or cards
    return (next((card for card in own if card.rank == rank), None)
            or min(own, key=lambda card: (card.rank, card.item), default=None)
            or next(iter(dd.reward_roster.get(key, ())), None))


def league(dd):
    """Everybody with a card of the Negro Leagues, the best first."""
    if not hasattr(dd, '_storylines_league'):
        names = {dd_rewards.normalized(card.imported['name']) for card in dd.cards.values()
                 if card.imported and card.imported['series'] == SERIES}
        dd._storylines_league = sorted((person(dd, name) for name in names), key=lambda card: (-card.rank, card.item))
    return dd._storylines_league


def extras(dd, majors):
    """Fifty men without a card, for the places that the known ones leave open: three for each position, ten starters
    and sixteen relievers. They are made as the people of the card list are that the roster doesn't have."""
    made = dd.__dict__.setdefault('_storylines_extras', {})
    if majors not in made:
        from dd import POSITIONS
        built = [card for card in dd.local_cards.values()
                 if newcomers.flags(card) & (newcomers.BUILT_FACE | newcomers.WOMAN) == newcomers.BUILT_FACE]
        usual = 40 if majors else median([newcomers.skin(card) for card in league(dd)] or [200])
        taken = {card.player_id for cards in (dd.cards.values(), *dd.reward_roster.values()) for card in cards}
        voices = newcomers.announced(dd.romfs)[1]
        made[majors] = []
        for index, job in enumerate([*POSITIONS[1:9] * 3, *['SP'] * 10, *['RP'] * 16]):
            place = index + 50 * majors
            feet, inches = divmod(69 + index % 6, 12)
            record = dict(display_position=job, bat_hand='RRL'[index % 3], throw_hand='R', height=f"{feet}'{inches}\"",
                          weight=f'{170 + index * 7 % 30} lbs', age=22 + index % 11, jersey_number=2 + index)
            number = next((number for number in voices.get(LAST_NAMES[place].lower(), ()) if number not in taken),
                          NUMBERS + place)
            donors = [card for card in built if card.lineup_text(card.position)['display_new_position'] == job]
            made[majors].append(newcomers.newcomer(record, number, 511,
                                                   newcomers.lookalike(record, place, donors, (-1, usual)),
                                                   (FIRST_NAMES[place % 20], LAST_NAMES[place])))
    return made[majors]


def crew(dd, names, taken):
    """[(card, where he has to play or None)] of a list as in Club.players, without those who are taken."""
    from dd import POSITIONS
    found = []
    for name, _, place in (entry.partition(':') for entry in names.split(', ') if entry):
        card = person(dd, name)
        if place == 'P' and card and card.position:     # Babe Ruth, as he was in Boston
            card = min((line for line in dd.reward_roster[dd_rewards.normalized(name)] if not line.position),
                       key=lambda line: line.rank, default=None)
        if card and card.player_id not in taken:
            taken.add(card.player_id)
            found.append((card, POSITIONS.index(place) if place else None))
    return found


def nine(side, sources, taken):
    """`side`, {place: card}, 0 for the pitcher and 9 for the designated hitter, filled up. `sources`: (cards, by their
    second positions), the best first. Nobody plays for both sides."""
    for cards, second in sources:
        for place in range(10):
            if place not in side:
                fits = lambda card: (place not in (0, 9) and card.secondary(place) if second else
                                     card.starter if place == 0 else
                                     card.position > 0 if place == 9 else card.position == place)
                card = next((card for card in cards if card.player_id not in taken and fits(card)), None)
                if card:
                    side[place] = card
                    taken.add(card.player_id)
    return side


def squad(side, spare, taken, first, last):
    """A side as a team takes it. `first`: who opens the order, `last`: {place in the order: who bats there}."""
    def fill(count, fits):
        found = [card for card in spare if card.player_id not in taken and fits(card)][:count]
        taken.update(card.player_id for card in found)
        return found

    order = sorted((place for place in side if place and place not in last.values()),
                   key=lambda place: (place != first, -side[place].rank))
    for index, place in sorted(last.items()):
        order.insert(index, place)
    bench, starters = fill(4, lambda card: card.position > 0), [side[0], *fill(4, lambda card: card.starter)]
    relief = fill(8, lambda card: card.position == 0 and not card.starter)
    cards = {card.item: card for card in (*side.values(), *bench, *starters, *relief)}
    return cards, dict(lineup=[[side[place].item, place] for place in order], bench=[card.item for card in bench],
                       starters=[card.item for card in starters], relief=[card.item for card in relief])


def single_pitch(card, name):
    """The card with one of its pitches left."""
    from dd import PITCH_TYPES
    row = bytearray(card.attributes)
    if PITCH_TYPES[name] in row[72:]:
        slot = row[72:].index(PITCH_TYPES[name])
        for start in range(48, 78, 6):      # control, speed, movement, how often, which
            row[start:start + 6] = bytes([row[start + slot]]).ljust(6, b'\xff' if start == 72 else b'\0')
        row[66] = 100
    return replace(card, attributes=bytes(row))


def teams(dd, line, level):
    """(cards, squad) of the player's club and of the other one."""
    spare = [extras(dd, club.majors) for club in (level.club, level.rival)]
    spot = 0 if level.role == 'pitch' else level.spot
    star = person(dd, line.player, line.rank)
    if star is None:                # neither a card nor a line in the roster: one of the others under his name
        place = 2 if spot is None else spot
        star = next(card for card in spare[0] if (card.starter if place == 0 else place in (card.position, 9)))
        first, _, last = line.player.rpartition(' ')
        star = replace(star, first=first, last=last)
    if level.pitch:
        star = single_pitch(star, level.pitch)
    spot = star.position if spot is None else spot

    # Those that the level needs, then who else played for the clubs. Nobody is on both sides.
    taken = {star.player_id}
    beside = crew(dd, ', '.join(filter(None, (*level.runners.values(), level.beside))), taken)
    against = crew(dd, level.against, taken)
    beside += crew(dd, level.club.players, taken)
    others = against + crew(dd, level.rival.players, taken)
    pool = [card for card in league(dd) if card.player_id not in taken]
    taken, sides = {star.player_id}, []
    for side, men, club, rest in (({spot: star}, beside, level.club, spare[0]), ({}, others, level.rival, spare[1])):
        for card, place in men:
            if place is not None and side.setdefault(place, card) is card:
                taken.add(card.player_id)
        men = [card for card, _ in men]
        sides.append(nine(side, ((men, False), (men, True), *(() if club.majors else ((pool, False), (pool, True))),
                                 (rest, False)), taken))

    # His runners bat last, and the first of the others is who the level names. Their fastest man is on base for him.
    own, other = ({card.player_id: place for place, card in side.items()} for side in sides)
    last = {8 - back: own.get(getattr(person(dd, name.partition(':')[0]), 'player_id', None))
            for back, name in enumerate(level.runners.values()) if name and name != line.player}
    lead, quick = next((other.get(card.player_id) for card, _ in against if card.position), None), {}
    if level.role == 'field' and level.runners:
        quick = {8: max((place for place in sides[1] if place and place != lead),
                        key=lambda place: sides[1][place].attributes[15])}
    return (squad(sides[0], spare[0], taken, spot, {index: place for index, place in last.items() if place}),
            squad(sides[1], spare[1], taken, lead, quick))


def view_team(dd, response, number, own):
    line, _, level = MISSIONS[number]
    cards, players = teams(dd, line, level)[0 if own else 1]
    club, road = (level.club, level.road) if own else (level.rival, not level.road)
    kit = club.away if road else club.home
    uniform = club.team | kit << 16 | kit << 32 | kit << 48
    dd.view_team(response, 0, squad_override=players, cards_override=cards, team_overrides=dict(
        id=number * 10 + (1 if own else 2), use_dh='true', jersey_team_id=club.team, jersey_index=kit,
        jersey_index_away=kit, home_uniform_team_id=uniform, away_uniform_team_id=uniform, location=club.city,
        name=club.name, abbreviation=club.abbreviation))
    if own and saved(dd).get('pending') != number:
        save(dd, pending=number)


# ---- requests --------------------------------------------------------------------------------------------------------
KEYS = {                # which numbers of a request are ours
    'singles_mission.view_groups': ('group_ids', {GROUP}),
    'singles_mission.view_group_progress': ('group_ids', {GROUP}),
    'singles_mission.view_sets': ('group_ids', {GROUP}), 'singles_mission.view_set_progress': ('set_ids', LINES),
    'singles_mission.view_missions': ('set_ids', LINES),
    'singles_mission.view_missions_by_ids': ('moment_ids', MISSIONS),
    'singles_mission.view_progress': ('mission_ids', MISSIONS),
    'singles_mission.view_situations': ('situation_ids', MISSIONS), 'singles_mission.view_teams': ('team_ids', TEAMS),
    'singles_mission.score_post': ('mission_id', MISSIONS), 'singles_mission.reset_mission': ('mission_id', MISSIONS),
}
SAME = {                # the same questions under the names of the mode's own pages
    'storylines.view_progress': 'singles_mission.view_progress',
    'storylines_postgame.view_missions_by_ids': 'singles_mission.view_missions_by_ids',
    'storylines_postgame.view_situations': 'singles_mission.view_situations',
}


def numbers(params, key, known):
    asked = dict.fromkeys(map(int, re.findall(r'\d+', str(params.get(key, '')))))
    return [number for number in asked if number in known]


def scoped(dd, route, params):
    if route.startswith('storylines'):
        return True
    if route == 'raids.start_node':
        return not params and bool(saved(dd).get('pending'))
    return route in KEYS and 'raid_team_id' not in params and bool(numbers(params, *KEYS[route]))


def reply(dd, node, response, route, params):
    book = saved(dd)
    if route == 'storylines.list_groups':
        groups(dd, node, response)
    elif route == 'storylines_main.view':
        main_page(dd, node, response)
    elif route == 'storylines_video.view':
        films(dd, node, response, params)
    elif route == 'storylines_video.complete':
        if int(params.get('mission_id') or 0) == INTRO:
            save(dd, intro=1)
        node(response, 'storyline', completed=1)
    elif route == 'storylines_loading.view':
        line = LINES[int(params['storyline_id'])]
        node(response, 'storyline', loading_texture=f'NGL_LOADING_{line.art}', name_texture=f'NGL_TITLE_{line.art}',
             storyline_complete=int(finished(book, line)))
    elif route == 'storylines.skip_episode':
        skip(dd, *numbers(params, 'episode_id', MISSIONS))
        node(response, 'storyline', skipped=1)
    elif route == 'storylines_postgame.view':
        after_level(dd, node, response, params)
    elif route == 'storylines_postgame.complete':
        complete(dd, node, response, LINES[int(params['storyline_id'])])
    elif route == 'raids.start_node':
        node(response, 'raid', started=1)
    else:
        play(dd, node, response, SAME.get(route, route), params)


def rules():
    """What the title keeps of the levels."""
    return [(level, options(number, line, level)) for number, (line, _, level) in MISSIONS.items()]


def play(dd, node, response, route, params):
    chosen = numbers(params, *KEYS[route])
    method = route.rpartition('.')[2]
    if method == 'view_groups':
        node(node(response, 'SinglesMissionGroups'), 'Group', id=GROUP, name='Storylines', Description=SERIES,
             textureLarge='NGL_BACKGROUND_CAPTAIN', textureSmall='NGL_BACKGROUND_CAPTAIN', order=0,
             unlockCriteriaInitialState=moments.AVAILABLE, unlockCriteriaType=0, unlockCriteriaDesc='',
             unlockCriteriaDetail='{}', TimeText='', EndDate=0)
    elif method == 'view_group_progress':
        node(node(response, 'SinglesGroupProgress'), 'Group', group_id=GROUP, state=moments.AVAILABLE)
    elif method == 'view_sets':
        parent = node(response, 'SinglesMissionGroup')
        for order, line in enumerate(STORYLINES):
            node(parent, 'Set', Id=line.id, GroupId=GROUP, Name=line.title, Description=line.text,
                 TextureLarge=f'NGL_STORYLINE_{line.art}', TextureSmall=f'NGL_STORYLINE_{line.art}', Order=order,
                 NumGames=len(line.levels), UnlockCriteriaInitialState=moments.AVAILABLE, UnlockCriteriaType=0,
                 UnlockCriteriaDesc='', UnlockCriteriaDetail='{}', TimeText='', EndDate=0)
    elif method == 'view_set_progress':
        parent = node(response, 'SinglesSetProgress')
        for number in chosen:
            node(parent, 'Set', set_id=number,
                 state=moments.COMPLETE if finished(saved(dd), LINES[number]) else moments.AVAILABLE)
    elif method == 'view_missions':
        missions(dd, node, response, {line.mission(number) for line in (LINES[chosen_id] for chosen_id in chosen)
                                      for number in range(1, len(line.levels) + 1)})
    elif method == 'view_missions_by_ids':
        missions(dd, node, response, chosen)
    elif method == 'view_situations':
        situations(node, response, chosen or MISSIONS)
    elif method == 'view_progress':
        progress(dd, node, response, chosen)
    elif method == 'view_teams':
        for team in chosen:
            view_team(dd, response, team // 10, team % 10 == 1)
    elif method == 'score_post':
        kept = settle(dd, params)
        end_game(dd, 'Storylines', kept['game'])
        moments.result(node, response, kept['won'], kept['data'])
    elif saved(dd).get('pending') in chosen:        # reset_mission: the level was left
        save(dd, pending=None)
