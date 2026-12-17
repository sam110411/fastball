"""The v12 game report a finished CPU game uploads (game_data blob of mlb_game.create and raids.update_progress).

Taken unchanged from show26-pc's server/olserver.py (ChronoRixun/show26-pc, MIT), where it was read from the PS5 copy
(PPSA30630 01.018.000). The Switch 1.0.20 report is expected to be the same; a report that does not fit is logged and
left out of Diamond Dynasty's progress, as there.
"""
import re
import struct

INNING_HEADER = re.compile(r'(?:\^c\d+\^)?Inning (\d+):(?:\^c\d+\^)?')
BATTING_HEADER = re.compile(r'(?:^|\^n\^)[^^\r\n]+? batting\.\s')
HALF_TOTALS = re.compile(r'\^n\^Runs:\s*(\d+)\s+Hits:\s*(\d+)\s+Walks:\s*\d+'
                         r'\s+Errors:\s*(\d+)\s+Pitches:\s*\d+')


class Reader:
    def __init__(self, data):
        self.d = data
        self.p = 0

    def left(self):
        return len(self.d) - self.p

    def take(self, n):
        if self.left() < n:
            raise ValueError(f'short read: want {n}, have {self.left()}')
        out = self.d[self.p:self.p + n]
        self.p += n
        return out

    def u8(self):
        return self.take(1)[0]

    def u16(self):
        return struct.unpack('<H', self.take(2))[0]

    def u32(self):
        return struct.unpack('<I', self.take(4))[0]

    def u64(self):
        return struct.unpack('<Q', self.take(8))[0]

    def string(self, check_length=False):
        n = self.u32()
        if n == 0:
            return ''
        m, shift = 0, 0
        while True:
            c = self.u8()
            m |= (c & 0x7f) << shift
            shift += 7
            if not c & 0x80:
                break
            if check_length and shift >= 35:    # repeated length must fit the preceding u32
                raise ValueError('unterminated string length')
        if check_length and m != n:
            raise ValueError('mismatched string lengths')
        return self.take(m).decode('utf-8', 'replace')

    def blob(self):
        return self.take(self.u32())



def decode_cpu_report(data):
    """Read the v12 header, team aggregates and game log."""
    reader = Reader(data)
    if reader.u8() != 0x18:
        raise ValueError('expected report version 12')
    game_type, outcome, game_uuid = (reader.string(check_length=True) for _ in range(3))
    reader.u32()
    sub_mode = reader.u32()
    reader.u64()
    reader.string(check_length=True)
    reader.take(32)
    players = {}
    sides = ('home', 'away')
    for side in sides:
        if reader.u8() != 3:
            raise ValueError('expected three participant entries')
        players[side] = reader.u64()
        reader.take(16)
    for _ in sides:
        if reader.u8() != 3:
            raise ValueError('expected three participant metadata entries')
        reader.take(12)
    teams = {side: reader.u32() for side in sides}
    flags = reader.take(10)
    header_word_13c = reader.u32()
    scheduled = reader.u32()
    reader.take(8)
    totals = {}
    progress_stats = {}
    aggregates = {}
    for side in sides:
        aggregates[side] = aggregate = struct.unpack('<35I', reader.take(35 * 4))
        totals[side] = dict(hits=aggregate[0], runs=aggregate[7], errors=aggregate[17])
        progress_stats[side] = dict(total_bases=aggregate[2], home_runs=aggregate[3],
                                    extra_base_hits=sum(aggregate[3:6]), batter_strikeouts=aggregate[12],
                                    pitching_outs=aggregate[15])
    if reader.u8() != 26:
        raise ValueError('unexpected report counter count')
    reader.take(26 * 4)
    log = reader.string(check_length=True)
    line_score = cpu_line_score(log, totals, outcome, scheduled) if game_type == 'ARENA' and sub_mode in (3, 6, 7, 8, 9) else {}
    from dd_programs import decode_game_card_stats
    trailing_bytes = reader.left()
    card_stats = decode_game_card_stats(reader, teams, aggregates)
    return dict(version=12, game_type=game_type, outcome=outcome, game_uuid=game_uuid,
                sub_mode=sub_mode, players=players, teams=teams, scheduled=scheduled,
                header_word_13c=header_word_13c, flags=list(flags), totals=totals, log=log, line_score=line_score,
                trailing_bytes=trailing_bytes, progress_stats=progress_stats, card_stats=card_stats)


def cpu_line_score(log, totals, outcome, scheduled):
    finished = outcome == 'FINISHED'
    scores = {'away': {}, 'home': {}}
    sums = {side: dict(runs=0, hits=0, errors=0) for side in scores}
    parts = INNING_HEADER.split(log)
    last = 0
    for label, section in zip(parts[1::2], parts[2::2], strict=True):
        inning = int(label)
        if inning != last + 1:
            raise ValueError('nonconsecutive CPU innings')
        halves = BATTING_HEADER.split(section)[1:]
        if len(halves) > 2:
            raise ValueError('too many batting halves in CPU inning')
        for side, half in zip(scores, halves):
            lines = HALF_TOTALS.findall(half)
            if not lines and not finished:
                continue
            if len(lines) != 1:
                raise ValueError('missing or repeated CPU half-inning totals')
            runs, hits, errors = map(int, lines[0])
            scores[side][label] = runs
            sums[side]['runs'] += runs
            sums[side]['hits'] += hits
            sums['away' if side == 'home' else 'home']['errors'] += errors
        if finished and (label not in scores['away'] or (inning < scheduled and label not in scores['home'])):
            raise ValueError('incomplete finished CPU inning')
        last = inning
    if finished and (last < scheduled or not scheduled or sums != totals
                     or (str(last) not in scores['home'] and totals['home']['runs'] <= totals['away']['runs'])):
        raise ValueError('finished CPU line score disagrees with aggregate or game length')
    return scores

