"""Pictures for the bat skins that the game has none for, drawn from its own designs in the way of SDS's bat pictures.

A design is a 1024 x 256 colour map in NSW/OBJECTS/BATSKINS.TEX: its rows run around the bat, its columns from the knob
to the tip. SDS's pictures all show the barrel at the same angle and size with the middle row in front. OUTLINE and the
light were measured on twelve bats that have both. Needs Pillow (get_pillow.py)."""
import io
import math
import struct

from codec import lz4_block_decompress

LEAN, RADIUS, TIP = 55.375, 41.8, (408.6, 41.6)      # degrees, half the barrel's width, where the tip is
# From the tip down, in RADIUS: how far, half the width there, and which part of the design's length it shows.
OUTLINE = ((0, .72, .952), (.05, .79, .946), (.1, .84, .942), (.2, .915, .938), (.4, .98, .9334), (.78, 1, .9116),
           (3.1, 1, .8442), (4.7, 1, .7988), (5.9, 1, .7718), (6.8, .995, .7448), (7.7, .98, .7144),
           (8.7, .935, .6841), (10, .87, .6424), (11.65, .77, .6006), (13.5, .65, .5256), (15.3, .57, .4508))
FINE = 2                    # drawn larger, then made smaller
BC1 = 13


def designs(romfs, wanted):
    """{bat: its colour map} of these bats."""
    from PIL import Image
    out = {}
    with open(romfs / 'NSW' / 'OBJECTS' / 'BATSKINS.TEX', 'rb') as pack:
        count = struct.unpack('<I', pack.read(0x18)[0x14:])[0]
        pack.seek(0x30)
        table = pack.read(count * 0x140)
        for at in range(0, len(table), 0x140):
            name = table[at:at + 64].split(b'\0')[0].decode('ascii', 'replace')
            bat = name.removeprefix('batskin_').removesuffix('-color')
            if bat not in wanted or not name.endswith('-color'):
                continue
            width, height = struct.unpack_from('<HH', table, at + 0x54)
            size, packed = struct.unpack_from('<II', table, at + 0xc0)
            if (width, height, table[at + 0x12c], size) != (1024, 256, BC1, 0x20000):
                continue
            pack.seek(struct.unpack_from('<I', table, at + 0x124)[0])
            tiled = lz4_block_decompress(pack.read(packed), size)
            rows = b''.join(
                tiled[(place := x // 64 * 4096 + y // 8 * 512 + x % 64 // 32 * 256 + y % 8 // 2 * 64
                       + x % 32 // 16 * 32 + y % 2 * 16):place + 16]
                for y in range(64) for x in range(0, 2048, 16))
            head = struct.pack('<4s7I44x2I4s5I5I', b'DDS ', 124, 0x81007, height, width, size, 0, 1, 32, 4, b'DXT1',
                               0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0)
            out[bat] = Image.open(io.BytesIO(head + rows)).convert('RGBA')
    return out


def picture(design):
    """The bat with this design, 512 x 512, as WebP."""
    from PIL import Image
    radius, length = round(RADIUS * FINE), round(OUTLINE[-1][0] * RADIUS * FINE)
    around = Image.new('RGBA', (design.width, 2 * radius))
    for y in range(2 * radius):
        across = (y + .5) / radius - 1
        row = (design.height / 2 + math.asin(across) / math.tau * design.height) % design.height
        gloss = 42 - 14 * math.tanh(6 * across + 1) + 45 * across ** 12
        around.paste(design.crop((0, int(row), design.width, int(row) + 1)).point(
            [min(255, round(level * .6 + gloss)) for level in range(256)] * 3 + [255] * 256), (0, y))
    mesh = []
    for (near, wide, part), (far, narrow, lower) in zip(OUTLINE, OUTLINE[1:]):
        box = (length - round(far * RADIUS * FINE), 0, length - round(near * RADIUS * FINE), 2 * radius)
        left, right = lower * design.width, part * design.width
        up, down = (radius - radius / narrow, radius + radius / narrow), (radius - radius / wide, radius + radius / wide)
        mesh.append((box, (left, up[0], left, up[1], right, down[1], right, down[0])))
    bat = around.transform((length, 2 * radius), Image.Transform.MESH, mesh, Image.Resampling.BICUBIC)
    lean = math.radians(LEAN)
    # Every point of the picture, and where on the straight bat it is.
    along, over = (math.cos(lean), -math.sin(lean)), (math.sin(lean), math.cos(lean))
    where = tuple(value for axis, start in ((along, length), (over, radius))
                  for value in (axis[0], axis[1], start - FINE * (axis[0] * TIP[0] + axis[1] * TIP[1])))
    out = bat.transform((512 * FINE, 512 * FINE), Image.Transform.AFFINE, where, Image.Resampling.BICUBIC)
    data = io.BytesIO()
    out.resize((512, 512), Image.Resampling.LANCZOS).save(data, 'WEBP', quality=90)
    return data.getvalue()
