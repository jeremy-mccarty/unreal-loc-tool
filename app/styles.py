# styles.py
# Centralized style definitions for colors, fonts, etc.

# ── Palette (dark theme) ────────────────────────────────────────────────────
COLORS = {
    'background': '#1c1c1e',  # BG
    'card_bg': '#2c2c2e',    # CARD_BG
    'card_hover': '#3a3a3c', # CARD_HOVER
    'accent': '#30d158',     # ACCENT
    'accent_dim': '#1a7a32', # ACCENT_DIM
    'pause': '#ffd60a',      # PAUSE_COLOR
    'text_primary': '#f2f2f7', # TEXT_PRI
    'text_secondary': '#8e8e93', # TEXT_SEC
    'border': '#3a3a3c',     # BORDER
    'meter_bg': '#3a3a3c',   # METER_BG
    'delete': '#ff453a',     # DELETE_CLR
    'button_bg': '#333333',
    'button_fg': '#ffffff',
}

FONTS = {
    'title': ('SF Pro Display', 20, 'bold'),
    'default': ('SF Pro Text', 12),
    'button': ('SF Pro Text', 12, 'bold'),
}

# Example usage:
# from app.styles import COLORS, FONTS
# widget.config(bg=COLORS['background'], fg=COLORS['foreground'])
