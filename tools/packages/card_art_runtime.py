"""Build and serve local card-art texture archives for Show 26."""

import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import struct
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from card_art26 import ART_ROOT, is_webp
from card_import26 import UUID, digest, write_atomic


ROUTE = '/content/card-art/'
MAX_ZIP = 512 * 1024
NATIVE_CACHE_SLOTS = 4000
PACKAGES = ART_ROOT / 'packages'
COVERAGE = ART_ROOT / 'disc-coverage.csv'
WEBP_PATH = re.compile(r'CROSS/LIVE/AS_([A-Za-z0-9_]+)_([0-9]+)\.WEBP')
TEX_PATH = re.compile(r'PS5/UI/ART/ACTIONSHOTS/([A-Za-z0-9_]+)\.TEX')
TEX_DIRECTORY = 'PS5/UI/ART/ACTIONSHOTS'
REWARD_ART_PREFIXES = {
    '2026 All-Star': 'AS26', '2026 Home Run Derby': 'HRD', 'All-Star': 'AS', 'Awards': 'AW', 'Breakout': 'B',
    'Cityscapes': 'CITY', 'Field of Dreams': 'FOD', 'Jolt': 'JOLT',
    'Milestone': 'MS', 'Mural': 'MURL', 'Spotlight': 'SPOT',
    'Summer': 'SUMR', 'Vintage': 'VINT', 'World Baseball Classic': 'WBC',
}
REWARD_ART_STEM_ALIASES = {'AARON_HANK': 'AARON_HANKL', 'GRICH_BOBBY': 'GRICH_BOBBYL'}
REWARD_ART_CLUB_ALIASES = {'OAK': 'ATH', 'WAS': 'WSH', 'ARI': 'AZ'}

# Reviewed LE90 aliases. The second Heyward roster row is his 2010 edition.
LIVE_TEX_ALIASES = {
    '38287f1a7cc04a5bcdb0b3293bdb221c': ('14154', 'HEYWARD_JASON'),
    'c00ee324eb592491104add2a49780ca1': ('19952', 'HAMEL_DOMINIC'),
}


@dataclass(frozen=True)
class LivePortrait:
    donor: str
    crop: tuple[int, int, int, int]
    dimensions: tuple[int, int]
    mounted: bool = False


# The crops take the player image and leave the donor edition's layout and rating behind.
LIVE_PORTRAITS = {
    'deab5caf2dc94776c992f7fec5e2fe62': LivePortrait(
        '58a1eeca5f013383331f72c9cd769e55', (18, 8, 278, 268), (363, 512)),
    '963a3477ff02cad73fe3e8988054d33f': LivePortrait(
        'a449f2fbe6a34b3ff9449529c0927a5e', (20, 12, 280, 272), (363, 512)),
    '331f58837ea3ee0c057ecfc07a4455d9': LivePortrait(
        'a39dcc35cf196b6c44af848a091069b8', (92, 51, 425, 384), (512, 512), mounted=True),
}


@dataclass(frozen=True)
class Binding:
    handle: str
    id: int | None
    border_style: int

    @property
    def name(self):
        return f'as_{self.handle}_{self.id}'


GAME_LETTERS = {'Á': 'A', 'Ñ': 'N', 'á': 'a', 'é': 'e', 'í': 'i', 'ñ': 'n', 'ó': 'o', 'ú': 'u'}


def web_binding(uuid, *, live_portrait=False):
    if not UUID.fullmatch(uuid):
        raise ValueError(f'invalid card art UUID: {uuid}')
    if live_portrait and uuid not in LIVE_PORTRAITS:
        raise ValueError(f'unreviewed Live portrait: {uuid}')
    tag = hashlib.sha256(uuid.encode('ascii')).hexdigest()[:16]
    handle = ('lp26_' if live_portrait else 'l26_') + tag
    return Binding(handle, int(uuid[:8], 16) & 0x3fffffff or 1, 0 if live_portrait else 4)


def game_text(text):
    """A first or last name as the game's own panels put it in a picture name (main+0x8e3dc0, then main+0x153a1b0)."""
    raw = text.encode('utf-8')[:15]
    raw = bytes(byte for byte in raw if byte not in b" \\.,`-'").lower()
    name = re.sub(rb'([\xc2\xc3])([\x80-\xbf])', lambda pair: bytes([(pair[1][0] & 3) << 6 | pair[2][0] & 63]), raw)
    return ''.join(GAME_LETTERS.get(char, ' ') if ord(char) > 127 else char for char in name.decode('latin-1'))


