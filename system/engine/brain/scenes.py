"""The drawings on the visual page: one scene per life area, shelf and time of day.

Everything is authored SVG, kept as <symbol>s so each picture is stored once and
used at any size (column, banner, round crop). Colours are CSS variables with a
light and a dark value, so the same drawing has a day and a night version.

Every scene is drawn on a 320 x 200 canvas with its subject between x=70 and
x=250 and its ground at the bottom: the page crops the sides in a narrow column
and the sky in a wide banner.
"""
from __future__ import annotations

import re

# scene: {colour name: (light, dark)}. {name} in the drawings below becomes var(--scene-name).
PALETTE = {
    "hills": {"sky1": ("#ffc27d", "#1c2c58"), "sky2": ("#ffeccb", "#d9805c"), "sun": ("#ff7f3f", "#ffb36b"),
              "far": ("#9cd3ae", "#4a5a7d"), "mid": ("#54b27e", "#2c5f5c"), "near": ("#23804f", "#174640"),
              "path": ("#ffe6bd", "#c98a66"), "tree": ("#135c3a", "#0d302e"), "ink": ("#3b2416", "#ffe3c4"),
              "bird": ("#b65f2d", "#f4c7a2")},
    "lake": {"sky1": ("#5447a8", "#12123a"), "sky2": ("#d7b9ea", "#4b3f8f"), "moon": ("#fff3cf", "#fdeec2"),
             "far": ("#8f7fcb", "#332c70"), "near": ("#6556ab", "#241f57"), "w1": ("#7d6cc2", "#2c2768"),
             "w2": ("#4a3d95", "#14123d"), "wood": ("#b98a6a", "#7c5d63"), "wood2": ("#8d6249", "#553e49"),
             "ink": ("#2a1f5c", "#0b0a26"), "reed": ("#3a2f7e", "#0f0e31")},
    "money": {"wall1": ("#ffe38f", "#4a3813"), "wall2": ("#fff3c9", "#6b5120"), "light": ("#ffffff", "#c9962f"),
              "table": ("#b8722c", "#2f2010"), "edge": ("#d8924a", "#5b3f1d"), "coin": ("#ffc93c", "#f2b93b"),
              "coin2": ("#e09c12", "#b57d17"), "pot": ("#cf5f36", "#a44a2b"), "pot2": ("#e87a4e", "#c45f3a"),
              "leaf": ("#3f9e58", "#4fa866"), "leaf2": ("#2a7a41", "#2f7d46")},
    "desk": {"wall": ("#cfe0ff", "#1b2a55"), "wall2": ("#bcd2fb", "#22346a"), "frame": ("#ffffff", "#3b5191"),
             "sky1": ("#79b4ff", "#0f1b42"), "sky2": ("#d9ecff", "#41589d"), "hill": ("#6cae8c", "#2b4a5e"),
             "desk": ("#2f5bb0", "#0f1a3c"), "edge": ("#4a78cf", "#2b4588"), "dark": ("#17305f", "#0a1230"),
             "glow": ("#a9d0ff", "#8fbfff"), "line": ("#2f5bb0", "#1b2a55"), "lamp": ("#f08a3c", "#ffa355"),
             "beam": ("#fff6c8", "#ff9d3c"), "b1": ("#e4573d", "#d05a45"), "b2": ("#f3b63f", "#d9a03a"),
             "b3": ("#2d8f7d", "#2f8a7c"), "cup": ("#ffffff", "#c9d6f5")},
    "house": {"sky1": ("#f58d6b", "#241a3f"), "sky2": ("#ffe0c2", "#8d4a55"), "hill": ("#e0a06c", "#3c2c4a"),
              "ground": ("#7d9b57", "#2a3038"), "ground2": ("#64833f", "#1e242c"), "wall": ("#fff1df", "#6f4a52"),
              "wall2": ("#f0d6ba", "#553845"), "roof": ("#b23f22", "#351d33"), "roof2": ("#8f2f17", "#271428"),
              "lit": ("#ffd25a", "#ffd25a"), "door": ("#7a2f1b", "#2a1529"), "tree": ("#4f7f4a", "#26323a"),
              "tree2": ("#3e6a3c", "#1c272f"), "trunk": ("#6a4028", "#1c1526"), "fence": ("#ffffff", "#8c6f7c"),
              "path": ("#f4dcb8", "#6f5560"), "smoke": ("#ffffff", "#a98a97")},
    "peaks": {"sky1": ("#63c6da", "#0d2340"), "sky2": ("#def6f2", "#2f7a8c"), "cloud": ("#ffffff", "#54889c"),
              "far": ("#8fcfd8", "#2b5f76"), "rock": ("#1f8796", "#174b62"), "rock2": ("#11697a", "#103a50"),
              "snow": ("#ffffff", "#d8f0f5"), "hill": ("#3fa27c", "#15433f"), "hill2": ("#287a5d", "#0e302f"),
              "pine": ("#14563f", "#092221"), "road": ("#fbe9c4", "#7d9a96"), "plane": ("#e4532f", "#ff8a66"),
              "trail": ("#ffffff", "#bfe6ec")},
    "cinema": {"room": ("#5a1745", "#260a22"), "room2": ("#45103a", "#1b0719"), "cur": ("#d23670", "#8e2352"),
               "cur2": ("#a8235a", "#661740"), "screen1": ("#ffd98f", "#ffd08a"), "screen2": ("#ff8f7a", "#e9718a"),
               "sun": ("#fff6d8", "#fff3cf"), "dune": ("#c1497f", "#a53e77"), "dune2": ("#7e2a6a", "#6a2560"),
               "beam": ("#ffe0c0", "#ffc9b0"), "seat": ("#e2507f", "#7c2149"), "seat2": ("#a12a5c", "#4b1231"),
               "ink": ("#2a0823", "#0f030d"), "pop": ("#fff4dc", "#f3dfc2")},
    "field": {"sky1": ("#b9d4ea", "#1d2740"), "sky2": ("#eef5f8", "#4a5a78"), "cloud": ("#ffffff", "#5f7090"),
              "far": ("#c3d3b6", "#3c4a5e"), "mid": ("#a3bf8f", "#2c3b48"), "near": ("#82a56e", "#1f2c37"),
              "wood": ("#9a7350", "#6c5a58"), "wood2": ("#7c5a3c", "#4e4246"), "path": ("#efe3c5", "#6f7482"),
              "dot": ("#fff7d1", "#c7c9d6")},
    "box": {"wall": ("#e6e9f0", "#202a44"), "floor": ("#cfd5e1", "#151d33"), "card": ("#d8a66c", "#94714f"),
            "card2": ("#bd8850", "#755539"), "card3": ("#eec592", "#b08a63"), "tape": ("#f7e3c0", "#cbb08c"),
            "paper": ("#ffffff", "#c9d1e6"), "line": ("#aab3c7", "#66738f"), "ball": ("#e4573d", "#c9523c"),
            "leaf": ("#4c9a6a", "#3f8560")},
    "board": {"wall": ("#dfe7f3", "#1b2541"), "frame": ("#9c6b3f", "#5a4132"), "cork": ("#e3b983", "#8a6746"),
              "cork2": ("#d6a66b", "#765539"), "n1": ("#fff3a6", "#e6d684"), "n2": ("#ffc9b5", "#e0a18c"),
              "n3": ("#c9e7ff", "#9dc1dd"), "n4": ("#d5f0c5", "#a9cc98"), "ink": ("#4a4032", "#3b3227"),
              "pin": ("#d8412f", "#c9412f"), "ok": ("#2a8a52", "#22703f")},
    "stall": {"sky1": ("#a9dcf2", "#16223f"), "sky2": ("#f1fafb", "#3d5474"), "town": ("#cfe3e6", "#28385a"),
              "a1": ("#e8553b", "#b9452f"), "a2": ("#fff4e2", "#d9c9b3"), "post": ("#8a5a35", "#4b3631"),
              "back": ("#f6d9ab", "#5b4637"), "wood": ("#c98a4d", "#79563a"), "wood2": ("#a66d37", "#593e2c"),
              "f1": ("#e0442f", "#cc4632"), "f2": ("#f6a21e", "#dd9426"), "f3": ("#6fae3c", "#639a3b"),
              "bulb": ("#fff0a8", "#ffe07a"), "ground": ("#e8dcc5", "#1b2338")},
    "shelf": {"wall": ("#cdeeea", "#16323f"), "tile": ("#b7e2dd", "#1f4452"), "mir": ("#f3fcff", "#5f93a6"),
              "mir2": ("#d7f1f7", "#7cb0c0"), "rim": ("#e0a458", "#b98646"), "board": ("#b97b45", "#6a4a38"),
              "board2": ("#965f32", "#4b342b"), "cup": ("#ffffff", "#c6d9df"), "b1": ("#f07a5a", "#cf6b50"),
              "b2": ("#3a8fa3", "#3c8799"), "cap": ("#24566a", "#a9d0da"), "leaf": ("#3f9a66", "#3f8e62"),
              "towel": ("#ffcf6b", "#d1a44f"), "towel2": ("#f2b447", "#b0873a"), "ink": ("#1f4b57", "#0b1e27")},
    "sofa": {"wall": ("#f7cfd8", "#2a1838"), "wall2": ("#f3bccb", "#341f45"), "floor": ("#c58a78", "#1a0f26"),
             "rug": ("#e9ab90", "#33203d"), "tv": ("#2c2140", "#0c0716"), "s1": ("#7fd8ff", "#86d4ff"),
             "s2": ("#c6a4ff", "#a98bf0"), "play": ("#ffffff", "#ffffff"), "sofa": ("#3f6fb8", "#2b4a85"),
             "sofa2": ("#2f579a", "#20396b"), "c1": ("#ffc44f", "#d9a544"), "c2": ("#f0744f", "#c9614a"),
             "lamp": ("#ffe6a3", "#ffdf8c"), "pole": ("#7c4a4f", "#5b3d55"), "stand": ("#a8654f", "#46293f"),
             "leaf": ("#3d8f63", "#2f6f55"), "pot": ("#ffffff", "#8c7396")},
    "notebook": {"desk": ("#f0c48d", "#3a2a2c"), "desk2": ("#e6b377", "#453336"), "page": ("#ffffff", "#d9dbe6"),
                 "page2": ("#eef1f8", "#c5c9d9"), "line": ("#cdd5e6", "#a3abc2"), "ring": ("#6b7690", "#4b5370"),
                 "cover": ("#3c6fb5", "#2b4f86"), "ink": ("#35415e", "#2b334c"), "red": ("#e0533a", "#c44a35"),
                 "yel": ("#ffcf4a", "#e0b040"), "pen": ("#f2a72c", "#d99328"), "pen2": ("#d7861a", "#b4731d"),
                 "tip": ("#f7dfb8", "#d8bf99"), "mug": ("#ffffff", "#aab4cf"), "tea": ("#a5623a", "#7a4a34")},
}

