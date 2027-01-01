# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The editor's license (LICENSE): shown on the first start with 'I accept' / 'Quit' (gui_eula) and always in
Tools > License. The text inside the exe is the one beside the code, so the window and the page on GitHub say the
same; a copy is built into the program too (licensetext), for a build without the file. A changed text is asked
again: the settings keep a short fingerprint of the text that was accepted."""

import hashlib
import os

from . import bundle, settings

KEY = "license_accepted"
FILES = ("LICENSE", "THIRD-PARTY-NOTICES")


def path(name="LICENSE"):
    """LICENSE (or THIRD-PARTY-NOTICES): inside the exe beside the program's files, else the repo's root."""
    base = bundle.files_dir()
    if base:
        return os.path.join(base, name)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), name)


def read(name="LICENSE"):
    """The text of LICENSE (or THIRD-PARTY-NOTICES): the file beside the program, else - for LICENSE - the copy built
    into the program, so the first-start window is never skipped for a missing file. LICENSE comes with NOTICE (the
    additional terms) above it, as one text."""
    try:
        texts = []
        for part in (("NOTICE", "LICENSE") if name == "LICENSE" else (name,)):
            with open(path(part), encoding="utf-8") as fh:
                texts.append(fh.read())
        return "\n".join(texts)
    except OSError:
        if name != "LICENSE":
            raise
        from .licensetext import LICENSE
        return LICENSE


def fingerprint(text):
    """Twelve hex digits of the text, line ends left out (a checkout on Windows turns \\n into \\r\\n)."""
    body = text.replace("\r\n", "\n").strip().encode("utf-8")
    return hashlib.sha1(b"ce-1444-325457102:" + body).hexdigest()[:12]


def accepted(text):
    return settings.get(KEY) == fingerprint(text)


def accept(text):
    settings.put(KEY, fingerprint(text))

