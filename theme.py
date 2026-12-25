"""Elektra Signature. Endre all Launcher-styling her."""
ELEKTRA_GREEN = "#009A44"
ELEKTRA_BLUE = "#003C71"
GREEN_DARK = "#00602A"
GREEN_MEDIUM = "#007D36"
BLUE_DARK = "#002D55"

BG = "#101820"
SIDEBAR = BLUE_DARK
SIDEBAR_WIDTH = 198
NAV_CANVAS = "#142436"
NAV_HOVER = "#234363"
NAV_ACTIVE = ELEKTRA_BLUE
CARD = "#182D42"
BORDER = "#34485D"
BANNER = ELEKTRA_BLUE
INPUT = "#142436"
ICON_BG = "#0D0D0D"
UPDATE_BG = "#302B22"
UPDATE_BORDER = "#615039"

ACCENT = GREEN_MEDIUM
ACCENT_HOVER = GREEN_DARK
ACCENT_LIGHT = ELEKTRA_GREEN
ACTIVE = ELEKTRA_BLUE
TEXT = "#F2F2F2"
MUTED = "#CACACA"
DISABLED = "#A0AAB4"
CHECKMARK = "#FFFFFF"
GREEN = "#79DCA5"
YELLOW = "#F0BC65"
RED = "#F0838C"
SCROLL_TRACK = BG
SCROLL_THUMB = BORDER
SCROLL_HOVER = "#52718C"
PROGRESS_TRACK = BORDER
FONT = "Segoe UI"
CTK_THEME = "green"  # compatibility with old utility code
BLUE = ACCENT
BLUE_HOVER = ACCENT_HOVER

def stylesheet():
    return f"""
    QWidget {{ background: {BG}; color: {TEXT}; font-family: "{FONT}"; font-size: 13px; }}
    QMainWindow {{ background: {BG}; border: none; }}
    QWidget#ambient, QWidget#page, QScrollArea#pages, QWidget#pageViewport {{ background: transparent; border: none; }}
    QWidget#navIndicator, QFrame#glowCard {{ background: transparent; border: none; }}
    QFrame#sidebar {{ background: {SIDEBAR}; border: 1px solid {BORDER}; border-radius: 9px; }}
    QFrame#footer {{ background: {SIDEBAR}; border: 1px solid {BORDER}; border-radius: 6px; }}
    QWidget#navBrand {{ background: transparent; }}
    QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
    QFrame#iconTile {{ background: {ICON_BG}; border: 1px solid {BORDER}; border-radius: 11px; }}
    QLabel {{ background: transparent; border: none; }}
    QLabel[role="heading"] {{ font-size: 28px; font-weight: 700; }}
    QLabel[role="title"] {{ font-size: 17px; font-weight: 700; }}
    QLabel[role="muted"] {{ color: {MUTED}; }}
    QLabel[role="green"] {{ color: {GREEN}; }}
    QLabel[role="yellow"] {{ color: {YELLOW}; }}
    QLabel[role="red"] {{ color: {RED}; }}
    QLabel[role="brand"] {{ font-size: 23px; font-weight: 700; color: {TEXT}; }}
    QLabel[role="brandSub"] {{ font-size: 10px; font-weight: 700; color: {MUTED}; }}
    QLabel[role="navGroup"] {{ font-size: 10px; font-weight: 700; color: {MUTED}; padding: 10px 6px 2px; }}
    QLabel[role="navVersion"] {{ font-size: 11px; color: {MUTED}; padding: 8px 6px; }}
    QLabel[role="initials"] {{ color: {ELEKTRA_GREEN}; font-size: 21px; font-weight: 700; }}
    QPushButton {{ background: {ACCENT}; color: {TEXT}; border: 1px solid transparent;
                   border-radius: 7px; padding: 8px 13px; font-weight: 600; min-height: 20px; }}
    QPushButton:hover {{ background: {ACCENT_HOVER}; }}
    QPushButton[role="secondary"] {{ background: {INPUT}; border: 1px solid {BORDER}; }}
    QPushButton[role="secondary"]:hover {{ background: {ACTIVE}; }}
    QPushButton[role="nav"] {{ background: {NAV_CANVAS}; color: {MUTED}; text-align: left; padding: 5px 10px; border-radius: 6px; border: 1px solid {NAV_CANVAS}; font-size: 13px; font-weight: 700; }}
    QPushButton[role="nav"]:hover {{ background: {NAV_HOVER}; }}
    QPushButton[role="nav"]:checked {{ background: {NAV_ACTIVE}; color: {TEXT}; border: 1px solid {ACCENT_LIGHT}; }}
    QPushButton[role="filter"]:checked {{ background: {ACTIVE}; border: 1px solid {ACCENT_LIGHT}; }}
    QPushButton[role="filter"]:!checked {{ background: {CARD}; border: 1px solid {BORDER}; }}
    QPushButton:disabled {{ background: {CARD}; color: {DISABLED}; border: 1px solid {BORDER}; }}
    QLineEdit {{ background: {INPUT}; border: 1px solid {BORDER}; border-radius: 7px; padding: 9px; }}
    QLineEdit:focus, QPushButton:focus {{ border: 1px solid {ACCENT_LIGHT}; }}
    QPushButton[role="nav"]:focus:!checked {{ border: 1px solid {BORDER}; }}
    QCheckBox {{ background: transparent; spacing: 8px; padding: 4px; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; }}
    QCheckBox::indicator:unchecked {{ background: {INPUT}; border: 1px solid {BORDER}; border-radius: 3px; }}
    QCheckBox::indicator:checked {{ background: {ACCENT}; border: 2px solid {CHECKMARK}; border-radius: 3px; }}
    QProgressBar {{ background: {PROGRESS_TRACK}; border: none; border-radius: 4px; min-height: 7px; max-height: 7px; }}
    QProgressBar#downloadProgress {{ min-height: 12px; max-height: 12px; border-radius: 6px; }}
    QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
    QScrollBar:vertical {{ background: {SCROLL_TRACK}; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {SCROLL_THUMB}; border-radius: 5px; min-height: 28px; }}
    QScrollBar::handle:vertical:hover {{ background: {SCROLL_HOVER}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    """