def game_binding(first, last, item):
    """The picture name the panels in a game look for. The menus take any name the server sends, so they use it too."""
    return Binding(f'{game_text(last)}_{game_text(first)}', item, 4)


def texture_hash(name):
    value = 0
    for byte in name.lower().encode('ascii'):
        value = (((value << 8) | (value >> 24)) ^ byte) & 0xffffffff
    return value | 0x80000000


def cache_filename(name):
    # UI_DOWNLOAD uses a separate, case-sensitive name hash (guest RVA 0x719820).
    value = 0
    for byte in name.encode('ascii'):
        value = (131 * value + byte) & 0xffffffff
    return f'CACHE_{value:08X}'


def texture_archive(name, webp):
    if not is_webp(webp):
        raise ValueError(f'invalid WebP for {name}')
    memory = io.BytesIO()
    with ZipFile(memory, 'w', ZIP_STORED, allowZip64=False) as archive:
        archive.writestr(ZipInfo(name + '.webp'), webp)
    data = memory.getvalue()
    if len(data) > MAX_ZIP:
        raise ValueError(f'texture ZIP exceeds {MAX_ZIP} bytes for {name}')
    return data


def package_card(root, uuid, webp, *, live_portrait=False):
    binding = web_binding(uuid, live_portrait=live_portrait)
    data = texture_archive(binding.name, webp)
    root.mkdir(parents=True, exist_ok=True)
    suffix = '-live' if live_portrait else ''
    write_atomic(root / f'{uuid}{suffix}.zip', data)
    return len(data)


def publisher_texture(uuid, webp, *, size=256):
    from PIL import Image

    with Image.open(io.BytesIO(webp), formats=('WEBP',)) as source:
        if max(source.size) > 4096 or source.n_frames != 1:
            raise ValueError('unexpected publisher card image geometry')
        asset = source.convert('RGB').resize((size, size), Image.Resampling.LANCZOS)
    resized = io.BytesIO()
    asset.save(resized, 'WEBP', quality=88, method=4)
    return texture_archive(web_binding(uuid).name, resized.getvalue())


def read_texture_webp(data, binding):
    if len(data) > MAX_ZIP:
        raise ValueError('oversize texture archive')
    with ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        if (len(members) != 1 or members[0].compress_type != ZIP_STORED
                or members[0].filename != binding.name + '.webp' or members[0].file_size > MAX_ZIP):
            raise ValueError('invalid texture archive member')
        webp = archive.read(members[0])
    if not is_webp(webp):
        raise ValueError('invalid texture archive image')
    return webp


def read_coverage(path):
    if not path.is_file():
        return []
    with path.open(encoding='utf-8-sig', newline='') as file:
        return list(csv.DictReader(file))


def portrait_payload(path):
    try:
        with path.open('rb') as file:
            data = file.read(98753)
    except OSError:
        return None
    if (len(data) != 98752 or data[:8] != b'TX12PS5\0'
            or data[0x30:0x70].split(b'\0', 1)[0].lower() != path.stem.lower().encode('ascii')
            or struct.unpack_from('<IHH', data, 0x80) != (98304, 372, 512)
            or struct.unpack_from('<I', data, 0x154)[0] != 448
            or struct.unpack_from('<I', data, 0x15c)[0] & 31 not in (5, 13)):
        return None
    return data[448:]


class MountedPortraits:
    def __init__(self, app0):
        self.folder = app0 / TEX_DIRECTORY
        self.placeholders = {portrait_payload(self.folder / (name + '.TEX'))
                             for name in ('ACTIONGENERIC', 'NO_ACTIONSHOT')}
        self.checked = {}

    def binding(self, stem):
        if stem not in self.checked:
            payload = portrait_payload(self.folder / (stem + '.TEX'))
            self.checked[stem] = (Binding(stem, None, 0)
                                  if payload is not None and payload not in self.placeholders else None)
        return self.checked[stem]


