# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Reading and writing the game's text files without changing their encoding.

Rome: Total War data files come in two flavours:
  * descr_*/export_* files: single-byte text (ASCII / Windows-1252), CRLF or LF;
  * data/text/*.txt string tables: UTF-16 LE with a BOM, usually CRLF;
  * REX's data/text/english/*.txt: UTF-8 without a BOM.

A TextFile splits on "\\n" only, so every line keeps its own "\\r" (some files
mix CRLF and LF). Writing joins with "\\n" again: an untouched line, and the
file as a whole when nothing changed, stays byte-identical.

Lines handed out by .text(i) have the "\\r" removed; lines added through
.make(text) get the file's usual ending.
"""

import codecs
import os
import stat
import threading
import time


class WriteError(OSError):
    """A file the system would not let the tool write, said in plain words."""


class NotWritten(WriteError):
    """Not an error: the modder chose not to write here (e.g. 'make my own mod folder first') - nothing was written."""


def make_writable(path):
    """Take a file's read-only mark off (Windows' Read-only box; mods unpacked from some archives or copied from a
    disc carry it, and Windows then refuses to replace or remove the file). True when it was read-only."""
    try:
        mode = os.stat(path).st_mode
    except OSError:
        return False
    if mode & stat.S_IWRITE:
        return False
    try:
        os.chmod(path, mode | stat.S_IWRITE)
    except OSError:
        return False
    return True


def readonly(path):
    """True when an existing file carries the read-only mark."""
    try:
        return not os.stat(path).st_mode & stat.S_IWRITE
    except OSError:
        return False


def refused(path, err):
    """Plain words for a file the system would not let the tool write or remove."""
    where = os.path.abspath(path)
    tips = ["close the game and any program that has the file open (a text editor, a pack tool, an antivirus "
            "scan, a cloud folder such as OneDrive syncing it)"]
    if "program files" in where.lower():
        tips.append("the game lies under Program Files, where Windows lets only an administrator write - start "
                    "the editor with 'Run as administrator' or move the game's library out of Program Files")
    return "%s could not be written - the system refused (%s). Try: %s; then Apply again." % (
        where, getattr(err, "strerror", None) or err, "; or ".join(tips))


WIN_DISK_FULL = (112, 39)               # ERROR_DISK_FULL, ERROR_HANDLE_DISK_FULL
WIN_TOO_LONG = (206,)                    # ERROR_FILENAME_EXCED_RANGE
WIN_REFUSED = (5, 32, 33)                # access denied, in use by another program, locked
WIN_MAX_PATH = 259


def plain(path, err):
    """Plain words for a file the system would not write, or None when the error is not one of those known: refused
    (read-only, held by a program, no rights), the disk full, a path longer than Windows takes."""
    import errno
    code, win = getattr(err, "errno", None), getattr(err, "winerror", None)
    where = os.path.abspath(path)
    if code == errno.ENOSPC or win in WIN_DISK_FULL:
        drive = os.path.splitdrive(where)[0] or os.path.dirname(where)
        return ("%s could not be written - the disk is full (%s). Free some room on %s, then Apply again."
                % (where, getattr(err, "strerror", None) or err, drive))
    too_long = ("%s could not be written - the path is too long for the system (%d characters; Windows takes 260). "
                "Move the game or the mod into a shorter folder (like C:\\Games), then Apply again."
                % (where, len(where)))
    if code == errno.ENAMETOOLONG or win in WIN_TOO_LONG:
        return too_long
    if isinstance(err, PermissionError) or win in WIN_REFUSED or code in (errno.EACCES, errno.EPERM):
        return refused(path, err)
    if os.name == "nt" and len(where) > WIN_MAX_PATH:  # long paths off: Windows says 'path not found' (WinError 3)
        return too_long
    return None


def _retrying(do, path):
    """Run do() (a replace or a remove of path); when the system refuses: take the read-only mark off and try again,
    and wait a little for a program that holds the file for a moment (about 2.5 s in all). Raises WriteError."""
    last = None
    for wait in (0, 0.1, 0.2, 0.4, 0.8, 1.0):
        if wait:
            time.sleep(wait)
        try:
            return do()
        except PermissionError as e:              # WinError 5 (access denied) / 32 (in use) / EACCES / EPERM
            last = e
            make_writable(path)
        except OSError as e:
            if getattr(e, "winerror", None) in (5, 32, 33):
                last = e
                continue
            raise
    raise WriteError(refused(path, last)) from last


def replace_file(path, data):
    """Write data as the file path: into a temp file beside it, then renamed over the old file - a new file, never
    written into the old one (in a mod made of hard links the old file may be shared with the base mod). A file
    marked read-only is made writable; a file held by another program for a moment is tried again. Raises
    WriteError in plain words when the system still refuses; the temp file never stays behind."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".CampaignEditor_tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        _retrying(lambda: os.replace(tmp, path), path)
    except WriteError:
        raise
    except OSError as e:                          # the temp file itself refused (no rights, disk full, path too long)
        words = plain(path, e)
        if words is None:
            raise
        raise WriteError(words) from e
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def remove_file(path):
    """Remove a file (a read-only one too); WriteError in plain words when the system refuses."""
    _retrying(lambda: os.remove(path), path)


def _utf8(data):
    """UTF-8 with no BOM: non-ASCII bytes that decode as UTF-8 (a Windows-1252 file
    almost never does - an accented letter alone is not a valid UTF-8 sequence)."""
    if max(data, default=0) < 0x80:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _language_table(path):
    """A text table in a language folder (REX: data/text/english/*.txt, UTF-8)."""
    parts = os.path.normcase(os.path.abspath(path or "")).replace("\\", "/").split("/")
    return len(parts) > 2 and parts[-1].endswith(".txt") and parts[-3] == "text"


_PARSED = {}
_PARSED_MAX = 1024
_PARSED_LOCK = threading.Lock()


def parsed_once(fn, f):
    """fn(f) for a loaded TextFile, kept while the file's text stays the same (the town window read the whole
    buildings and units files three times each time it opened). Keyed by the file's path and its text, not by the
    loaded object: every load gives a new object, and the deep Check reads each string table again for every faction
    (it ran for most of an hour on a big mod); many files kept, the oldest dropped first."""
    sig = hash("\n".join(f.raw))
    where = os.path.normcase(os.path.abspath(f.path)) if f.path else id(f)
    key = (fn.__module__, fn.__name__, where, sig)
    with _PARSED_LOCK:                  # the set-up check reads files beside the window: one at a time here
        got = _PARSED.pop(key, None)
        if got is not None:
            _PARSED[key] = got          # newest last
            return got[0]
    got = (fn(f),)                      # worked out outside the lock: the other thread is not held meanwhile
    with _PARSED_LOCK:
        _PARSED.pop(key, None)
        while len(_PARSED) >= _PARSED_MAX:
            del _PARSED[next(iter(_PARSED))]
        _PARSED[key] = got
    return got[0]


class TextFile:
    def __init__(self, path, raw_lines, encoding, bom):
        self.path = path
        self.raw = raw_lines            # lines including a trailing "\r" where the file had one
        self.encoding = encoding
        self.bom = bom
        crlf = sum(1 for l in raw_lines if l.endswith("\r"))
        self.cr = "\r" if crlf * 2 >= len(raw_lines) and crlf > 0 else ""

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return cls.from_bytes(path, f.read())

    @classmethod
    def from_bytes(cls, path, data):
        """A file's bytes (as on disk, or a plan's new content) read the way load() reads them."""
        bom = b""
        if data.startswith(codecs.BOM_UTF16_LE):
            encoding, bom, data = "utf-16-le", codecs.BOM_UTF16_LE, data[2:]
        elif data.startswith(codecs.BOM_UTF16_BE):
            encoding, bom, data = "utf-16-be", codecs.BOM_UTF16_BE, data[2:]
        elif data.startswith(codecs.BOM_UTF8):
            encoding, bom, data = "utf-8", codecs.BOM_UTF8, data[3:]
        elif len(data) > 1 and data[1:2] == b"\x00" and data[0:1] != b"\x00":
            encoding = "utf-16-le"
        elif _utf8(data) or (max(data, default=0) < 0x80 and _language_table(path)):
            # REX's data/text/english tables: UTF-8 without a BOM - one that is plain ASCII so far too (its credits,
            # date_format...: read as single-byte, a Cyrillic or Greek name typed in became '?')
            encoding = "utf-8"
        else:
            encoding = "latin-1"        # single-byte: a byte-exact round trip for any file
        return cls(path, data.decode(encoding).split("\n"), encoding, bom)

    # ---- access ----
    def __len__(self):
        return len(self.raw)

    def text(self, i):
        l = self.raw[i]
        return l[:-1] if l.endswith("\r") else l

    def texts(self):
        return [l[:-1] if l.endswith("\r") else l for l in self.raw]

    def make(self, text):
        """A new raw line with the file's usual ending."""
        return text + self.cr

    def set(self, i, text):
        """Replace line i's text, keeping its own ending."""
        cr = "\r" if self.raw[i].endswith("\r") else ""
        self.raw[i] = text + cr

    def insert(self, i, texts):
        self.raw[i:i] = [self.make(t) for t in texts]

    def insert_raw(self, i, raw_lines):
        self.raw[i:i] = list(raw_lines)

    def delete(self, start, end):
        del self.raw[start:end]

    # ---- output ----
    def dump(self):
        text = "\n".join(self.raw)
        try:
            return self.bom + text.encode(self.encoding)
        except UnicodeEncodeError:
            # a single-byte file (descr_strat, descr_names...) given a letter it cannot hold ('ė', 'ā' typed in a
            # name - reports R-20261018-308C60, R-20261020-6718BB): the nearest plain letter, as the game reads it
            return self.bom + plain_letters(text).encode(self.encoding, "replace")

    def unplain(self):
        """The letters this file cannot hold as typed (written as their nearest plain letter) - '' when none."""
        try:
            "\n".join(self.raw).encode(self.encoding)
            return ""
        except UnicodeEncodeError:
            return "".join(sorted({c for c in "\n".join(self.raw) if not _fits(c, self.encoding)}))

    def save(self, path=None):
        # a new file replaces the old one, never written into it: in a mod made
        # of hard links the old file may be shared with the base mod
        replace_file(path or self.path, self.dump())


def _fits(c, encoding):
    try:
        c.encode(encoding)
        return True
    except UnicodeEncodeError:
        return False


def plain_letters(text, encoding="latin-1"):
    """text with each letter a single-byte file cannot hold taken back to its plain letter ('ė' -> 'e', 'ā' -> 'a',
    'ł' -> 'l'); one with no plain form stays (encode then puts '?')."""
    import unicodedata
    extra = {"ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ı": "i", "ø": "o", "Ø": "O", "œ": "oe", "Œ": "OE", "ß": "ss"}
    out = []
    for c in text:
        if ord(c) < 128 or _fits(c, encoding):
            out.append(c)
            continue
        base = extra.get(c) or "".join(ch for ch in unicodedata.normalize("NFKD", c) if not unicodedata.combining(ch))
        out.append(base if base and all(_fits(ch, encoding) for ch in base) else c)
    return "".join(out)


def strip_comment(line):
    """The line without a ';' comment (the game's comment marker)."""
    i = line.find(";")
    return line if i < 0 else line[:i]


def tokens(line):
    """Whitespace/comma separated words of a line, comment removed."""
    return strip_comment(line).replace(",", " ").split()
