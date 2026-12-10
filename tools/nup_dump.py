"""Read a .nup package (NX Package, https://github.com/a55uka/nup, SPEC.md 1.0): the unencrypted game, its updates and
DLC in one file, so no keys are needed. The setup (installer/steps.py) takes one in place of the base and update NSPs.

Usage:
    python -I tools/nup_dump.py GAME.nup [MORE.nup ...]                       list the packages
    python -I tools/nup_dump.py GAME.nup [MORE.nup ...] OUTDIR --extract-all [--progress] [--update VERSION]

--extract-all writes the base game's RomFS with the update's laid over it (a file of the update replaces the base's of
the same path, as the update's NCA does on the console) into OUTDIR/romfs, then OUTDIR/romfs.complete, like
tools/romfs_dump.py. Resumable the same way: a file is written to <name>.part and renamed when complete, complete files
are skipped. Every file is checked against the SHA-256 the package holds for it. --update picks the update version (the
newest by default). DLC packages are listed, not extracted: the port uses none.

No keys and no new packages: zstd comes from Python 3.14's compression.zstd (the release's bundled Python), else from
the zstandard package when installed.
"""
import argparse
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

MAGIC = b'NUP\x01'
TOC_MAGIC = b'TOC\x01'
NONE = 0xFFFFFFFF
KINDS = {0: 'base', 1: 'update', 2: 'addon', 3: 'addon_update', 4: 'system'}
CHUNK = 16 << 20


class NupError(ValueError):
    """The file is not a .nup, or it is damaged."""


def is_nup(path):
    try:
        with open(path, 'rb') as f:
            return f.read(4) == MAGIC
    except OSError:
        return False


def _zstd():
    """A function (compressed chunks) -> uncompressed chunks for one zstd frame."""
    try:
        from compression import zstd   # Python 3.14
        def frames(chunks):
            d = zstd.ZstdDecompressor()
            for c in chunks:
                out = d.decompress(c, max_length=CHUNK)
                while True:
                    if out:
                        yield out
                    if d.eof or d.needs_input:
                        break
                    out = d.decompress(b'', max_length=CHUNK)
        return frames
    except ImportError:
        pass
    try:
        import zstandard
    except ImportError:
        raise NupError('this Python cannot read zstd (it needs Python 3.14, or the zstandard package)') from None
    def frames(chunks):
        yield from zstandard.ZstdDecompressor().read_to_iter(_Chunks(chunks), read_size=CHUNK, write_size=CHUNK)
    return frames


class _Chunks:
    """A read() over an iterator of byte strings, for zstandard.read_to_iter."""
    def __init__(self, chunks):
        self.it, self.buf = iter(chunks), b''

    def read(self, n):
        while len(self.buf) < n:
            nxt = next(self.it, None)
            if nxt is None:
                break
            self.buf += nxt
        out, self.buf = self.buf[:n], self.buf[n:]
        return out


class Package:
    def __init__(self, nup, index, rec):
        (self.title_id, self.root_dir, self.exefs_dir, self.romfs_dir, self.version, kind, self.flags,
         _r, _r2, self.meta_offset, self.meta_size) = rec
        self.nup, self.index = nup, index
        self.kind = KINDS.get(kind, str(kind))

    def files(self, sub):
        """{path relative to the exefs or romfs folder: file record} of this package's 'exefs' or 'romfs', {} without."""
        d = self.exefs_dir if sub == 'exefs' else self.romfs_dir
        return {} if d == NONE else self.nup.walk(d)

    def __repr__(self):
        return f'{self.kind} {self.title_id:016X} v{self.version}'


