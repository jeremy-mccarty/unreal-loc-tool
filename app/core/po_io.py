import re
from datetime import datetime, timezone
from pathlib import Path

import polib

from app.core.atomic import atomic_write_text
from app.core.errors import LocError
from app.core.escape import po_escape
from app.core.model import Row, has_unsafe_chars, issue

_LOC = re.compile(r"^SourceLocation:[ \t]?(.*)$")   # one separator, as written by render_po; the rest is the value (polib drops trailing blanks)


_STR = r'"(?:[^"\\]|\\.)*"'
_LINE_OK = re.compile(rf'^(?:#.*|(?:msgctxt|msgid|msgid_plural|msgstr(?:\[\d+\])?)\s+{_STR}|{_STR})\s*$')


def _check_syntax(path):
    """polib silently blanks malformed strings (e.g. an unterminated msgid); reject them."""
    text = Path(path).read_text(encoding="utf-8-sig")
    for n, line in enumerate(text.split("\n"), 1):
        if line.strip() and not _LINE_OK.match(line.strip()):
            raise LocError("bad_format", f"{path}:{n}: malformed PO line: {line.strip()[:60]}")


def read_po(path):  # -> (rows, warnings)
    if not Path(path).is_file():
        raise LocError("not_found", f"file not found: {path}")
    try:
        _check_syntax(path)
        po = polib.pofile(str(path), encoding="utf-8-sig")
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise LocError("bad_format", f"{path}: {exc}") from exc
    rows, noctx, plural, fuzzy, bare, obsolete = [], [], [], [], [], []
    for e in po:
        if e.obsolete:
            obsolete.append(e.msgctxt or e.msgid)
            continue
        if e.msgctxt is None:
            ns, key = "", e.msgid
            noctx.append(key)
        elif "," in e.msgctxt:
            ns, key = e.msgctxt.split(",", 1)
        else:
            ns, key = "", e.msgctxt
            bare.append(key)
        loc = ""
        for line in (e.comment or "").split("\n"):
            m = _LOC.match(line.lstrip().rstrip("\r"))
            if m:
                loc = m.group(1)
        if not loc and e.occurrences:
            loc = " ".join(p if not n else f"{p}:{n}" for p, n in e.occurrences)
        tr = e.msgstr
        if e.msgid_plural:
            plural.append(f"{ns},{key}")
            tr = e.msgstr_plural.get(0, "")
        if "fuzzy" in e.flags:
            fuzzy.append(f"{ns},{key}")
        rows.append(Row(ns, key, e.msgid, tr, loc))
    warns = [issue(c, m, k) for c, m, k in (
        ("no_msgctxt", "entries without msgctxt: key taken from msgid", noctx),
        ("plural", "plural entries: only msgstr[0] kept", plural),
        ("fuzzy", "fuzzy entries kept as translated", fuzzy),
        ("msgctxt_no_namespace", "msgctxt without a comma: read as an empty namespace, written back as ',key'", bare),
        ("obsolete_dropped", "obsolete (#~) entries are not converted", obsolete)) if k]
    return rows, warns


def render_po(rows, language, project_name="Unreal Project", now=None) -> str:
    for r in rows:
        if r.key == "" or "," in r.namespace or any(has_unsafe_chars(v) for v in (r.namespace, r.key, r.location)):
            raise LocError("invalid_key", f"cannot write {r.ident()!r}: empty key, comma in namespace, "
                           "or control character/line break in namespace/key/location")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is not None:
        now = now.astimezone(timezone.utc)
    out = ['msgid ""', 'msgstr ""', f'"Project-Id-Version: {po_escape(project_name)}\\n"',
           '"Content-Type: text/plain; charset=UTF-8\\n"', '"Content-Transfer-Encoding: 8bit\\n"',
           f'"Language: {po_escape(language)}\\n"',
           f'"POT-Creation-Date: {now.strftime("%Y-%m-%d %H:%M+0000")}\\n"', ""]
    for r in rows:
        out.append(f"#. Key: {r.key}")
        if r.location:
            out += [f"#. SourceLocation: {r.location}", f"#: {r.location}"]
        out += [f'msgctxt "{po_escape(r.ident())}"', f'msgid "{po_escape(r.source)}"',
                f'msgstr "{po_escape(r.translation)}"', ""]
    return "\n".join(out) + "\n"


def write_po(path, rows, language, project_name="Unreal Project", now=None):
    text = render_po(rows, language, project_name, now)
    atomic_write_text(path, text, newline="\n")
