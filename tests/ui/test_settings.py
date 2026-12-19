from pathlib import Path

from app.ui import settings as st
from app.ui.icon import render_icon


def test_env_isolates_file(tmp_path):
    s = st.make_settings()
    s.setValue("zoom", 12)
    s.sync()
    assert Path(s.fileName()).parent == tmp_path / "cfg"
    assert Path(s.fileName()).exists()


def test_recent_dedupes_caps_clears():
    s = st.make_settings()
    for i in range(12):
        st.push_recent(s, f"/p/{i}")
    st.push_recent(s, "/p/5")
    r = st.get_recent(s)
    assert len(r) == 10 and r[0] == "/p/5" and len(set(r)) == 10
    st.clear_recent(s)
    assert st.get_recent(s) == []


def test_icon_not_flat(qapp):
    img = render_icon(64)
    assert not img.isNull() and img.width() == 64
    assert len({img.pixel(x, y) for x in range(0, 64, 4) for y in range(0, 64, 4)}) > 2