class MountedRewardArt:
    """Find same-player artwork in the mounted assets without the optional catalogue."""

    def __init__(self, portraits, webps):
        self.portraits = portraits
        self.faces = defaultdict(list)
        self.checked = {}
        for file in webps:
            if match := WEBP_PATH.fullmatch(f'CROSS/LIVE/{file.name}'):
                handle, identifier = match.groups()
                self.add(file, Binding(handle, int(identifier), 4))
        for file in portraits.folder.glob('*.TEX'):
            self.add(file, Binding(file.stem, None, 0))

    def add(self, file, binding):
        parts = binding.handle.upper().rsplit('_', 2)
        if len(parts) > 1:
            self.faces['_'.join(parts[-2:])].append((file, binding))

    def binding(self, name, series, club, *, exact=False):
        key = name, series, club, exact
        if key not in self.checked:
            first, _, last = name.partition(' ')
            stem = re.sub(r'[^A-Z0-9_]', '', unicodedata.normalize('NFKD', f'{last}_{first}'.upper()))
            prefix = REWARD_ART_PREFIXES.get(series, '')
            club_tokens = {club, REWARD_ART_CLUB_ALIASES.get(club, club)}

            def order(entry):
                binding = entry[1]
                tokens = binding.handle.upper().split('_')[:-2]
                return (not prefix or prefix not in tokens[:1], club_tokens.isdisjoint(tokens),
                        len(tokens) != 0, binding.id is None, binding.handle, binding.id or 0)

            self.checked[key] = None
            options = self.faces[stem] + self.faces.get(REWARD_ART_STEM_ALIASES.get(stem), [])
            if exact:
                # A roster portrait should only be replaced by its own series and club.
                prefixes = tuple(f'{prefix}_{tag}_' for tag in club_tokens) if prefix else ()
                options = [entry for entry in options if entry[1].handle.upper().startswith(prefixes)]
            for file, binding in sorted(options, key=order):
                if binding.id is None:
                    if self.portraits.binding(binding.handle) is None:
                        continue
                else:
                    try:
                        with file.open('rb') as stream:
                            if not 0 < binding.id <= 0x7fffffff or not is_webp(stream.read(MAX_ZIP + 1)):
                                continue
                    except OSError:
                        continue
                self.checked[key] = binding
                break
        return self.checked[key]


def fallback_uuids(path=COVERAGE, *, app0=None):
    rows = read_coverage(path)
    native = native_bindings(app0, rows, None, MountedPortraits(app0)) if app0 is not None else None
    selected = []
    for row in rows:
        if not row.get('roster_player_id') or row.get('shared_publisher_base') != '0':
            continue
        uuid, kind = row['uuid'], row['art_source']
        if kind in ('website_face', 'review_visual_alias', 'stock_series_tex_candidate') or (
                native is not None and row['series'] == 'Live' and uuid not in native
                and kind in ('disc_face', 'disc_portrait_candidate')):
            selected.append(uuid)
    return selected


def native_bindings(app0, rows, active, portraits, *, require_roster=True):
    bindings = {}
    for row in rows:
        uuid = row.get('uuid') or ''
        if ((require_roster and not row.get('roster_player_id')) or not UUID.fullmatch(uuid)
                or (active is not None and uuid not in active)):
            continue
        source = row.get('disc_path') or ''
        kind = row.get('art_source')
        if kind == 'disc_face' and (match := WEBP_PATH.fullmatch(source)) and (app0 / source).is_file():
            identifier = int(match[2])
            if 0 < identifier <= 0x7fffffff:
                bindings[uuid] = Binding(match[1], identifier, int(row.get('series') != 'Live') * 4)
        elif kind == 'disc_portrait_candidate' and row.get('series') == 'Live':
            if (match := TEX_PATH.fullmatch(source)) and (binding := portraits.binding(match[1])) is not None:
                bindings[uuid] = binding
    return bindings


def roster_stems(players):
    def part(name):
        return re.sub(r'[^A-Z0-9]', '', unicodedata.normalize('NFKD', name.upper()))

    stems = {card.player_id: part(card.last) + '_' + part(card.first) for card in players}
    counts = Counter(stems.values())
    return {player: stem for player, stem in stems.items() if counts[stem] == 1}