class Nup:
    """One .nup: its superblock and TOC (checked against the TOC's SHA-256), packages, tree and file contents."""
    def __init__(self, path):
        self.path = Path(path)
        self.f = open(path, 'rb')
        size = self.path.stat().st_size
        sb = self.f.read(0x80)
        if len(sb) < 0x80 or sb[:4] != MAGIC:
            raise NupError(f'{self.path.name} is not a .nup file')
        hsize, _hver, toc_off, toc_size = struct.unpack_from('<HHQQ', sb, 4)
        toc_hash = sb[0x18:0x38]
        blob_off, file_size, count, flags = struct.unpack_from('<QQII', sb, 0x38)
        if hsize < 0x80 or toc_off != hsize or blob_off % 16 or blob_off < toc_off + toc_size or file_size != size:
            raise NupError(f'{self.path.name}: the .nup header does not fit the file (cut short or damaged?)')
        if flags or count < 1:
            raise NupError(f'{self.path.name}: a .nup this reader does not know (flags {flags:#x})')
        self.f.seek(toc_off)
        toc = self.f.read(toc_size)
        if len(toc) != toc_size or hashlib.sha256(toc).digest() != toc_hash:
            raise NupError(f'{self.path.name}: its table of contents is damaged (SHA-256 mismatch)')
        if toc[:4] != TOC_MAGIC:
            raise NupError(f'{self.path.name}: no table of contents')
        tcount, ndirs, nfiles, pool_off, pool_size = struct.unpack_from('<IQQQQ', toc, 4)
        if tcount != count:
            raise NupError(f'{self.path.name}: package counts disagree')
        self.blob_off, self.size, self.toc = blob_off, size, toc
        pos = 0x30
        self.packages = [Package(self, i, struct.unpack_from('<QIIIIBBHIQI', toc, pos + i * 0x40))
                         for i in range(count)]
        pos += count * 0x40
        self.dirs = [struct.unpack_from('<IIII', toc, pos + i * 0x18) for i in range(ndirs)]
        pos += ndirs * 0x18
        self.files = []
        for i in range(nfiles):
            noff, nlen, fsize, eoff, esize = struct.unpack_from('<IIQQQ', toc, pos + i * 0x50)
            sha, codec = toc[pos + i * 0x50 + 0x20:pos + i * 0x50 + 0x40], toc[pos + i * 0x50 + 0x40]
            if codec not in (0, 1) or (esize and (eoff < blob_off or eoff + esize > size)) or \
                    (codec == 0 and esize != fsize):
                raise NupError(f'{self.path.name}: file record {i} is damaged or uses an unknown codec ({codec})')
            self.files.append((noff, nlen, fsize, eoff, esize, sha, codec))
        pos += nfiles * 0x50
        self.children_off = pos
        self.ndirs = ndirs
        if pool_off + pool_size > len(toc):
            raise NupError(f'{self.path.name}: its string pool lies outside the table of contents')
        self.pool = toc[pool_off:pool_off + pool_size]
        for p in self.packages:
            for d in (p.root_dir, p.exefs_dir, p.romfs_dir):
                if d != NONE and d >= ndirs:
                    raise NupError(f'{self.path.name}: package {p.index} points outside the tree')

    def name(self, off, length):
        if off + length > len(self.pool):
            raise NupError(f'{self.path.name}: a name lies outside the string pool')
        n = self.pool[off:off + length].decode('utf-8')
        if not n or n in ('.', '..') or '/' in n or '\\' in n or '\0' in n:
            raise NupError(f'{self.path.name}: a file name that is not a plain name: {n!r}')
        return n

    def walk(self, d, prefix='', depth=0):
        if depth > 64:
            raise NupError(f'{self.path.name}: its tree is too deep')
        out = {}
        _noff, _nlen, first, count = self.dirs[d]
        for slot in range(first, first + count):
            (node,) = struct.unpack_from('<I', self.toc, self.children_off + slot * 4)
            if node < self.ndirs:
                n = self.dirs[node]
                out.update(self.walk(node, prefix + self.name(n[0], n[1]) + '/', depth + 1))
            else:
                rec = self.files[node - self.ndirs]
                out[prefix + self.name(rec[0], rec[1])] = rec
        return out

    def chunks(self, rec):
        """The uncompressed contents of a file record, in pieces."""
        _noff, _nlen, size, eoff, esize, _sha, codec = rec

        def stored():
            pos = 0
            while pos < esize:
                self.f.seek(eoff + pos)
                b = self.f.read(min(CHUNK, esize - pos))
                if not b:
                    raise NupError(f'{self.path.name} is cut short')
                pos += len(b)
                yield b
        if not size:
            return iter(())
        return stored() if codec == 0 else _zstd()(stored())

    def read(self, rec):
        """A whole (small) file, checked against its SHA-256."""
        data = b''.join(self.chunks(rec))
        if len(data) != rec[2] or hashlib.sha256(data).digest() != rec[5]:
            raise NupError(f'{self.path.name}: a file in it is damaged (SHA-256 mismatch)')
        return data


def packages(paths):
    """Every package of the .nup files given, in order."""
    return [p for path in paths for p in Nup(path).packages]


