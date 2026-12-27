"""Gameplay XP: what the game counts itself, in every mode, and shows on its Post Game Summary.

It writes down one grant per event and reports them after each half-inning and at the end of a game (profile_state.py).
The points of every kind of grant and the rate of each difficulty are the ones built into the game (main+0xa23f2c,
main+0xa23ecc). It rounds every grant by itself, half away from zero (main+0xa360c0).
"""

# A grant's points, by the number of its kind.
POINTS = (
    # Batting: hit, perfect contact, double or triple, run, home run, one in the Home Run Derby, plate appearance,
    # strikeout, stolen base, caught stealing.
    50, 25, 40, 100, 150, 8, 15, -30, 75, -25,
    # Pitching: hit, double or triple, home run, strikeout, plate appearance, out.
    -20, -10, -30, 30, 15, 75,
    # Fielding with the player lock: plate appearance, putout, assist, error.
    15, 60, 60, -50,
    # Running the bases with the player lock: plate appearance, stolen base, caught stealing, tagged out, forced out.
    5, 75, -25, -25, 0,
    # Pitching again: intentional walk, hit batter.
    -10, -10)
# Difficulty by its number, Rookie to G.O.A.T., in percent. The easier ones and Dynamic count as Rookie.
RATES = {4: 100, 5: 110, 6: 115, 7: 120, 8: 125, 9: 130}


def points(kind, difficulty):
    value = POINTS[kind] if 0 <= kind < len(POINTS) else 0
    return (1 if value > 0 else -1) * ((abs(value) * RATES.get(difficulty, 100) + 50) // 100)