def placeholder_bindings(rows, active, identities, portraits, webps):
    stems = roster_stems(identities)
    by_stem = defaultdict(list)
    for file in webps:
        if match := WEBP_PATH.fullmatch(f'CROSS/LIVE/{file.name}'):
            by_stem[match[1]].append((file, int(match[2])))
    result = {}
    for row in rows:
        uuid, player = row.get('uuid') or '', row.get('roster_player_id') or ''
        if (row.get('series') != 'Live' or row.get('art_source') != 'publisher_placeholder'
                or not UUID.fullmatch(uuid) or not player.isdecimal() or (active is not None and uuid not in active)):
            continue
        alias = LIVE_TEX_ALIASES.get(uuid)
        if alias is not None and alias[0] == player and (binding := portraits.binding(alias[1])) is not None:
            result[uuid] = binding
            continue
        stem = stems.get(int(player))
        if stem is None:
            continue
        if binding := portraits.binding(stem):
            result[uuid] = binding
        elif len(by_stem[stem]) == 1:
            file, identifier = by_stem[stem][0]
            if 0 < identifier <= 0x7fffffff:
                try:
                    with file.open('rb') as stream:
                        if is_webp(stream.read(MAX_ZIP + 1)):
                            result[uuid] = Binding(stem, identifier, 0)
                except OSError:
                    continue
    return result


def live_roster_bindings(roster, rows, bindings, portraits):
    roster = tuple(roster)
    by_player = defaultdict(list)
    for row in rows:
        player = row.get('roster_player_id') or ''
        if row.get('series') == 'Live' and player.isascii() and player.isdecimal():
            binding = bindings.get(row['uuid'])
            if binding is not None:
                by_player[int(player)].append(binding)

    stems = roster_stems(roster)
    result = {}
    for card in roster:
        player = card.player_id
        stem = stems.get(player)
        options = by_player[player]
        native = portraits.binding(stem) if stem is not None else None
        if native is not None:
            result[player] = native
        elif options:
            result[player] = min(options, key=lambda art: (art.border_style, art.id is not None))
    return result


def packed_archive(path, packed, binding):
    """A card's packed picture as the game keeps it: one file in a ZIP, under the name that the game looks for."""
    if path.stat().st_size > MAX_ZIP:
        raise ValueError('oversize texture archive')
    data = path.read_bytes()
    webp = read_texture_webp(data, packed)
    return data if binding == packed else texture_archive(binding.name, webp)


def dated_files(folder):
    """Name -> (size, date) of the files in a folder. On Windows the folder itself says it, so none is opened."""
    with os.scandir(folder) as entries:
        found = [(entry.name, entry.stat(follow_symlinks=False)) for entry in entries
                 if entry.is_file(follow_symlinks=False)]
    return {name: (info.st_size, info.st_mtime_ns) for name, info in found}


class TextureCache:
    """The pictures that the game has downloaded, and its list of them (profile/cache/0). The game reads both as it
    starts, so they are complete before the server says that it is ready. For that the game waits 30 seconds
    (packages.c), and reading all pictures takes as long on a PC that was just switched on: only new ones are read."""

    def __init__(self, folder):
        self.index, self.folder = folder / 'TEXTURE_CACHE.XML', folder / 'UI_DOWNLOAD'
        if any(path.is_symlink() or path.is_junction() for path in (folder, self.folder, self.index)):
            raise ValueError('linked texture cache')
        self.folder.mkdir(parents=True, exist_ok=True)
        try:
            rows = ET.parse(self.index).getroot().findall('file')
        except (FileNotFoundError, ET.ParseError):
            rows = []
        self.rows = {row.get('name'): (row.get('id'), row.get('md5')) for row in rows}
        self.files = {name.upper(): found for name, found in dated_files(self.folder).items()}
        self.before, self.written = dict(self.rows), 0

    def keep(self, names):
        """Drop all other pictures: the game sees no more than NATIVE_CACHE_SLOTS files."""
        for file in self.files.keys() - {cache_filename(name) for name in names}:
            with contextlib.suppress(OSError):
                (self.folder / file).unlink()
        self.rows = {name: self.rows[name] for name in names if name in self.rows}

    def find(self, name, identifier, size, *, date=0, checksum=None):
        """The MD5 of a picture that is there with this number and size, since `date` or with this `checksum`."""
        number, md5 = self.rows.get(name, (None, None))
        there, written = self.files.get(cache_filename(name), (None, 0))
        current = number == str(identifier) and there == size and written >= date and checksum in (None, md5)
        return md5 if current else None

    def put(self, name, identifier, data):
        write_atomic(self.folder / cache_filename(name), data)
        self.rows[name] = str(identifier), hashlib.md5(data, usedforsecurity=False).hexdigest()
        self.written += 1
        return self.rows[name][1]

    def close(self):
        """Write the list, after the pictures in it."""
        if self.rows != self.before:
            files = ET.Element('files')
            for name, (identifier, md5) in self.rows.items():
                ET.SubElement(files, 'file', name=name, id=identifier, md5=md5)
            write_atomic(self.index, ET.tostring(files, encoding='utf-8', xml_declaration=True))


