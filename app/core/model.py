import unicodedata
from dataclasses import dataclass

COLUMNS = ("Namespace", "Key", "Source", "Translation", "SourceLocation")


@dataclass
class Row:
    namespace: str
    key: str
    source: str
    translation: str
    location: str = ""

    def ident(self):
        return f"{self.namespace},{self.key}"

    def to_dict(self):
        return {"namespace": self.namespace, "key": self.key, "source": self.source,
                "translation": self.translation, "location": self.location}


def issue(code, message, keys=()):
    keys = list(keys)
    return {"code": code, "message": message, "count": len(keys), "keys": keys[:10]}


def has_unsafe_chars(s) -> bool:
    """Control chars (tab excepted) and line/paragraph separators: they break line-based PO output."""
    return any((unicodedata.category(c) == "Cc" and c != "\t") or c in "\u2028\u2029" for c in s)