# the wide "today" scene: (morning, afternoon, evening, night)
TODAY = {
    "sky1": ("#8ccbe8", "#5fb4ea", "#4a357f", "#0c1433"), "sky2": ("#ffe4bd", "#def2fb", "#ff9a76", "#33427f"),
    "sun": ("#ffb54d", "#fff1a8", "#ffd27a", "#fdf0c6"), "halo": ("#ffd79a", "#fffbe0", "#ffb08a", "#8c97cf"),
    "cloud": ("#fff6e8", "#ffffff", "#e38a8f", "#34407a"), "far": ("#b4cfd3", "#a7cfe0", "#8b5a93", "#222d60"),
    "mid": ("#8fc3a0", "#86c79a", "#6a4a80", "#1b2450"), "hill": ("#5fa777", "#57ab6d", "#4b3a6c", "#151d42"),
    "near": ("#35815a", "#2f8752", "#33285a", "#0f1633"), "river": ("#bfe3ea", "#9fd8f2", "#f3a08c", "#3b4c8e"),
    "wall": ("#fff3df", "#fffaf0", "#c98a8f", "#3a4373"), "wall2": ("#f4dcb9", "#f6e3c4", "#a56c80", "#2e3661"),
    "roof": ("#d0603d", "#d95f3b", "#70335f", "#1d2449"), "roof2": ("#3f7f95", "#3b86a3", "#573a75", "#222a55"),
    "win": ("#7fb0bd", "#8cc3d8", "#ffdc7a", "#ffd766"), "tree": ("#23663f", "#1f6b3d", "#281f4c", "#0b1029"),
    "star": ("transparent", "transparent", "transparent", "#e6ecff"), "ink": ("#14324a", "#0e2f4a", "#ffffff", "#ffffff"),
}
TIMES = ("morning", "afternoon", "evening", "night")