@dataclass
class ArtBundle:
    bindings: dict
    textures: str = ''
    count: int = 0          # pictures in the cache and in `textures`
    late: int = 0           # left for the next start, for want of time
    over: int = 0           # left out: more than the game keeps
    roster_bindings: dict = field(default_factory=dict)
    display_bindings: dict = field(default_factory=dict)
    mounted_rewards: MountedRewardArt | None = None

    @classmethod
    def load(cls, root, cache, *, app0=None, coverage=COVERAGE, active=None, roster=(), identities=(),
             display_only=(), port=10443, log=print, extra_textures=(), names=None, until=None):
        """The packed pictures in `root`, put into the game's cache. `names`: the names that the game looks for, by
        card, the most important first. `until`: the time.monotonic() after which no more are read."""
        portraits = MountedPortraits(app0) if app0 is not None else None
        rows = read_coverage(coverage)
        bindings = native_bindings(app0, rows, active, portraits) if portraits is not None else {}
        bundle = cls(bindings)
        if portraits is not None and display_only:
            bundle.display_bindings = native_bindings(app0, rows, display_only, portraits, require_roster=False)
        webps = list((app0 / 'CROSS' / 'LIVE').glob('*.WEBP')) if app0 is not None else []
        if portraits is not None:
            bundle.mounted_rewards = MountedRewardArt(portraits, webps)
        hashes = {texture_hash(path.stem) for path in webps if path.stem.isascii()}
        if portraits is not None and identities:
            bindings.update(placeholder_bindings(rows, active, identities, portraits, webps))

        names, files, cards, extras = names or {}, dated_files(root), {}, []
        order = {uuid: place for place, uuid in enumerate(names)}
        for file in sorted((file for file in files if file.endswith('.zip')),
                           key=lambda file: (order.get(file[:32], len(order)), file)):
            live_portrait = file.endswith('-live.zip')
            uuid = file.removesuffix('.zip').removesuffix('-live')
            if uuid in bindings or uuid in cards or (active is not None and uuid not in active):
                continue
            try:
                packed = binding = web_binding(uuid, live_portrait=live_portrait)
                if not live_portrait and texture_hash(names.get(uuid, packed).name) not in hashes:
                    binding = names.get(uuid, packed)       # with another name the menus still show it
                if texture_hash(binding.name) in hashes:
                    raise ValueError('duplicate native texture hash')
            except ValueError as error:
                log(f'card art skipped {file}: {error}')
                continue
            hashes.add(texture_hash(binding.name))
            cards[uuid] = file, packed, binding
        for name, identifier, webp in extra_textures:
            try:
                if texture_hash(name) in hashes:
                    raise ValueError('duplicate texture hash')
                extras.append((name, identifier, texture_archive(name, webp)))
            except ValueError as error:
                log(f'local texture skipped {name}: {error}')
                continue
            hashes.add(texture_hash(name))
        room = NATIVE_CACHE_SLOTS - len(extras)
        bundle.over = max(0, len(cards) - room)
        cards = dict(list(cards.items())[:room])
        cache.keep([name for name, _, _ in extras] + [binding.name for _, _, binding in cards.values()])

        textures = ET.Element('textures')

        def listed(name, identifier, md5):
            ET.SubElement(textures, 'texture', name=name, id=str(identifier), md5=md5,
                          content_url=f'https://localhost:{port}{ROUTE}{name}-{md5}.zip')

        for name, identifier, data in extras:
            md5 = hashlib.md5(data, usedforsecurity=False).hexdigest()
            listed(name, identifier, cache.find(name, identifier, len(data), checksum=md5)
                   or cache.put(name, identifier, data))
        for uuid, (file, packed, binding) in cards.items():
            size, date = files[file]
            size += 2 * (len(binding.name) - len(packed.name))          # the ZIP has the name twice
            md5 = cache.find(binding.name, binding.id, size, date=date)
            if md5 is None and until is not None and time.monotonic() > until:
                bundle.late += 1
                continue
            try:
                md5 = md5 or cache.put(binding.name, binding.id, packed_archive(root / file, packed, binding))
            except (BadZipFile, OSError, RuntimeError, ValueError) as error:
                log(f'card art skipped {file}: {error}')
                continue
            listed(binding.name, binding.id, md5)
            bindings[uuid] = binding
        cache.close()
        bundle.count = len(textures)
        if bundle.count:
            bundle.textures = ET.tostring(textures, encoding='unicode')
        if portraits is not None:
            bundle.roster_bindings = live_roster_bindings(roster, rows, bindings, portraits)
        return bundle


