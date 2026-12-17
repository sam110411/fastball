"""Fastball port: match MLB The Show 26's public equipment list (fetch_cosmetics.py) to the game's own pictures.

The site gives every bat skin and pair of socks its real name, rarity, description and picture, but not the number
the game uses for it. The game's files give the numbers (bat skins: ACCMODELS_BATSKINS.CSV rows, named by picture
BATSKIN_<NAME>; socks: style 1..23) and a picture per design (CROSS/LIVE/BATSKIN_*.WEBP, SOCK_STANCE_*.WEBP). This
compares every site picture with every game picture (shapes and colours on a small thumbnail) and writes:

    content/cosmetics/match.json   site uuid -> the game picture it matches, with a score
    content/cosmetics/match.txt    the same, readable, worst matches first, for checking by eye

    python match_cosmetics.py [romfs folder]      (fetch-cosmetics.bat runs it after the download)
"""
import html
import io
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / 'content' / 'cosmetics'
SIZE = 24
# A score this low or lower is a sure match (same picture); above MAYBE it is no match at all.
SURE, MAYBE = 12.0, 40.0


def key(text):
    return re.sub(r'[^a-z0-9]', '', html.unescape(text or '').lower())


def signature(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        image = image.convert('RGBA')
        box = image.getchannel('A').point(lambda a: 255 if a > 16 else 0).getbbox() or (0, 0, *image.size)
        image = image.crop(box)
        flat = Image.new('RGB', image.size, (0, 0, 0))
        flat.paste(image, mask=image.getchannel('A'))
        return list(flat.resize((SIZE, SIZE), Image.Resampling.BILINEAR).getdata())


def distance(a, b):
    return sum(abs(x - y) for p, q in zip(a, b) for x, y in zip(p, q)) / (len(a) * 3)


def site_items(path):
    items = json.loads(path.read_text(encoding='utf-8'))
    bats = [i for i in items if i.get('slot') == 'Bat' and key(i.get('brand')).startswith('batskin')]
    socks = [i for i in items if i.get('slot') == 'Socks']
    return bats, socks


def picture(kind, item):
    stem = ''.join(c if c.isalnum() or c in '-_' else '_' for c in str(item['uuid']))[:80]
    path = OUT / 'pictures' / kind / f'{stem}_img.webp'
    return path if path.exists() else None


def main():
    romfs = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / 'game' / 'romfs'
    live = romfs / 'CROSS' / 'LIVE'
    if not live.is_dir():
        sys.exit(f'game pictures not found: {live}')
    bats, socks = site_items(OUT / 'equipment.json')
    game = {}
    for prefix in ('BATSKIN_', 'SOCK_STANCE_'):
        for path in sorted(live.glob(prefix + '*.WEBP')):
            try:
                game[path.stem.upper()] = signature(path.read_bytes())
            except Exception as e:  # noqa: BLE001
                print(f'game picture not read: {path.name} ({e})')
    result, lines = {}, []
    for kind, prefix, items in (('bat', 'BATSKIN_', bats), ('socks', 'SOCK_STANCE_', socks)):
        candidates = {name: sig for name, sig in game.items() if name.startswith(prefix)}
        for item in items:
            name = html.unescape(item['name']).strip()
            path = picture('equipment', item)
            row = dict(kind=kind, name=name, rarity=item.get('rarity'), picture=path.name if path else None)
            by_name = next((g for g in candidates if key(g.removeprefix(prefix)) == key(name)), None)
            if path is not None:
                sig = signature(path.read_bytes())
                ranked = sorted((distance(sig, s), g) for g, s in candidates.items())
                best, second = ranked[0], ranked[1] if len(ranked) > 1 else (999, '')
                row.update(game_picture=best[1], score=round(best[0], 1), runner_up=second[1],
                           runner_up_score=round(second[0], 1))
                row['verdict'] = ('sure' if best[0] <= SURE and second[0] - best[0] > 4 else
                                  'maybe' if best[0] <= MAYBE else 'none')
            row['name_match'] = by_name
            result[item['uuid']] = row
    for uuid, row in sorted(result.items(), key=lambda kv: (kv[1]['kind'], -kv[1].get('score', 999))):
        lines.append(f"{row['kind']:5} {row.get('verdict', 'nopic'):5} {row.get('score', ''):>5}  {row['name']}"
                     f"  ->  {row.get('game_picture')}  (next {row.get('runner_up')} {row.get('runner_up_score')})"
                     f"  name match: {row['name_match']}")
    (OUT / 'match.json').write_text(json.dumps(result, indent=1) + '\n', encoding='utf-8')
    (OUT / 'match.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    counts = {}
    for row in result.values():
        counts[(row['kind'], row.get('verdict', 'nopic'))] = counts.get((row['kind'], row.get('verdict', 'nopic')), 0) + 1
    print('matched:', ', '.join(f'{k[0]} {k[1]} {n}' for k, n in sorted(counts.items())))
    print(f'Wrote {OUT / "match.txt"} and match.json.')


if __name__ == '__main__':
    main()