# ---------------------------------------------------------------- small drawing helpers
def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def _c(x, y, r, fill, o=None):
    return f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}" fill="{fill}"' + (f' opacity="{o}"' if o else "") + "/>"


def _e(x, y, rx, ry, fill, o=None):
    return (f'<ellipse cx="{_n(x)}" cy="{_n(y)}" rx="{_n(rx)}" ry="{_n(ry)}" fill="{fill}"'
            + (f' opacity="{o}"' if o else "") + "/>")


def _r(x, y, w, h, fill, rx=0, o=None, t=None):
    return (f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" fill="{fill}"'
            + (f' rx="{_n(rx)}"' if rx else "") + (f' opacity="{o}"' if o else "")
            + (f' transform="{t}"' if t else "") + "/>")


def _p(d, fill, o=None):
    return f'<path d="{d}" fill="{fill}"' + (f' opacity="{o}"' if o else "") + "/>"


def _s(d, stroke, w=2, o=None, dash=None):
    return (f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{w}" stroke-linecap="round" '
            'stroke-linejoin="round"' + (f' opacity="{o}"' if o else "")
            + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")


def _grad(gid, a, b, w=320, h=200, y=0):
    return (f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{a}"/>'
            f'<stop offset="1" stop-color="{b}"/></linearGradient>' + _r(0, y, w, h, f"url(#{gid})"))


def _inset(x, y, w, h, inner):
    """A picture inside the picture (a window, a screen), clipped to its frame."""
    return f'<svg x="{x}" y="{y}" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{inner}</svg>'


def _tree(x, y, s, leaf, trunk):
    return _r(x - 1.6 * s, y - 12 * s, 3.2 * s, 13 * s, trunk) + _e(x, y - 22 * s, 10 * s, 14 * s, leaf)


def _pine(x, y, s, fill):
    steps = [(9, 15), (-5, 0), (8, 13), (-5, 0), (7, 12), (-28, 0), (7, -12), (-5, 0), (8, -13), (-5, 0)]
    return _p(f"M{_n(x * 1.0)} {_n(y - 40.0 * s)}" + "".join(f"l{_n(dx * s * 1.0)} {_n(dy * s * 1.0)}" for dx, dy in steps) + "z", fill)


def _cloud(x, y, s, fill, o=None):
    return (f'<g fill="{fill}"' + (f' opacity="{o}"' if o else "") + ">"
            + _r(x - 30.0 * s, y - 6.0 * s, 62.0 * s, 13.0 * s, fill, 6.5 * s)
            + _c(x - 9.0 * s, y - 8.0 * s, 11.0 * s, fill) + _c(x + 9.0 * s, y - 5.0 * s, 8.0 * s, fill) + "</g>")


# ---------------------------------------------------------------- life areas
def hills():
    """Health: an early run over sunrise hills."""
    trees = "".join(_tree(x, y, s, "{tree}", "{tree}") for x, y, s in
                    [(72, 158, 1.1), (90, 163, 1.5), (106, 160, .95), (244, 160, 1.35), (262, 164, 1.0),
                     (28, 168, 1.4), (300, 166, 1.5)])
    runner = (_c(150.5, 134, 4, "{ink}")
              + _s("M149 139L146 149M146 149L152 154L149 162M146 149L140 154L133 152M148.5 141L154 145"
                   "L158.5 141.5M148.5 141L142 143L140.5 148", "{ink}", 3.2))
    return (_grad("g-hills", "{sky1}", "{sky2}") + _c(206, 82, 52, "{sun}", .16) + _c(206, 82, 38, "{sun}", .22)
            + _c(206, 82, 26, "{sun}")
            + _p("M0 126C40 98 78 106 112 118S186 132 228 110S300 102 320 114V200H0Z", "{far}")
            + _s("M96 62q6-7 11 0q5-7 11 0M126 48q4-5 8 0q4-5 8 0", "{bird}", 2.2)
            + _p("M0 148C50 122 104 130 152 146S252 160 320 134V200H0Z", "{mid}")
            + _p("M0 174C60 152 120 156 178 166S280 174 320 160V200H0Z", "{near}")
            + _p("M146 200C154 186 198 184 194 174C191 167 170 168 172 161C173 157 180 155 181 151C177 155 163 157 161 163"
                 "C159 171 178 171 178 177C176 185 130 186 116 200Z", "{path}") + trees + runner)


def lake():
    """Mind: someone sitting on a jetty, the moon over still water."""
    stars = "".join(_c(x, y, r, "{moon}", .8) for x, y, r in
                    [(84, 30, 1.6), (112, 62, 1.1), (126, 22, 1.3), (214, 34, 1.6), (238, 66, 1.2), (196, 18, 1),
                     (40, 48, 1.4), (284, 30, 1.5)])
    reflect = "".join(_r(160 - w / 2, y, w, 3.2, "{moon}", 1.6, o) for w, y, o in
                      [(58, 131, .85), (38, 138, .7), (50, 145, .6), (28, 152, .5), (40, 159, .4)])
    reeds = "".join(_s(f"M{x} 200Q{x + d} {200 - h // 2} {x + d * 1.5} {200 - h}", "{reed}", 2.4)
                    + _e(x + d * 1.5, 196 - h, 2.6, 7, "{reed}") for x, d, h in
                    [(76, 4, 44), (84, -3, 58), (92, 5, 36), (236, -4, 50), (245, 3, 40), (228, 2, 30), (30, 5, 52),
                     (292, -5, 56)])
    return (_grad("g-lake", "{sky1}", "{sky2}", h=128) + stars + _c(160, 58, 36, "{moon}", .18)
            + _c(160, 58, 23, "{moon}") + _c(153, 52, 4, "{sky2}", .5) + _c(167, 64, 3, "{sky2}", .5)
            + _p("M0 116L44 84L76 104L118 72L152 100L204 74L248 106L286 84L320 102V128H0Z", "{far}")
            + _p("M0 126L54 104L104 121L166 110L226 123L280 106L320 120V128H0Z", "{near}")
            + _grad("g-lake2", "{w1}", "{w2}", h=73, y=127) + reflect
            + _p("M110 200L142 170H178L210 200Z", "{wood}")
            + _s("M137 175H183M130 182H190M121 190H199", "{wood2}", 1.8)
            + _r(138, 168, 5, 22, "{wood2}", 2) + _r(177, 168, 5, 22, "{wood2}", 2)
            + _p("M141 174C140 168 148 166 150 163C149 154 153 149 160 149S171 154 170 163C172 166 180 168 170 174Z", "{ink}")
            + _c(160, 141.5, 6.4, "{ink}") + reeds)


def money():
    """Money: growing stacks of coins and a plant that bears one."""
    def stack(x, n, w=17):
        out = ""
        for i in range(n):
            y = 158 - 7.4 * i
            out += _r(x - w, y - 7.4, 2 * w, 7.4, "{coin2}", 3) + _r(x - w, y - 7.4, 2 * w, 4.6, "{coin}", 2.3)
        top = 158 - 7.4 * n
        return out + _e(x, top, w, 4.6, "{coin}") + _e(x, top, w * .62, 2.6, "{coin2}", .55)

    def leaf(x, y, d, s, f):
        q = [_n(float(v)) for v in (6 * d * s, -20 * s, 32 * d * s, -19 * s, -4 * d * s, 20 * s, -32 * d * s, 19 * s)]
        return _p("M{} {}q{} {} {} {}q{} {} {} {}z".format(x, y, *q), f)
    plant = (_s("M214 116C212 96 217 78 214 46", "{leaf2}", 4) + leaf(213, 104, -1, 1.05, "{leaf}")
             + leaf(215, 94, 1, 1.1, "{leaf2}") + leaf(215, 78, -1, .95, "{leaf2}") + leaf(215, 68, 1, .9, "{leaf}")
             + _c(214, 40, 12, "{coin2}") + _c(214, 39, 11, "{coin}")
             + _s("M214 33.5V44.5M211 36.5Q214 34 217 36.5M211 41.5Q214 44 217 41.5", "{coin2}", 1.8))
    return (_grad("g-money", "{wall1}", "{wall2}", h=158) + _p("M52 0H126L176 158H102Z", "{light}", .38)
            + _p("M140 0H162L212 158H190Z", "{light}", .28)
            + _r(0, 158, 320, 42, "{table}") + _r(0, 158, 320, 6, "{edge}") + stack(88, 3) + stack(128, 6)
            + stack(168, 10) + plant + _p("M188 120H240L233 160H195Z", "{pot}") + _r(183, 112, 62, 11, "{pot2}", 3)
            + _e(112, 176, 15, 4.6, "{coin2}") + _e(112, 174, 15, 4.6, "{coin}")
            + _e(148, 184, 13, 4, "{coin2}") + _e(148, 182.4, 13, 4, "{coin}"))


def desk():
    """Work: a desk by a window."""
    books = "".join(_r(x, 70 - h, w, h, f) for x, w, h, f in
                    [(190, 8, 30, "{b1}"), (199, 6, 25, "{b2}"), (206, 9, 33, "{b3}"), (216, 7, 27, "{edge}"),
                     (224, 8, 31, "{b2}")])
    view = (_grad("g-desk", "{sky1}", "{sky2}", 80, 70) + _cloud(50, 24, .55, "{frame}", .9)
            + _p("M0 56C18 42 34 50 48 54S70 46 80 50V70H0Z", "{hill}"))
    return (_r(0, 0, 320, 200, "{wall}") + _p("M0 0H320V22H0Z", "{wall2}") + _r(76, 34, 92, 82, "{frame}", 4)
            + _inset(82, 40, 80, 70, view) + _r(120.4, 40, 3.2, 70, "{frame}") + _r(82, 73, 80, 3.2, "{frame}")
            + _r(70, 115, 104, 6, "{frame}", 2) + _r(184, 70, 66, 5, "{desk}", 1.5) + books
            + _r(237, 60, 10, 10, "{lamp}", 2) + _s("M242 60Q236 52 238 46M242 60Q248 51 247 44", "{b3}", 2.6)
            + _r(0, 162, 320, 38, "{desk}") + _r(0, 162, 320, 6, "{edge}")
            + _p("M196 116L232 98L262 162H176Z", "{beam}", .4) + _e(234, 161, 17, 4, "{dark}")
            + _s("M234 160V122L216 100", "{dark}", 4.4) + _p("M194 112L213 86L230 99L213 124Z", "{lamp}")
            + _r(112, 112, 74, 50, "{dark}", 5) + _r(117, 117, 64, 40, "{glow}", 2)
            + _s("M123 125H143M123 132H157M129 139H150M129 146H163", "{line}", 2.6) + _r(162, 122, 13, 10, "{b1}", 1.5)
            + _p("M102 161H196L203 167H95Z", "{dark}") + _r(78, 146, 16, 16, "{cup}", 3)
            + _s("M78 150q-7 4 0 9", "{cup}", 2.6) + _s("M83 140q-3-5 0-9M89 140q-3-5 0-9", "{cup}", 1.8, .8))


def house():
    """Home: a lit house at dusk."""
    def fence(x0, x1, left, width):
        return ("".join(_p(f"M{x} 176v-20l4-5l4 5v20z", "{fence}") for x in range(x0, x1, 13))
                + _r(left, 160, width, 3, "{fence}") + _r(left, 169, width, 3, "{fence}"))

    def window(x, y, w=20, h=22):
        return (_r(x - 2.5, y - 2.5, w + 5, h + 5, "{wall2}", 2) + _r(x, y, w, h, "{lit}", 1)
                + _r(x + w / 2 - 1, y, 2, h, "{wall2}") + _r(x, y + h / 2 - 1, w, 2, "{wall2}"))
    return (_grad("g-house", "{sky1}", "{sky2}")
            + _p("M0 138C60 112 110 126 170 120S280 110 320 126V200H0Z", "{hill}")
            + _c(206, 34, 6, "{smoke}", .55) + _c(214, 24, 8, "{smoke}", .45) + _c(226, 12, 10, "{smoke}", .35)
            + _p("M0 166C80 156 240 156 320 166V200H0Z", "{ground}") + fence(222, 322, 220, 100) + fence(-4, 60, 0, 62)
            + _r(84, 112, 8, 56, "{trunk}") + _c(88, 92, 26, "{tree}") + _c(72, 108, 17, "{tree2}")
            + _c(102, 108, 16, "{tree}") + _r(192, 44, 14, 34, "{roof2}") + _r(189, 41, 20, 6, "{roof}", 1.5)
            + _r(118, 98, 102, 72, "{wall}") + _r(196, 98, 24, 72, "{wall2}", o=.6)
            + _p("M117 103L169 56L221 103V108H117Z", "{wall}")
            + _p("M102 104L169 48L236 104L228 111L169 62L110 111Z", "{roof}")
            + _c(169, 86, 9.5, "{wall2}") + _c(169, 86, 7.5, "{lit}")
            + _s("M169 78.5V93.5M161.5 86H176.5", "{wall2}", 1.8) + window(127, 118) + window(191, 118)
            + _p("M157 170V132Q157 122 169 122T181 132V170Z", "{door}") + _c(177, 149, 1.7, "{lit}")
            + _p("M157 170H181L204 200H128Z", "{path}") + _e(126, 172, 16, 8, "{tree2}") + _e(212, 172, 15, 8, "{tree}")
            + _p("M0 186C40 180 90 182 124 192L118 200H0ZM320 184C280 180 236 182 206 192L212 200H320Z", "{ground2}"))


def peaks():
    """Travel: a road into snowy mountains, a plane above."""
    return (_grad("g-peaks", "{sky1}", "{sky2}") + _cloud(104, 70, .8, "{cloud}", .95)
            + _cloud(262, 88, .9, "{cloud}", .9) + _cloud(30, 50, .7, "{cloud}", .8)
            + _p("M0 146L40 112L72 134L112 100L150 130L212 96L256 128L292 104L320 126V200H0Z", "{far}")
            + _p("M62 166L148 56L236 166Z", "{rock}") + _p("M148 56L236 166H176L156 128L162 106L146 88Z", "{rock2}")
            + _p("M148 56L122 89L133 86L141 97L149 86L159 95L166 84L175 90Z", "{snow}")
            + _p("M186 166L238 104L294 166Z", "{rock}") + _p("M238 104L294 166H256L240 130Z", "{rock2}")
            + _p("M238 104L224 121L232 119L238 126L245 118L253 121Z", "{snow}")
            + _p("M0 166C60 148 120 158 172 160S270 150 320 162V200H0Z", "{hill}")
            + _p("M0 184C70 170 130 176 190 180S280 176 320 178V200H0Z", "{hill2}")
            + _p("M130 200C138 188 194 188 190 178C187 171 168 172 170 165C171 162 175 161 176 159L180 159"
                 "C180 162 180 164 184 166C194 170 212 174 208 184C204 192 178 192 172 200Z", "{road}")
            + "".join(_pine(x, y, s, "{pine}") for x, y, s in
                      [(82, 184, .95), (98, 190, 1.2), (244, 186, 1.1), (228, 190, .8), (26, 188, 1.3), (292, 190, 1.35)])
            + _s("M74 56C104 24 156 14 204 30", "{trail}", 2.6, dash="1 8")
            + _p("M203 34l23-5q8-2 9 2t-7 6l-10 2l-13 15l-6 1l7-14l-10 2l-5 6l-4 1l2-9l-6-6l4-1l8 2z", "{plane}"))


def cinema():
    """Fun: two people at the cinema."""
    folds = (_s("M14 18Q10 90 8 166M28 18Q26 90 20 168M44 18Q44 86 34 160M58 18Q60 74 48 150", "{cur2}", 3)
             + _s("M306 18Q310 90 312 166M292 18Q294 90 300 168M276 18Q276 86 286 160M262 18Q260 74 272 150", "{cur2}", 3))
    pelmet = "M0 0H320V16" + "q-10 14 -20 0" * 16 + "Z"

    def seats(y, w, gap, f, start, n):
        return "".join(_r(start + i * (w + gap), y, w, 60, f, 9) for i in range(n))
    people = (_c(144, 144, 9, "{ink}") + _p("M129 168C129 156 135 152 144 152S159 156 159 168Z", "{ink}")
              + _c(183, 146, 8.4, "{ink}") + _p("M174.5 146C173 135 193 135 192 147L194 157H172Z", "{ink}")
              + _p("M169 168C169 157 174 154 183 154S197 157 197 168Z", "{ink}"))
    film = (_grad("g-cin2", "{screen1}", "{screen2}", 170, 84) + _c(112, 42, 17, "{sun}")
            + _p("M0 62C32 44 64 50 92 58S146 54 170 46V84H0Z", "{dune}")
            + _p("M0 74C42 60 82 70 112 72S152 68 170 66V84H0Z", "{dune2}")
            + _s("M36 24q5-6 9 0q4-6 9 0", "{dune2}", 2))
    return (_grad("g-cin", "{room}", "{room2}") + _r(70, 28, 180, 94, "{ink}", 4) + _inset(75, 33, 170, 84, film)
            + _p("M76 122H244L284 200H36Z", "{beam}", .14)
            + _p("M0 0H68C66 60 70 100 52 152C40 172 14 176 0 176Z", "{cur}")
            + _p("M320 0H252C254 60 250 100 268 152C280 172 306 176 320 176Z", "{cur}") + folds + _p(pelmet, "{cur2}")
            + seats(156, 32, 7.5, "{seat2}", 47, 6) + people + _r(127, 163, 34, 40, "{seat2}", 9)
            + _r(166, 163, 34, 40, "{seat2}", 9) + seats(178, 38, 8, "{seat}", 22, 6)
            + _p("M208 160h16l-2.5 18h-11z", "{pop}") + _s("M212 161l1 16M216 161v16M220 161l-1 16", "{cur}", 2)
            + "".join(_c(x, y, 3.6, "{pop}") for x, y in [(210, 159), (215, 156), (220, 158.5), (224, 160)]))


def field():
    """Any area added later: an open field and a signpost."""
    return (_grad("g-field", "{sky1}", "{sky2}") + _cloud(112, 52, 1, "{cloud}", .95) + _cloud(226, 74, .8, "{cloud}", .85)
            + _p("M0 130C70 106 130 122 190 124S280 112 320 122V200H0Z", "{far}")
            + _p("M0 152C70 136 140 148 200 148S290 142 320 148V200H0Z", "{mid}")
            + _p("M0 176C60 162 130 170 190 170S290 166 320 172V200H0Z", "{near}")
            + _p("M140 200C150 184 176 182 172 168C170 160 160 158 163 150L168 150C168 158 184 160 188 170"
                 "C192 184 184 190 186 200Z", "{path}")
            + _r(157, 88, 7, 92, "{wood2}", 2) + _p("M128 96H190L202 106L190 116H128Z", "{wood}")
            + _p("M192 122H136L124 131L136 140H192Z", "{wood2}")
            + "".join(_c(x, y, 2.6, "{dot}") for x, y in
                      [(88, 184), (104, 178), (112, 190), (216, 182), (232, 188), (246, 180), (60, 190), (270, 190)]))


def box():
    """Not placed yet: a moving box still to unpack."""
    return (_r(0, 0, 320, 160, "{wall}") + _r(0, 160, 320, 40, "{floor}")
            + _r(126, 72, 40, 50, "{paper}", 2, t="rotate(-9 146 97)")
            + _s("M134 86l22-3.6M135 94l24-3.8M137 102l17-2.8", "{line}", 2.4)
            + _c(190, 102, 17, "{ball}") + _s("M176 94Q190 100 204 92", "{paper}", 2.4)
            + _s("M166 116C164 96 172 84 168 66", "{leaf}", 3)
            + _p("M168 88q4-18 24-18q-2 18-24 18zM168 100q-4-16-20-18q0 16 20 18z", "{leaf}")
            + _e(170, 184, 78, 5, "{card2}", .25) + _p("M104 118H216V180H104Z", "{card}")
            + _p("M216 118L236 108V168L216 180Z", "{card2}") + _p("M104 118L82 130L88 140L104 128Z", "{card2}")
            + _p("M104 118H216L208 134H112Z", "{card3}") + _p("M216 118L236 108L252 118L232 130Z", "{card3}")
            + _r(152, 118, 16, 62, "{tape}", o=.85) + _r(114, 152, 26, 16, "{paper}", 1.5)
            + _s("M118 157h18M118 162h12", "{line}", 2))


# ---------------------------------------------------------------- shelves of daily life
def board():
    """To-dos: a notice board."""
    def note(x, y, w, h, f, rot, lines, tick=False):
        out = f'<g transform="rotate({rot} {x + w // 2} {y + h // 2})">' + _r(x, y, w, h, f, 2)
        for i in range(lines):
            ly = y + 15 + i * 9
            if tick:
                out += _s(f"M{x + 7} {ly}l2.6 2.8l5-5.6", "{ok}", 2.2)
                out += _s(f"M{x + 20} {ly}H{x + w - 8 - (i % 2) * 7}", "{ink}", 2, .75)
            else:
                out += _s(f"M{x + 8} {ly}H{x + w - 8 - (i % 2) * 10}", "{ink}", 2, .75)
        return out + _c(x + w / 2, y + 4, 3.8, "{pin}") + "</g>"
    return (_r(0, 0, 320, 200, "{wall}") + _r(40, 20, 240, 168, "{frame}", 5) + _r(48, 28, 224, 152, "{cork}", 2)
            + "".join(_c(x, y, 1.5, "{cork2}") for x, y in
                      [(60, 40), (84, 168), (120, 50), (152, 164), (176, 40), (206, 108), (236, 48), (250, 158), (148, 100)])
            + note(86, 40, 60, 66, "{n1}", -4, 5, True) + note(158, 38, 52, 48, "{n3}", 5, 3)
            + note(160, 100, 66, 62, "{n2}", -3, 4, True) + note(94, 118, 50, 48, "{n4}", 4, 3)
            + note(226, 60, 40, 44, "{n1}", 7, 3) + note(52, 64, 34, 42, "{n3}", -6, 3))


def stall():
    """Shopping: a market stall."""
    stripes = "".join(_p(f"M{70 + i * 22.5} 40H{70 + (i + 1) * 22.5}L{61 + (i + 1) * 24.75} 78V84"
                         f"a12.4 9 0 0 1-24.75 0V78Z", "{a1}" if i % 2 == 0 else "{a2}") for i in range(8))
    pile = [(9, 0), (23, 0), (37, 0), (46, -1), (16, 10), (30, 10), (40, 8), (25, 18)]

    def crate(x, f):
        return ("".join(_c(x + dx, 136 - dy, 8, f) for dx, dy in pile) + _r(x, 138, 52, 24, "{wood}", 2)
                + _r(x, 146, 52, 3, "{wood2}") + _r(x, 155, 52, 3, "{wood2}"))
    return (_grad("g-stall", "{sky1}", "{sky2}")
            + _p("M0 92H24V70H52V104H70V60H100V96H226V66H258V88H290V74H320V170H0Z", "{town}")
            + _r(0, 168, 320, 32, "{ground}") + _r(74, 76, 172, 96, "{back}") + _r(72, 70, 6, 112, "{post}")
            + _r(242, 70, 6, 112, "{post}") + stripes + _s("M86 92Q160 110 234 92", "{post}", 1.6)
            + "".join(_c(x, y, 4.2, "{bulb}") for x, y in [(104, 99.5), (132, 103.4), (160, 105), (188, 103.4), (216, 99.5)])
            + crate(80, "{f1}") + crate(134, "{f2}") + crate(188, "{f3}")
            + _r(66, 162, 188, 26, "{wood2}", 2) + _r(62, 160, 196, 7, "{wood}", 2)
            + _r(144, 172, 32, 12, "{a2}", 2) + _s("M149 176h22M149 180h14", "{post}", 1.6))


def shelf():
    """Routines: a bathroom shelf in the morning."""
    tiles = ("".join(_s(f"M0 {y}H320", "{tile}", 2) for y in range(20, 200, 28))
             + "".join(_s(f"M{x + (14 if r % 2 else 0)} {20 + r * 28}v28", "{tile}", 2)
                       for r in range(-1, 7) for x in range(6, 320, 28)))
    return (_r(0, 0, 320, 200, "{wall}") + tiles + _c(132, 70, 46, "{rim}") + _c(132, 70, 41, "{mir}")
            + _p("M106 96L150 34L164 44L122 109Z", "{mir2}")
            + _c(220, 52, 23, "{rim}") + _c(220, 52, 19, "{cup}") + _s("M220 52V40M220 52L228 57", "{ink}", 2.8)
            + _r(66, 142, 188, 8, "{board}", 2) + _r(66, 148, 188, 4, "{board2}", 2)
            + _p("M84 152h8v12zM236 152h-8v12z", "{board2}")
            + _s("M96 122L88 92M103 122L110 88", "{b2}", 3.6)
            + _r(84.5, 84, 6.5, 11, "{cup}", 2, t="rotate(-14 88 90)") + _r(107, 80, 6.5, 11, "{cup}", 2, t="rotate(12 110 85)")
            + _r(88, 116, 24, 26, "{cup}", 4) + _r(122, 106, 22, 36, "{b1}", 5) + _r(128, 98, 10, 9, "{cap}", 2)
            + _r(126, 118, 14, 12, "{cup}", 2) + _r(152, 114, 20, 28, "{b2}", 4) + _s("M162 114V104H171", "{cap}", 4)
            + _s("M162 124v10", "{cup}", 2.6)
            + _s("M213 122C212 108 206 104 200 100M213 122C214 106 220 102 228 100M213 122V98", "{leaf}", 3.4)
            + _e(199, 99, 7, 4.4, "{leaf}") + _e(229, 99, 7, 4.4, "{leaf}") + _e(213, 93, 4.6, 8, "{leaf}")
            + _r(200, 122, 26, 20, "{cup}", 4)
            + _p("M144 152H204V196H144Z", "{towel}") + _p("M144 178H204V184H144ZM144 188H204V191H144Z", "{towel2}"))


def sofa():
    """Watch next: the sofa and a glowing screen."""
    show = (_grad("g-sofa", "{s1}", "{s2}", 114, 66) + _p("M0 52L24 34L44 48L70 26L114 54V66H0Z", "{tv}", .25)
            + _c(57, 33, 14, "{play}", .95) + _p("M52.5 25.5L65 33L52.5 40.5Z", "{tv}"))
    return (_r(0, 0, 320, 150, "{wall}") + _r(0, 0, 320, 14, "{wall2}") + _r(0, 146, 320, 54, "{floor}")
            + _e(160, 178, 120, 18, "{rug}") + _r(98, 34, 124, 76, "{tv}", 5) + _inset(103, 39, 114, 66, show)
            + _r(154, 110, 12, 10, "{tv}") + _r(86, 120, 148, 8, "{stand}", 2) + _r(92, 128, 136, 20, "{stand}", 2)
            + _s("M160 130V146", "{floor}", 2) + _r(250, 70, 4, 92, "{pole}") + _e(252, 163, 13, 3.4, "{pole}")
            + _p("M234 74L242 46H262L270 74Z", "{lamp}")
            + _s("M67 124C64 100 54 92 48 86M67 124C68 98 72 88 80 78M67 124V90", "{leaf}", 4)
            + _e(46, 84, 9, 5, "{leaf}") + _e(82, 76, 9, 5, "{leaf}") + _e(67, 84, 5, 10, "{leaf}")
            + _r(56, 124, 22, 24, "{pot}", 3)
            + _r(84, 148, 152, 60, "{sofa}", 12) + _r(70, 158, 28, 52, "{sofa2}", 10) + _r(222, 158, 28, 52, "{sofa2}", 10)
            + _s("M160 154V192", "{sofa2}", 2.6) + _r(104, 136, 28, 26, "{c1}", 5, t="rotate(-9 118 149)")
            + _r(190, 138, 26, 24, "{c2}", 5, t="rotate(10 203 150)"))


def notebook():
    """Scratch: an open notebook."""
    rings = "".join(_r(157, y, 6, 4.6, "{ring}", 2.3) for y in range(38, 172, 13))
    ruled = "".join(_s(f"M90 {y}H148M172 {y}H230", "{line}", 1.6) for y in range(56, 168, 13))
    grain = "".join(_s(f"M0 {y}Q160 {y + d} 320 {y}", "{desk2}", 2.4) for y, d in [(26, 8), (74, -8), (126, 10), (176, -8)])
    pencil = ('<g transform="rotate(38 236 150)">' + _r(228, 92, 14, 88, "{pen}") + _r(232.6, 92, 4.8, 88, "{pen2}")
              + _r(228, 84, 14, 10, "{red}", 3) + _p("M228 180H242L235 198Z", "{tip}")
              + _p("M232.7 192L235 198L237.3 192Z", "{ink}") + "</g>")
    return (_r(0, 0, 320, 200, "{desk}") + grain + _r(72, 22, 176, 160, "{cover}", 7) + _r(78, 28, 80, 148, "{page}", 4)
            + _r(162, 28, 80, 148, "{page2}", 4) + ruled + rings + _c(110, 72, 17, "{yel}") + _r(112.5, 88, 13, 8, "{ink}", 2)
            + _s("M115 78L119 68L123 78M119 47v-6M96 56l-5-4M142 56l5-4M91 76h-6", "{ink}", 2.4)
            + _s("M90 121q5-8 10 0t10 0t10 0t10 0t10 0M90 136h36M90 149h48", "{ink}", 2.4)
            + _p("M196 50l4.6 9.6l10.4 1.4l-7.6 7.2l1.9 10.4l-9.3-5l-9.3 5l1.9-10.4l-7.6-7.2l10.4-1.4z", "{red}")
            + _s("M176 102h20v16h-20zM206 110h20M218 104l9 6l-9 6M176 136h44M176 149h30", "{ink}", 2.4) + pencil
            + _c(44, 60, 25, "{mug}") + _c(44, 60, 19, "{tea}"))


SCENES = {f.__name__: f for f in (hills, lake, money, desk, house, peaks, cinema, field, box,
                                  board, stall, shelf, sofa, notebook)}


# ---------------------------------------------------------------- today
def today():
    """Wide view over a small town, 1280 x 300. The left half stays calm: text sits on its sky."""
    stars = "".join(_c(x, y, r, "{star}") for x, y, r in
                    [(60, 40, 1.6), (150, 92, 1.2), (232, 30, 1.8), (330, 72, 1.3), (430, 36, 1.5), (520, 96, 1.2),
                     (610, 44, 1.8), (700, 80, 1.2), (770, 28, 1.6), (850, 62, 1.3), (1060, 40, 1.7), (1140, 84, 1.3),
                     (1220, 34, 1.6), (560, 20, 1.1), (380, 112, 1.1), (1180, 120, 1.2)])

    def home(x, y, w, h, roof, wall="{wall}", n=2):
        out = _r(x, y - h, w, h, wall) + _p(f"M{x - 6} {y - h}L{x + w // 2} {_n(y - h - w * .42)}L{x + w + 6} {y - h}Z", roof)
        gap = w / (n + 1)
        for row in range((h - 8) // 22):
            out += "".join(_r(x + gap * (i + 1) - 4.5, y - h + 9 + row * 22, 9, 12, "{win}", 1) for i in range(n))
        return out
    town = (home(742, 214, 46, 40, "{roof}") + home(796, 218, 40, 62, "{roof2}", "{wall2}") + home(846, 216, 54, 44, "{roof}")
            + _r(918, 118, 26, 100, "{wall}") + _p("M912 118L931 78L950 118Z", "{roof2}") + _c(931, 136, 8, "{win}")
            + _r(926.5, 160, 9, 14, "{win}", 4) + home(956, 220, 50, 50, "{roof2}", "{wall2}") + home(1016, 218, 44, 38, "{roof}")
            + home(1068, 222, 52, 58, "{roof}", "{wall2}") + home(1132, 220, 44, 40, "{roof2}"))
    trees = "".join(_tree(x, y, s, "{tree}", "{tree}") for x, y, s in
                    [(722, 222, 1.5), (836, 226, 1.2), (908, 228, 1.5), (1010, 230, 1.3), (1124, 230, 1.5), (1190, 228, 1.9),
                     (1216, 234, 1.5), (690, 230, 1.9), (664, 236, 1.5), (420, 250, 1.0), (440, 253, .8), (120, 262, 1.2),
                     (100, 264, .9), (1250, 244, 2.1)])
    return (_grad("g-today", "{sky1}", "{sky2}", 1280, 300) + stars
            + '<g class="sun">' + _c(0, 0, 66, "{halo}", .28) + _c(0, 0, 48, "{halo}", .4) + _c(0, 0, 32, "{sun}") + "</g>"
            + _cloud(660, 112, 1.3, "{cloud}", .9) + _cloud(1172, 116, 1.5, "{cloud}", .9) + _cloud(540, 146, .9, "{cloud}", .7)
            + _p("M0 190L90 150L170 176L270 134L360 172L470 140L580 176L690 132L800 170L920 136L1030 172L1150 130L1280 168V300H0Z", "{far}")
            + _p("M0 214C140 178 280 196 430 200S720 190 860 182S1140 178 1280 196V300H0Z", "{mid}") + town
            + _p("M0 240C160 208 340 226 520 224S820 212 980 220S1200 214 1280 222V300H0Z", "{hill}")
            + _p("M560 300C600 270 760 268 752 252C746 240 690 240 696 230C698 226 712 225 716 222C730 224 728 228 734 231"
                 "C752 238 812 240 818 254C824 272 720 274 700 300Z", "{river}")
            + trees + _p("M0 268C180 240 360 262 560 272S900 276 1080 258S1240 254 1280 258V300H0Z", "{near}"))


# ---------------------------------------------------------------- output
def _fill(text, name):
    return re.sub(r"\{(\w+)\}", lambda m: f"var(--{name}-{m.group(1)})", text)


def symbols() -> str:
    out = [f'<symbol id="s-{name}" viewBox="0 0 320 200" preserveAspectRatio="xMidYMax slice">{_fill(draw(), name)}</symbol>'
           for name, draw in SCENES.items()]
    out.append('<symbol id="s-today" viewBox="0 0 1280 300" preserveAspectRatio="xMaxYMax slice">'
               f'{_fill(today(), "today")}</symbol>')
    return "".join(out)


def css() -> str:
    def block(i):
        return "".join(f"--{s}-{k}:{v[i]};" for s, pal in PALETTE.items() for k, v in pal.items())

    def time_of_day(i):
        return "".join(f"--today-{k}:{v[i]};" for k, v in TODAY.items())
    return (f":root{{{block(0)}{time_of_day(0)}}}"
            + "".join(f':root[data-time="{t}"]{{{time_of_day(i)}}}' for i, t in enumerate(TIMES))
            + f":root[data-dark]{{{block(1)}}}")