def cached_publisher_face(art_root, manifest, uuid):
    name = f'{uuid}.webp'
    data = (art_root / name).read_bytes()
    record = manifest[name]
    if len(data) != record['size'] or digest(data) != record['sha256']:
        raise ValueError(f'publisher cache checksum mismatch for {uuid}')
    return data


def package_live_portraits(output, app0, rows, manifest, size, *, art_root=ART_ROOT):
    from PIL import Image

    by_uuid = {row['uuid']: row for row in rows}
    total = 0
    for uuid, choice in LIVE_PORTRAITS.items():
        target = by_uuid[uuid]
        donor = by_uuid[choice.donor]
        if (target['series'] != 'Live' or target['art_source'] != 'publisher_placeholder'
                or not target.get('roster_player_id') or target['roster_player_id'] != donor.get('roster_player_id')
                or donor.get('shared_publisher_base') != '0'):
            raise ValueError(f'Live art identity or source changed for {uuid}')
        if choice.mounted:
            path = donor['disc_path']
            if donor['art_source'] != 'disc_face' or not WEBP_PATH.fullmatch(path):
                raise ValueError(f'expected a mounted WebP donor for {uuid}')
            with (app0 / path).open('rb') as file:
                data = file.read(MAX_ZIP + 1)
        else:
            data = cached_publisher_face(art_root, manifest, choice.donor)
        if not is_webp(data) or len(data) > MAX_ZIP:
            raise ValueError(f'invalid Live art donor for {uuid}')
        with Image.open(io.BytesIO(data)) as source:
            if source.size != choice.dimensions or source.n_frames != 1:
                raise ValueError(f'Live art donor geometry changed for {uuid}')
            asset = source.crop(choice.crop).convert('RGB').resize((size, size), Image.Resampling.LANCZOS)
        webp = io.BytesIO()
        asset.save(webp, 'WEBP', quality=88, method=4)
        total += package_card(output, uuid, webp.getvalue(), live_portrait=True)
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('uuids', metavar='uuid', nargs='*')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fallbacks', action='store_true', help='package all playable website fallbacks')
    mode.add_argument('--live-portraits', action='store_true', help='package reviewed Live portraits from local assets')
    parser.add_argument('--app0', type=Path, help='check the mount or load a reviewed Live portrait donor')
    parser.add_argument('--size', type=int, choices=(256, 512), default=256)
    args = parser.parse_args()
    if sum((args.fallbacks, args.live_portraits, bool(args.uuids))) != 1:
        parser.error('choose --fallbacks, --live-portraits or one or more card UUIDs')
    if args.live_portraits and args.app0 is None:
        parser.error('--live-portraits requires --app0')
    if args.live_portraits:
        manifest = json.loads((ART_ROOT / 'manifest.json').read_bytes())['files']
        total = package_live_portraits(args.output, args.app0, read_coverage(COVERAGE), manifest, args.size)
        print(f'Packaged {len(LIVE_PORTRAITS)} Live portraits at {args.size} x {args.size} ({total} ZIP bytes).')
        return
    uuids = fallback_uuids(app0=args.app0) if args.fallbacks else args.uuids
    if not uuids:
        parser.error('the card coverage index contains no website fallbacks')
    manifest = json.loads((ART_ROOT / 'manifest.json').read_bytes())['files']
    total = 0
    args.output.mkdir(parents=True, exist_ok=True)
    for uuid in uuids:
        web_binding(uuid)
        data = cached_publisher_face(ART_ROOT, manifest, uuid)
        texture = publisher_texture(uuid, data, size=args.size)
        write_atomic(args.output / f'{uuid}.zip', texture)
        total += len(texture)
    print(f'Packaged {len(uuids)} card textures at {args.size} x {args.size} ({total} ZIP bytes).')


if __name__ == '__main__':
    main()
