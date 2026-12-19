# same set polib unescapes: \\ \t \r \n \v \b \f "
_ESC = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t", "\v": "\\v", "\b": "\\b", "\f": "\\f"}


def po_escape(text: str) -> str:
    return "".join(_ESC.get(c, c) for c in text)
