"""Pack the downloaded card pictures (card_art26.py) into the game's texture format (show26-pc card_art_runtime:
one square WebP in a ZIP per card) under content\\PPSA30630\\card-art\\packages. Only cards that map onto the
install's roster are packed; ones already packed at the same size are kept.

    pack_card_art.py <STATS folder> [--size 256|512]

512 (the default) is sharper; 256 is show26-pc's size and uses a quarter of the memory. Changing the size repacks
every card. It also writes card-art\\sizes.txt: the shapes of the downloaded pictures, odd ones named."""
import argparse
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from card_art26 import ART_ROOT                                   # noqa: E402
from card_art_runtime import PACKAGES, cached_publisher_face, publisher_texture, web_binding  # noqa: E402
from card_import26 import CARD_ROOT, ITEMS_FILE, write_atomic    # noqa: E402

SIZE_FILE = PACKAGES / 'size.txt'


def card_names():
    try:
        rows = json.loads((CARD_ROOT / ITEMS_FILE).read_bytes())
    except (OSError, ValueError):
        return {}
    return {row['uuid']: f"{row.get('name')} ({row.get('series')}, {row.get('ovr')})" for row in rows}


def report(shapes, names):
    counts = Counter(shapes.values())
    usual = counts.most_common(1)[0][0] if counts else None
    lines = [f'{count:5}  {w} x {h}' for (w, h), count in counts.most_common()]
    odd = defaultdict(list)
    for uuid, shape in shapes.items():
        if shape != usual:
            odd[shape].append(f'  {uuid}  {names.get(uuid, "?")}')
    for shape, rows in sorted(odd.items(), key=lambda kv: -len(kv[1])):
        lines += ['', f'{shape[0]} x {shape[1]}:', *sorted(rows, key=lambda r: r.split('  ', 2)[-1])]
    path = ART_ROOT / 'sizes.txt'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('picture shapes:', ', '.join(f'{w}x{h} {n}' for (w, h), n in counts.most_common(6)))
    print(f'shape report: {path}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stats', type=Path, nargs='?')
    parser.add_argument('--size', type=int, choices=(256, 512), default=512)
    args = parser.parse_args()
    from PIL import Image

    manifest = json.loads((ART_ROOT / 'manifest.json').read_bytes())['files']
    uuids = sorted(name[:-5] for name in manifest)
    if args.stats is not None:
        import dd
        imported, _ = dd.map_imported_cards(args.stats, dd.load_card_records())
        playable = {card.imported['uuid'] for card in imported.values()}
        uuids = [u for u in uuids if u in playable]
    PACKAGES.mkdir(parents=True, exist_ok=True)
    try:
        packed_size = int(SIZE_FILE.read_text().strip())
    except (OSError, ValueError):
        packed_size = 256          # test builds up to 17 packed at 256 and wrote no size file
    repack = packed_size != args.size
    if repack:
        print(f'repacking every card at {args.size} x {args.size} (was {packed_size})', flush=True)
    made = kept = failed = 0
    shapes = {}
    for index, uuid in enumerate(uuids, 1):
        target = PACKAGES / f'{uuid}.zip'
        try:
            web_binding(uuid)
            webp = cached_publisher_face(ART_ROOT, manifest, uuid)
            with Image.open(io.BytesIO(webp)) as source:
                shapes[uuid] = source.size
            if target.is_file() and not repack:
                kept += 1
            else:
                write_atomic(target, publisher_texture(uuid, webp, size=args.size))
                made += 1
        except (OSError, ValueError) as error:
            failed += 1
            print(f'{uuid}: {error}', file=sys.stderr, flush=True)
        if index % 250 == 0:
            print(f'packed {index}/{len(uuids)}', flush=True)
    write_atomic(SIZE_FILE, f'{args.size}\n'.encode())
    print(f'card art: {made} packed, {kept} already packed, {failed} failed, {len(uuids)} cards, '
          f'{args.size} x {args.size}')
    report(shapes, card_names())
    return int(failed > 0)


if __name__ == '__main__':
    sys.exit(main())
