# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Files the games and mods keep packed in data/packs - read the way the engines read them (facts only, no code copied):

- Medieval II's and REX's / M2EX's '.pack' version 3: a header ('PACK', version 0x00030000, files, name table bytes,
  chunks), each file's place in the name table, a size for every 64 KB chunk, then the name table (offset, first
  chunk, size, stored size, name); a chunk is LZO1X compressed, or stored as it is when its stored size is 64 KB
  (the file's last chunk: its own size);
- '.pack' version 4 (REX / M2EX's own, for packs over 4 GB): the same header with flags 0, the places, then the
  records (64-bit offset, size, stored size, codec 0 stored / 2 zstd, name) - one zstd frame a file;
- Rome's '.pak' ('PAK0'): wide names, each file's end offset, the files as they are.
Names are folded as the engines fold them: lower case, '/'.

A pack is read only to take one file out - into a folder of the system's temporary files, kept for the next time
(the same pack, the same date: the same copy)."""

import ctypes
import ctypes.util
import os
import shutil
import struct
import tempfile
import zlib

CHUNK = 1 << 16
V3, V4 = 0x00030000, 0x00040000

_index = {}                                       # pack path -> (mtime, {name: entry})


def lzo1x_decompress(src, size):
    """One LZO1X chunk -> its `size` bytes; ValueError for a broken one. Written from the description of the stream in
    the Linux documentation (Documentation/staging/lzo.rst, version 0 of the stream), not from an unpacker's code.
    The chunk is a row of steps: repeat some bytes already written, then take some new ones."""
    out, at = bytearray(), 0

    def byte():
        nonlocal at
        if at >= len(src):
            raise ValueError("LZO: the data is cut")
        at += 1
        return src[at - 1]

    def number(code, bits):
        """The low `bits` of the code; zero there: 255 for each zero byte that follows, then the first other byte."""
        most = (1 << bits) - 1
        if code & most:
            return code & most
        n = most
        while (b := byte()) == 0:
            n += 255
        return n + b

    def step(fresh):
        """(bytes to repeat, from how far back, new bytes) or None at the end mark; `fresh`: the new bytes of the step
        before - the codes 0 to 15 mean something else after none, after one to three and after more."""
        code = byte()
        if code < 16 and fresh == 0:
            return 0, 0, 3 + number(code, 4)
        if code < 16:
            back = (byte() << 2) + (code >> 2) + 1
            return (2, back, code & 3) if fresh < 4 else (3, back + 2048, code & 3)
        if code < 64:
            n = 2 + number(code, 3 if code < 32 else 5)
            far = byte() + (byte() << 8)
            if code >= 32:
                return n, (far >> 2) + 1, far & 3
            more = ((code & 8) << 11) + (far >> 2)
            return (n, 16384 + more, far & 3) if more else None
        back = (byte() << 3) + ((code >> 2) & 7) + 1
        return (3 + ((code >> 5) & 1) if code < 128 else 5 + ((code >> 5) & 3)), back, code & 3

    if src and src[0] > 17:                       # a first byte above 17: new bytes only
        now = 0, 0, byte() - 17
    else:
        now = step(0)
    while now:
        n, back, fresh = now
        if len(out) + n + fresh > size:
            raise ValueError("LZO: more than %d bytes" % size)
        if n:
            start = len(out) - back
            if start < 0:
                raise ValueError("LZO: a repeat from before the start")
            piece = out[start:start + n]          # shorter than n: it runs into the bytes it writes, they come again
            out += (piece * (n // len(piece) + 1))[:n]
        if at + fresh > len(src):
            raise ValueError("LZO: the data is cut")
        out += src[at:at + fresh]
        at += fresh
        now = step(fresh)
    if len(out) != size:
        raise ValueError("LZO: %d bytes made, %d expected" % (len(out), size))
    return bytes(out)


def _zstd_lib():
    for name in ("zstd", "libzstd"):
        found = ctypes.util.find_library(name)
        if found:
            try:
                lib = ctypes.CDLL(found)
                lib.ZSTD_decompress.restype = ctypes.c_size_t
                lib.ZSTD_decompress.argtypes = (ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t)
                lib.ZSTD_isError.restype = ctypes.c_uint
                lib.ZSTD_isError.argtypes = (ctypes.c_size_t,)
                return lib
            except (OSError, AttributeError):
                continue
    return None


def zstd_decompress(frame, size):
    """One zstd frame -> size bytes: Python's own zstd (3.14), the zstandard package (the exe has it), or the
    system's libzstd; ValueError when none is there."""
    try:
        from compression import zstd
        return zstd.decompress(frame)
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdDecompressor().decompress(frame, max_output_size=size)
    except ImportError:
        pass
    lib = _zstd_lib()
    if lib is None:
        raise ValueError("no zstd here to open this pack (version 4)")
    buf = ctypes.create_string_buffer(max(size, 1))
    got = lib.ZSTD_decompress(buf, size, frame, len(frame))
    if lib.ZSTD_isError(got) or got != size:
        raise ValueError("zstd: the file did not unpack")
    return buf.raw[:size]


def fold(name):
    return name.replace("\\", "/").lower()


def read_index(path):
    """{folded name: entry} of a .pack / .pak (cached while the file stays the same); {} when it is none."""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    got = _index.get(path)
    if got and got[0] == mtime:
        return got[1]
    out = {}
    try:
        with open(path, "rb") as f:
            magic = f.read(4)
            if magic == b"PACK":
                out = _pack_index(f, path)
            elif magic == b"PAK0":
                out = _pak_index(f)
    except (OSError, struct.error, ValueError):
        out = {}
    # a mod's own pack names its files from the game's folder - 'hlr/data/terrain/...' (HLR's
    # hlr_visual_textures.pack, the tester's index): each also under 'data/...', as the mod reads it (the 3D map found
    # none of HLR's grounds and figures' textures in it - white models)
    for name in [n for n in out if not n.startswith("data/")]:
        head, sep, rest = name.partition("/data/")
        if sep and "/" not in head and ("data/" + rest) not in out:
            out["data/" + rest] = out[name]
    _index[path] = (mtime, out)
    return out


def _pack_index(f, path):
    version, files, names_size, chunks = struct.unpack("<4I", f.read(16))
    if version not in (V3, V4) or (version == V4 and chunks):
        return {}
    places = struct.unpack("<%dI" % files, f.read(4 * files))
    sizes = struct.unpack("<%dI" % chunks, f.read(4 * chunks)) if version == V3 else ()
    table = f.read(names_size)
    fixed = 17 if version == V4 else 16
    out = {}
    for off in places:
        end = table.index(b"\0", off + fixed)
        name = fold(table[off + fixed:end].decode("latin-1"))
        if version == V4:
            data, size, stored, codec = struct.unpack_from("<QIIB", table, off)
            out[name] = ("v4", data, size, stored, codec)
        else:
            data, first, size, stored = struct.unpack_from("<4I", table, off)
            n = (size - 1) // CHUNK + 1 if size else 0
            out[name] = ("v3", data, size, stored, sizes[first:first + n])
    return out


def rescope_pack(src, dst, old, new):
    """A copy of the .pack src written at dst with its files' names moved from '<old>/data/' to '<new>/data/' (a mod
    folder copied under another name: the game reads a mod's packs only under the mod's own folder). The files' bytes
    are copied as they are; only the name table changes, and every file's offset moves by its change of size. ->
    the number of names moved (0: nothing written - no name under old, or not a pack of version 3 / 4)."""
    head_old = (old.replace("\\", "/").strip("/").lower() + "/data/") if old else "data/"
    head_new = ((new.replace("\\", "/").strip("/") + "/data/") if new else "data/").encode("latin-1")
    with open(src, "rb") as f:
        if f.read(4) != b"PACK":
            return 0
        version, files, names_size, chunks = struct.unpack("<4I", f.read(16))
        if version not in (V3, V4) or (version == V4 and chunks):
            return 0
        places = struct.unpack("<%dI" % files, f.read(4 * files))
        sizes = f.read(4 * chunks) if version == V3 else b""
        table = f.read(names_size)
        if len(table) != names_size:
            raise ValueError("%s is cut short" % os.path.basename(src))
        data_at = f.tell()
        fixed = 17 if version == V4 else 16
        recs, changed = [], 0
        for off in places:
            end = table.index(b"\0", off + fixed)
            name = table[off + fixed:end]
            if fold(name.decode("latin-1")).startswith(head_old):
                name = head_new + name[len(head_old):]
                changed += 1
            recs.append((table[off:off + fixed], name))
        if not changed:
            return 0
        out, new_places = bytearray(), []
        for head, name in recs:
            new_places.append(len(out))
            out += head + name + b"\0"
        delta = len(out) - len(table)
        for pos in new_places:                  # each file's offset in the pack: its data comes later by delta
            if version == V4:
                struct.pack_into("<Q", out, pos, struct.unpack_from("<Q", out, pos)[0] + delta)
            else:
                struct.pack_into("<I", out, pos, struct.unpack_from("<I", out, pos)[0] + delta)
        part = dst + ".part"
        try:
            with open(part, "wb") as o:
                o.write(b"PACK" + struct.pack("<4I", version, files, len(out), chunks))
                o.write(struct.pack("<%dI" % files, *new_places))
                o.write(sizes)
                o.write(bytes(out))
                f.seek(data_at)
                shutil.copyfileobj(f, o, 1 << 20)
        except BaseException:               # a write that failed (disk full...) leaves no half pack in the mod
            try:
                os.remove(part)
            except OSError:
                pass
            raise
    try:
        os.replace(part, dst)
    except OSError:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return changed


def _pak_index(f):
    blob_len, count = struct.unpack("<2I", f.read(8))
    names = f.read(blob_len * 2).decode("utf-16-le").split("\0")[:count]
    ends = struct.unpack("<%dI" % count, f.read(4 * count))
    start = 12 + blob_len * 2 + 4 * count
    out = {}
    for name, end in zip(names, ends):
        out[fold(name)] = ("pak", start, end - start)
        start = end
    return out


def read_file(path, entry):
    """The bytes of one file of a pack (an entry of read_index)."""
    with open(path, "rb") as f:
        f.seek(entry[1])
        if entry[0] == "pak":
            return f.read(entry[2])
        if entry[0] == "v4":
            _, _, size, stored, codec = entry
            raw = f.read(stored)
            if codec == 0:
                return raw
            if codec == 2:
                return zstd_decompress(raw, size)
            raise ValueError("unknown codec %d" % codec)
        _, _, size, _, comp = entry
        out, left = [], size
        for c in comp:
            want = min(left, CHUNK)
            raw = f.read(c)
            out.append(raw if c == want else lzo1x_decompress(raw, want))
            left -= want
        return b"".join(out)


def packs(roots):
    """Every .pack / .pak the game reads beside these data folders (the mod's first): data/packs (REX / M2EX mods)
    and packs beside data (Medieval II's own <game>/packs). In one folder the .pack files go in REVERSE name order,
    as the engine mounts them ('reverse-alphabetically so override packs (sorting
    after data.pack) get higher priority'), then Rome's .pak in name order."""
    out = []
    for root in roots:
        for base in (root, os.path.dirname(os.path.abspath(root))):
            folder = next((os.path.join(base, d) for d in ("packs", "Packs", "PACKS")
                           if os.path.isdir(os.path.join(base, d))), None)
            if folder:
                names = os.listdir(folder)
                mine = sorted((n for n in names if n.lower().endswith(".pack")), key=str.lower, reverse=True)
                mine += sorted((n for n in names if n.lower().endswith(".pak")), key=str.lower)
                out += [os.path.join(folder, n) for n in mine if os.path.join(folder, n) not in out]
    return out


def in_packs(roots, rel):
    """Whether a pack the game reads beside these data folders holds data/<rel> (only the packs' indexes are read)."""
    key = fold(rel).lstrip("/")
    if key.startswith("data/"):
        key = key[5:]
    for pack in packs(roots):
        index = read_index(pack)
        if key in index or ("data/" + key) in index:
            return True
    return False


def unpacked(roots, rel):
    """A file under data/ taken out of the packs into the temporary folder (once): its path, or None when no pack
    holds it (or it does not open)."""
    key = fold(rel).lstrip("/")
    if key.startswith("data/"):
        key = key[5:]
    for pack in packs(roots):
        index = read_index(pack)
        entry = index.get(key) or index.get("data/" + key)
        if entry is None:
            continue
        tag = "%08x" % (zlib.crc32(("%s|%s" % (pack, os.path.getmtime(pack))).encode("utf-8")) & 0xffffffff)
        dest = os.path.join(tempfile.gettempdir(), "campaign_editor_packs", tag, *key.split("/"))
        if os.path.isfile(dest):
            return dest
        try:
            data = read_file(pack, entry)
        except (OSError, ValueError, IndexError, struct.error):
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest + ".part", "wb") as f:
            f.write(data)
        os.replace(dest + ".part", dest)
        return dest
    return None


__all__ = ["lzo1x_decompress", "zstd_decompress", "read_index", "read_file", "packs", "unpacked", "fold"]
