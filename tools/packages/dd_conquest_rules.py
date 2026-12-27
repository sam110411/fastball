"""Conquest's rules: neighbors, battles, the CPU teams' turn and the fans each turn brings.

A run's `cells` maps every tile to [owner, fans]; the owners are the clubs' numbers, MINE and NEUTRAL. The dice are the
game's own. A club attacks with twice the fans or more, wins a fan a turn for every three territories, and is out once
it holds no Stronghold, as on the live maps. How often it moves, and how many fans a Stronghold sends, is ours.
"""

from collections import Counter
from functools import lru_cache
from itertools import product
from random import choice, randint, random

from dd_conquest_layouts import MINE, NEUTRAL


ROOKIE = 4                  # the difficulties' numbers, Rookie to Legend
SKILLS = ('Rookie', 'Veteran', 'All-Star', 'Hall of Fame', 'Legend')
CROWD = 99                  # the most fans the game puts on a territory


def cell(run, tile):
    return run['cells'].get(str(tile), (NEUTRAL, 0))


def held(run, owner):
    return [int(tile) for tile, (holder, _) in run['cells'].items() if holder == owner]


def strongholds(board, run, owner):
    return [tile for tile in board.strongholds if cell(run, tile)[0] == owner]


def rivals(board, run):
    """The clubs still in the game."""
    return sorted({cell(run, tile)[0] for tile in board.strongholds} - {MINE, NEUTRAL})


def neighbors(board, tile):
    row, col = board.coords[tile]
    for other, (r, c) in board.coords.items():
        if (r == row and abs(c - col) == 1
                or abs(r - row) == 1 and c - col in (0, 1 if row % 2 else -1)):
            yield other


def connected(board, run, *starts):
    """The user's territories that are joined to one of these."""
    queue = [start for start in starts if cell(run, start)[0] == MINE]
    for tile in queue:
        queue += [other for other in neighbors(board, tile) if other not in queue and cell(run, other)[0] == MINE]
    return set(queue)


def lowest_skill(own, rival):
    """The easiest difficulty that is open: Rookie with four times the rival's fans, only Legend with fewer than he."""
    return ROOKIE + sum(own < rival * ratio for ratio in (4, 3, 2, 1))


def roll(attackers, defenders):
    """The game's dice (main+0xb38b10): up to three against up to two, the highest first, a tie for the defender, until
    the defenders are gone or one attacker is left. Returns the fans on both territories."""
    def dice(count):
        return sorted((randint(1, 6) for _ in range(count)), reverse=True)

    while defenders and attackers > 1:
        for attack, defense in zip(dice(min(attackers - 1, 3)), dice(min(defenders, 2))):
            if attack > defense:
                defenders -= 1
            else:
                attackers -= 1
    return attackers, defenders


@lru_cache(maxsize=None)
def outcomes(attack, defense):
    """How often one throw of that many dice costs the attacker and the defender which number of fans."""
    tally = Counter()
    for thrown in product(range(6), repeat=attack + defense):
        first, second = (sorted(dice, reverse=True) for dice in (thrown[:attack], thrown[attack:]))
        beaten = sum(high > low for high, low in zip(first, second))
        tally[min(attack, defense) - beaten, beaten] += 1
    return {losses: count / 6 ** (attack + defense) for losses, count in tally.items()}


@lru_cache(maxsize=None)
def win_chance(attackers, defenders):
    """The attacker's chance with those dice."""
    if not defenders or attackers < 2:
        return float(not defenders)
    return sum(share * win_chance(attackers - lost, defenders - beaten) for (lost, beaten), share in
               outcomes(min(attackers - 1, 3), min(defenders, 2)).items())


def marching(board, run, source):
    """The fans that leave a territory to attack: all but one, or half of a CPU team's Stronghold."""
    owner, fans = cell(run, source)
    return fans // 2 if source in board.strongholds and owner != MINE else fans - 1


def take(board, run, source, target, fans):
    """The source's owner wins the target with `fans` left of those that marched."""
    winner, loser = cell(run, source), cell(run, target)[0]
    winner[1] -= marching(board, run, source)
    run['cells'][str(target)] = [winner[0], fans]
    if loser not in (MINE, NEUTRAL) and target in board.strongholds and loser not in rivals(board, run):
        for tile in held(run, loser):
            run['cells'][str(tile)] = [NEUTRAL, 0]


def hold(board, run, source, target, fans):
    """The attack is beaten and `fans` are left of the defenders."""
    cell(run, source)[1] -= marching(board, run, source)
    cell(run, target)[1] = fans


def fight(board, run, source, target):
    """Settle an attack by the dice."""
    attackers, defenders = roll(marching(board, run, source) + 1, cell(run, target)[1])
    if defenders:
        hold(board, run, source, target, defenders)
    else:
        take(board, run, source, target, attackers - 1)


def cpu_turn(board, run):
    """One move at most for every club. Returns the moves as the game plays them back, and the strongest attack on a
    Stronghold of the user's as (from, to): that one he defends himself."""
    moves, raids = [], []
    before = {tile: cell(run, tile)[1] for tile in board.strongholds if cell(run, tile)[0] != MINE}

    def left(tile):         # the game holds a Stronghold's garrison apart, all but one of its fans when the turn began
        return max(0, cell(run, tile)[1] - before[tile] + 1) if tile in before else cell(run, tile)[1]

    for club in rivals(board, run):
        attacks, grabs = [], []
        for source in held(run, club):
            fans, home = cell(run, source)[1], source in board.strongholds
            for target in neighbors(board, source):
                owner, guard = cell(run, target)
                if owner == NEUTRAL and (home or fans > 1):
                    grabs.append((source, target))
                elif owner not in (club, NEUTRAL) and fans >= max(2 * guard, guard + 2):
                    attacks.append((fans - 2 * guard, source, target))
        if attacks:
            _, source, target = max(attacks)
            if cell(run, target)[0] == MINE and target in board.strongholds:
                raids.append((cell(run, source)[1], club, source, target))
                continue
            fight(board, run, source, target)
        elif grabs and random() < .5:
            source, target = choice(grabs)
            if source in board.strongholds:
                run['cells'][str(target)] = [club, 1]
            else:
                take(board, run, source, target, marching(board, run, source))
        else:
            continue
        moves.append(dict(att_hex_id=source, def_hex_id=target, att_hex_result=left(source),
                          def_hex_result=left(target), def_owner_res=cell(run, target)[0]))
    # Another club may have taken the ground it started from.
    return moves, next(((source, target) for fans, club, source, target in sorted(raids, reverse=True)
                        if cell(run, source) == [club, fans]), None)


def reinforce_clubs(board, run):
    """A fan for every three territories, sent to the club's largest crowd that borders on somebody else's."""
    for club in rivals(board, run):
        land = held(run, club)
        front = [tile for tile in land if tile not in board.strongholds
                 and any(cell(run, other)[0] not in (club, NEUTRAL) for other in neighbors(board, tile))]
        tile = max(front or strongholds(board, run, club), key=lambda entry: cell(run, entry)[1])
        cell(run, tile)[1] = min(CROWD, cell(run, tile)[1] + len(land) // 3)
