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
