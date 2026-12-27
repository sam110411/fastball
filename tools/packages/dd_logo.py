"""The club's own logos. The Logo Editor sends all nine at once (arena_team.upload_creation: the blob `data` holds the
layers of each logo, 0x8cf4 bytes apiece, packed with zlib; image0-8 are pictures of them). SDS's servers keep the data
as arena_teams/<club>/logo.bin, and the game downloads that file whenever it needs the logos: when Diamond Dynasty is
opened and after every game. This port of the game can't download, and then the game takes its own stock logos from
CROSS/DEFAULTLOGO/DD_DEFAULTLOGO.BIN, which has the same format. So the saved logos go into that file; the original
stays beside it as DD_DEFAULTLOGO.BIN.dd-orig.

The game reads the file once each time Diamond Dynasty is opened (main+0x8cfb6c), and every game played puts back what
it read then. Hence the message after saving, and hence a logo that is as it was at the start counts as not changed.
The same code uses the home cap's logo for the team logo and both helmets too: they get the team logo or the home
cap's, whichever was changed last.

Fastball's patch set dd_logos (tools/data/patches-1.0.20.txt) lifts all three limits: the file is read again whenever
the game needs the logos, and each of the nine is its own. The runtime says so when it starts the server ("logos 1",
server.py), and EXACT is True from then on.
"""
import os
import zlib

SIZE, COUNT = 0x8cf4, 9
TEAM, HOME_CAP = 0, 2           # places in the file; 3 and 7 are the helmets
SHARED = TEAM, HOME_CAP, 3, 7   # the four that show one logo without the patch set
OWN = 0x80                      # beside the place of that one in dd-logo.bin: saved with the patch set
SAVED = 'Your logo is saved. Leave Diamond Dynasty and come back to see it.'
EXACT = False


def unpack(data, extra=0):
    try:
        raw = zlib.decompressobj().decompress(data, SIZE * COUNT + extra + 1)
    except zlib.error as e:
        raise ValueError(e) from None
    if len(raw) != SIZE * COUNT + extra:
        raise ValueError(f'{len(raw)} bytes of logos')
    return [raw[k * SIZE:(k + 1) * SIZE] for k in range(COUNT)], raw[SIZE * COUNT:]


def places(dd):
    game = dd.romfs / 'CROSS' / 'DEFAULTLOGO' / 'DD_DEFAULTLOGO.BIN'
    return game, game.with_name(game.name + '.dd-orig'), dd.path.parent / 'dd-logo.bin'


def stock(path):
    """What the game makes of its own logos: the home cap's for the team logo and the helmets, too."""
    logos, _ = unpack(path.read_bytes())
    share(logos, HOME_CAP)
    return logos


def share(logos, place):
    for k in SHARED:
        logos[k] = logos[place]


def read(path):
    """The logos the game has after reading path as its stock logo file."""
    return unpack(path.read_bytes())[0] if EXACT else stock(path)


def kept(dd):
    """(the nine logos as last saved, the place of the one that the team logo, home cap and helmets share). With the
    patch set the four go on showing that one until each is changed."""
    game, original, own = places(dd)
    if own.exists():
        logos, (place,) = unpack(own.read_bytes(), 1)
        if EXACT and not place & OWN:
            share(logos, place)
        return logos, place & ~OWN
    return stock(original if original.exists() else game), HOME_CAP


def write(path, data):
    scratch = path.with_name(path.name + '.dd-new')
    scratch.write_bytes(data)
    os.replace(scratch, path)


def install(dd):
    """The saved logos into the game's file, or the game's own back when none are saved. At every start: an update of
    the game files brings the stock logos back."""
    from dd_cosmetics import _sync_index
    game, original, own = places(dd)
    if own.exists() or EXACT:
        if not original.exists():
            write(original, game.read_bytes())
        logos, place = kept(dd)
        if not EXACT:
            logos[HOME_CAP] = logos[place]
        data = zlib.compress(b''.join(logos), 9)
    elif original.exists():
        data = original.read_bytes()
    else:
        return
    if data != game.read_bytes():
        write(game, data)
        _sync_index(dd.romfs, game)


def opened(dd):
    """arena_team.check_arena_state: Diamond Dynasty is being opened, and the game reads the file."""
    dd.logos_read = read(places(dd)[0])


def save(dd, data):
    new, _ = unpack(data)
    logos, place = kept(dd)
    changed = {k for k in range(COUNT) if new[k] not in (logos[k], dd.logos_read[k])}
    for k in changed:
        logos[k] = new[k]
    if changed & {TEAM, HOME_CAP}:
        place = max(changed & {TEAM, HOME_CAP})
    write(places(dd)[2], zlib.compress(b''.join(logos) + bytes([place | OWN * EXACT]), 9))
    install(dd)
    if EXACT:
        opened(dd)