def game(paths, base_title, update_versions=None, update=None):
    """(base package, update package or None) of the game with base_title in the .nup files given. The update is the
    one with version `update`, else the newest of update_versions (when given), else the newest."""
    pk = packages(paths)
    base = next((p for p in pk if p.kind == 'base' and p.title_id == base_title), None)
    ups = [p for p in pk if p.kind == 'update' and p.title_id in (base_title, base_title + 0x800)]
    if update is not None:
        ups = [p for p in ups if p.version == update]
    elif update_versions:
        ups = [p for p in ups if p.version in update_versions] or ups
    return base, max(ups, key=lambda p: p.version, default=None)


def romfs_files(base, upd):
    """{path: (package, record)}: the base's RomFS with the update's laid over it."""
    out = {k: (base, r) for k, r in base.files('romfs').items()} if base else {}
    if upd:
        out.update({k: (upd, r) for k, r in upd.files('romfs').items()})
    return out


def extract_romfs(files, out, progress=False):
    """Write files into out/romfs, then out/romfs.complete (tools/romfs_dump.py does the same for NSPs)."""
    try:
        from romfs_dump import finish_part   # its retries for a scanner holding the file (issue #24)
    except ImportError:   # numpy or lz4 missing: this path needs neither
        import os
        finish_part = os.replace
    total = sum(r[2] for _, r in files.values())
    done_bytes, at, done, skipped = 0, 0.0, 0, 0

    def tick(force=False):
        nonlocal at
        now = time.monotonic()
        if progress and (force or now - at >= 0.5):
            at = now
            print(f'progress {done_bytes} {total}', flush=True)

    root = out / 'romfs'
    for path, (pkg, rec) in sorted(files.items(), key=lambda kv: (kv[1][0].nup.path, kv[1][1][3])):
        size = rec[2]
        dst = root / path
        if dst.is_file() and dst.stat().st_size == size:
            skipped += 1
            done_bytes += size
            tick()
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        part = dst.with_name(dst.name + '.part')
        h, n = hashlib.sha256(), 0
        with open(part, 'wb') as w:
            for b in pkg.nup.chunks(rec):
                w.write(b)
                h.update(b)
                n += len(b)
                done_bytes += len(b)
                tick()
        if n != size or h.digest() != rec[5]:
            part.unlink(missing_ok=True)
            raise NupError(f'{pkg.nup.path.name}: {path} is damaged in the .nup (SHA-256 mismatch). Make the .nup again.')
        finish_part(part, dst)
        done += 1
    tick(force=True)
    print('extracted', done, 'files;', skipped, 'were already complete')
    missing = [p for p, (_, r) in files.items() if not ((root / p).is_file() and (root / p).stat().st_size == r[2])]
    if missing:
        raise NupError(f'{len(missing)} files missing or short, e.g. {missing[0]}: not marking complete')
    marker = out / 'romfs.complete'   # the runtime mounts the directory only once this marker is there
    marker.write_text(json.dumps({'file_count': len(files), 'total_bytes': total}) + '\n')
    print('RomFS complete:', marker)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('paths', nargs='+', help='the .nup files, then OUTDIR with --extract-all')
    ap.add_argument('--extract-all', action='store_true')
    ap.add_argument('--progress', action='store_true', help="print 'progress <bytes done> <bytes total>' lines")
    ap.add_argument('--title', default='0100AA7024094000', help='the base title id (default: MLB The Show 26)')
    ap.add_argument('--update', type=int, help='the update version to lay over the base (default: the newest)')
    a = ap.parse_args()
    try:
        if not a.extract_all:
            for p in packages(a.paths):
                print(f'{p.nup.path.name}: {p}, {len(p.files("exefs"))} ExeFS files, {len(p.files("romfs"))} RomFS files')
            return
        if len(a.paths) < 2:
            ap.error('--extract-all needs OUTDIR after the .nup files')
        *nups, out = a.paths
        base, upd = game(nups, int(a.title, 16), update=a.update)
        if base is None:
            raise NupError(f'no base game {a.title} in {", ".join(Path(n).name for n in nups)}')
        print(f'base: {base}; update: {upd or "none"}', flush=True)
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        extract_romfs(romfs_files(base, upd), out, a.progress)
    except NupError as e:
        raise SystemExit(str(e))


if __name__ == '__main__':
    main()
