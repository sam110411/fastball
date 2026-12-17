"""Fastball port: download MLB The Show 26's public item list for everything that is not a player card
(equipment such as bat skins and socks, unlockables, sponsorships, stadiums) and every picture it links to,
from mlb26.theshow.com, the same public site the card list comes from (card_import26.py).

    python fetch_cosmetics.py            (fetch-cosmetics.bat runs this)

Writes packages/content/cosmetics/:
    <type>.json          every item of that type, as the site gives it
    summary.txt          how many items of each type, the fields they have, and the slots/categories seen
    pictures/equipment/  the picture of every bat skin and pair of socks, named <uuid>_img.webp
Safe to run again: what is already there is kept and only missing pictures are fetched.
"""
import json
import sys
from collections import Counter
from pathlib import Path
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parent))
from card_import26 import Fetch, write_atomic   # noqa: E402

SITE = 'https://mlb26.theshow.com'
TYPES = ('equipment', 'unlockable', 'sponsorship', 'stadium')
PAGE_URL = SITE + '/apis/items.json?type={kind}&page={page}'
PICTURE_HOSTS = ('theshow.com',)
PICTURE_EXT = ('.webp', '.png', '.jpg', '.jpeg')
OUT = Path(__file__).resolve().parent / 'content' / 'cosmetics'


def fetch_list(fetch, kind):
    items, page, pages = [], 1, 1
    while page <= pages:
        data = json.loads(fetch(PAGE_URL.format(kind=kind, page=page)))
        pages = int(data.get('total_pages') or 1)
        items += [item for item in data.get('items', []) if isinstance(item, dict)]
        print(f'  {kind}: page {page} of {pages}, {len(items)} items', flush=True)
        page += 1
    return items


def wanted(kind, item, field):
    """Only the pictures Diamond Dynasty uses: the plain picture (img) of bat skins and socks. The lists of every
    type are kept (they are small); the other pictures would only take space."""
    return (kind == 'equipment' and field == 'img' and
            (item.get('slot') == 'Socks' or (item.get('slot') == 'Bat' and 'Bat Skin' in str(item.get('brand')))))


def picture_urls(item):
    for field, value in sorted(item.items()):
        if isinstance(value, str) and value.startswith('https://'):
            parts = urlsplit(value)
            host = parts.hostname or ''
            if any(host == h or host.endswith('.' + h) for h in PICTURE_HOSTS) and \
                    parts.path.lower().endswith(PICTURE_EXT):
                yield field, value, Path(parts.path).suffix.lower()


class FetchPicture:
    """The site's picture links are redirects (/rails/active_storage/blobs/redirect/...) to where the file is kept;
    card_import26's Fetch refuses redirects on purpose (for the item list), so pictures follow them here, https only."""
    MAX = 16 * 1024 * 1024

    def __init__(self):
        self.opener = build_opener()

    def __call__(self, url):
        for attempt in range(3):
            try:
                request = Request(url, headers={'User-Agent': 'show-pc-card-import/1.0'})
                with self.opener.open(request, timeout=30) as response:
                    if not response.geturl().startswith('https://'):
                        raise ValueError(f'redirected away from https: {response.geturl()}')
                    data = response.read(self.MAX + 1)
                if len(data) > self.MAX:
                    raise ValueError('picture too large')
                return data
            except Exception:  # noqa: BLE001
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))


def safe(text):
    return ''.join(c if c.isalnum() or c in '-_' else '_' for c in str(text))[:80] or 'item'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fetch = Fetch()
    fetch_picture = FetchPicture()
    summary = []
    failed = 0
    for kind in TYPES:
        print(f'=== {kind} ===', flush=True)
        path = OUT / f'{kind}.json'
        try:
            items = fetch_list(fetch, kind)
        except Exception as e:  # noqa: BLE001 (one type failing should not lose the others)
            print(f'  {kind}: list not downloaded ({e})')
            if not path.exists():
                summary.append(f'{kind}: not downloaded ({e})')
                continue
            items = json.loads(path.read_text(encoding='utf-8'))
        write_atomic(path, (json.dumps(items, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))
        fields = Counter(k for item in items for k in item)
        summary.append(f'{kind}: {len(items)} items')
        summary.append('  fields: ' + ', '.join(f'{k} ({n})' for k, n in sorted(fields.items())))
        for key in ('slot', 'slot_name', 'category', 'sub_category', 'series', 'rarity', 'brand'):
            seen = Counter(str(item.get(key)) for item in items if key in item)
            if seen:
                summary.append(f'  {key}: ' + ', '.join(f'{k} ({n})' for k, n in seen.most_common()))
        folder = OUT / 'pictures' / kind
        keep = set()
        got = have = 0
        for item in items:
            for field, url, ext in picture_urls(item):
                if not wanted(kind, item, field):
                    continue
                folder.mkdir(parents=True, exist_ok=True)
                target = folder / f'{safe(item.get("uuid") or item.get("name"))}_{safe(field)}{ext}'
                keep.add(target.name)
                if target.exists() and target.stat().st_size:
                    have += 1
                    continue
                try:
                    write_atomic(target, fetch_picture(url))
                    got += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    print(f'  picture failed: {url} ({e})')
        removed = 0
        if folder.is_dir():
            for path in folder.iterdir():
                if path.is_file() and path.name not in keep:   # an earlier run fetched every picture
                    path.unlink()
                    removed += 1
            if not keep:
                folder.rmdir()
        print(f'  pictures: {got} downloaded, {have} already there, {removed} unused removed', flush=True)
        summary.append(f'  pictures: {got + have}')
    (OUT / 'summary.txt').write_text('\n'.join(summary) + '\n', encoding='utf-8')
    print('\n'.join(summary))
    print(f'Done ({failed} pictures failed).')


if __name__ == '__main__':
    main()
