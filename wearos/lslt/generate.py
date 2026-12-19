#!/usr/bin/env python3
"""
Generate the LSLT Wear OS watch face (Watch Face Format) from the Pebble glyphs.

Usage: wearos/lslt/generate.py [--check]

Reads the regular and bold rectangles of each digit from
watchfaces/lslt/src/c/digits.c, so both watch faces share one drawing, and writes:

  src/main/res/raw/watchface.xml             the watch face
  src/main/res/values/colors_strings.xml     the names of the colors and presets
  src/main/res/values-fr/presets_strings.xml the names of the presets in French
  src/main/res/drawable-nodpi/preview.png the picture shown in the watch face picker
  previews/*.png                         thin, mid and bold, as in the Pebble screenshots

Every rectangle of a glyph moves linearly between its regular and bold
position, so it is written once with its regular position and a Transform
per coordinate that adds the distance to its bold position times the weight:
the minutes over the hour for the hour digits, the seconds over the minute for
the minute digits, as on Pebble.

--check only compares the XML files with what would be written, for CI.
"""
import argparse
import re
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parent
DIGITS_C = ROOT.parent.parent / 'watchfaces' / 'lslt' / 'src' / 'c' / 'digits.c'
RES = ROOT / 'src' / 'main' / 'res'
WATCHFACE_XML = RES / 'raw' / 'watchface.xml'
STRINGS_XML = RES / 'values' / 'colors_strings.xml'
STRINGS_FR_XML = RES / 'values-fr' / 'presets_strings.xml'
PREVIEW_PNG = RES / 'drawable-nodpi' / 'preview.png'
PREVIEWS_DIR = ROOT / 'previews'

NAMES = ['zero', 'one', 'two', 'three', 'four',
         'five', 'six', 'seven', 'eight', 'nine']

# Glyph space of digits.c: x from 2, y from 0 to 44 (upwards), 45 units high.
GLYPH_MIN_X = 2
GLYPH_TOP = 44
GLYPH_BBOX_HEIGHT = 45

# Layout of lslt.c for a round screen, on the 450 x 450 canvas of Wear OS.
CANVAS = 450
DIGIT_EDGE_PADDING_H = 4
BASE_GLYPH_SIZE = 44
BASE_GLYPH_SPACING = 4

HOUR = '([IS_24_HOUR_MODE] ? [HOUR_0_23] : [HOUR_1_12])'
POSITIONS = [
    # (value of the digit, weight, aligned to the centre on the right?)
    (f'floor({HOUR} / 10)', '([MINUTE] / 59)', True),
    (f'({HOUR} % 10)', '([MINUTE] / 59)', False),
    ('floor([MINUTE] / 10)', '([SECOND] / 59)', True),
    ('([MINUTE] % 10)', '([SECOND] / 59)', False),
]

# The 64 Pebble colors, as Clay offers them for the background and foreground.
PEBBLE_COLORS = [
    ('Black', '000000'), ('Oxford blue', '000055'), ('Duke blue', '0000AA'),
    ('Blue', '0000FF'), ('Dark green', '005500'), ('Midnight green', '005555'),
    ('Cobalt blue', '0055AA'), ('Blue moon', '0055FF'),
    ('Islamic green', '00AA00'), ('Jaeger green', '00AA55'),
    ('Tiffany blue', '00AAAA'), ('Vivid cerulean', '00AAFF'),
    ('Green', '00FF00'), ('Malachite', '00FF55'),
    ('Medium spring green', '00FFAA'), ('Cyan', '00FFFF'),
    ('Bulgarian rose', '550000'), ('Imperial purple', '550055'),
    ('Indigo', '5500AA'), ('Electric ultramarine', '5500FF'),
    ('Army green', '555500'), ('Dark gray', '555555'), ('Liberty', '5555AA'),
    ('Very light blue', '5555FF'), ('Kelly green', '55AA00'),
    ('May green', '55AA55'), ('Cadet blue', '55AAAA'),
    ('Picton blue', '55AAFF'), ('Bright green', '55FF00'),
    ('Screamin green', '55FF55'), ('Medium aquamarine', '55FFAA'),
    ('Electric blue', '55FFFF'), ('Dark candy apple red', 'AA0000'),
    ('Jazzberry jam', 'AA0055'), ('Purple', 'AA00AA'),
    ('Vivid violet', 'AA00FF'), ('Windsor tan', 'AA5500'),
    ('Rose vale', 'AA5555'), ('Purpureus', 'AA55AA'),
    ('Lavender indigo', 'AA55FF'), ('Limerick', 'AAAA00'), ('Brass', 'AAAA55'),
    ('Light gray', 'AAAAAA'), ('Baby blue eyes', 'AAAAFF'),
    ('Spring bud', 'AAFF00'), ('Inchworm', 'AAFF55'), ('Mint green', 'AAFFAA'),
    ('Celeste', 'AAFFFF'), ('Red', 'FF0000'), ('Folly', 'FF0055'),
    ('Fashion magenta', 'FF00AA'), ('Magenta', 'FF00FF'), ('Orange', 'FF5500'),
    ('Sunset orange', 'FF5555'), ('Brilliant rose', 'FF55AA'),
    ('Shocking pink', 'FF55FF'), ('Chrome yellow', 'FFAA00'),
    ('Rajah', 'FFAA55'), ('Melon', 'FFAAAA'),
    ('Rich brilliant lavender', 'FFAAFF'), ('Yellow', 'FFFF00'),
    ('Icterine', 'FFFF55'), ('Pastel yellow', 'FFFFAA'), ('White', 'FFFFFF'),
]
DEFAULT_BACKGROUND = 'Black'
DEFAULT_FOREGROUND = 'White'

# Presets: background, foreground and names in English and French. The
# style setting picks either a preset or the background and foreground
# settings, for any other pair.
PRESETS = [
    ('Black', 'White', 'White on black', 'Blanc sur noir'),
    ('Duke blue', 'Shocking pink', 'Pink on blue', 'Rose sur bleu'),
    ('Black', 'Chrome yellow', 'Yellow on black', 'Jaune sur noir'),
    ('Pastel yellow', 'Black', 'Black on yellow', 'Noir sur jaune'),
]

# In ambient mode, when the watch is not looked at, it only redraws once a
# minute and should keep most of the screen off: the background goes black and
# the four digits stay thin, in the foreground color.

# Previews: the times and colors of watchfaces/lslt/screenshots/config.json.
PREVIEW_SHOTS = [('thin', (0, 0, 0)), ('mid', (12, 34, 56)), ('bold', (23, 58, 56))]
PREVIEW_COLORS = ('0000AA', 'FF55FF')


def option_id(name):
    """Options are numbered, as in Google's samples: the index of the Pebble color."""
    return str([n for n, _ in PEBBLE_COLORS].index(name))


def hex_of(name):
    return dict(PEBBLE_COLORS)[name]


def color_id(name):
    return re.sub(r'[^a-z]+', '_', name.lower()).strip('_')


def read_glyphs(path):
    """{digit: (regular, bold)}, each a list of contours of (x, y) points."""
    source = path.read_text()
    glyphs = {}
    pattern = r'const Point (\w+)_(regular|bold)\[\w+\]\[\w+\] = \{(.*?)\};'
    for name, weight, body in re.findall(pattern, source, re.S):
        contours = [
            [(int(x), int(y)) for x, y in re.findall(r'\{(-?\d+), (-?\d+)\}', c)]
            for c in re.findall(r'\{(\{.*?\})\}', body)
        ]
        glyphs.setdefault(NAMES.index(name), {})[weight] = contours
    return {d: (g['regular'], g['bold']) for d, g in sorted(glyphs.items())}


class Linear:
    """a + b * t, for t the weight from 0 (regular) to 1 (bold)."""

    def __init__(self, at0, at1):
        self.a, self.b = at0, at1 - at0

    def __call__(self, t):
        return self.a + self.b * t


def extreme(values0, values1, pick):
    """min or max of points that each move linearly, checked to stay linear."""
    line = Linear(pick(values0), pick(values1))
    for t in (0.25, 0.5, 0.75):
        actual = pick(v0 + (v1 - v0) * t for v0, v1 in zip(values0, values1))
        assert abs(actual - line(t)) < 1e-9, 'a bound does not move linearly'
    return line


def layout():
    """Digit size and the top-left corner of the four digits, as in lslt.c."""
    square = CANVAS
    r_inner = CANVAS // 2 - DIGIT_EDGE_PADDING_H
    max_square = r_inner * 1448 // 1024
    max_square -= max_square % 2
    square = min(square, max_square)
    needed = BASE_GLYPH_SIZE * 2 + BASE_GLYPH_SPACING
    stroke = BASE_GLYPH_SPACING * square // needed
    if square % 2 == 0 and stroke % 2:
        stroke += 1
    size = (square - stroke) // 2
    size -= size % 2
    half_stroke = stroke // 2
    from_circle = (r_inner * 724 // 1024 - half_stroke) * 2
    from_circle -= from_circle % 2
    size = min(size, from_circle)
    centre = CANVAS // 2
    near, far = centre - size - half_stroke, centre + half_stroke
    return size, [(near, near), (far, near), (near, far), (far, far)]


def glyph_rectangles(regular, bold, size, align_right):
    """Rectangles of a digit in its square, each as (x, y, width, height) Linears."""
    scale = size / GLYPH_BBOX_HEIGHT
    xs = lambda glyph: [x for contour in glyph for x, _ in contour]
    assert min(xs(regular)) == min(xs(bold)) == GLYPH_MIN_X
    right = extreme(xs(regular), xs(bold), max)
    top_margin = (size - GLYPH_TOP * scale) / 2
    rectangles = []
    for contour0, contour1 in zip(regular, bold):
        cx0, cx1 = [x for x, _ in contour0], [x for x, _ in contour1]
        cy0, cy1 = [y for _, y in contour0], [y for _, y in contour1]
        left, rect_right = extreme(cx0, cx1, min), extreme(cx0, cx1, max)
        bottom, top = extreme(cy0, cy1, min), extreme(cy0, cy1, max)
        if align_right:
            # Glyph against the right edge: x = size - (right - left) * scale.
            x = Linear(size - (right.a - left.a) * scale,
                       size - (right(1) - left(1)) * scale)
        else:
            x = Linear((left.a - GLYPH_MIN_X) * scale,
                       (left(1) - GLYPH_MIN_X) * scale)
        y = Linear(top_margin + (GLYPH_TOP - top.a) * scale,
                   top_margin + (GLYPH_TOP - top(1)) * scale)
        width = Linear((rect_right.a - left.a) * scale,
                       (rect_right(1) - left(1)) * scale)
        height = Linear((top.a - bottom.a) * scale,
                        (top(1) - bottom(1)) * scale)
        rectangles.append((x, y, width, height))
    return rectangles


def number(value):
    text = f'{value:.3f}'.rstrip('0').rstrip('.')
    return '0' if text == '-0' else text


def rectangle_xml(rectangle, weight, color, indent):
    x, y, width, height = rectangle
    attributes = ' '.join(
        f'{name}="{number(line.a)}"'
        for name, line in zip(('x', 'y', 'width', 'height'), rectangle))
    lines = [f'{indent}<Rectangle {attributes}>',
             f'{indent}  <Fill color="{color}" />']
    for name, line in zip(('x', 'y', 'width', 'height'), rectangle):
        if weight is not None and abs(line.b) > 1e-9:
            sign = '-' if line.b < 0 else '+'
            value = f'{number(line.a)} {sign} {number(abs(line.b))} * {weight}'
            lines.append(f'{indent}  <Transform target="{name}" value={quoteattr(value)} />')
    lines.append(f'{indent}</Rectangle>')
    return lines


def time_xml(glyphs, size, corners, ambient, color, name):
    """The four digits: growing bolder, or thin for ambient mode only."""
    if ambient:
        out = [f'    <Group name="{name}_time_ambient" x="0" y="0" width="{CANVAS}" height="{CANVAS}" alpha="0">',
               '      <Variant mode="AMBIENT" target="alpha" value="255" />']
    else:
        out = [f'    <Group name="{name}_time" x="0" y="0" width="{CANVAS}" height="{CANVAS}">',
               '      <Variant mode="AMBIENT" target="alpha" value="0" />']
    prefix = f'{name}_ambient_digit' if ambient else f'{name}_digit'
    for index, ((value, weight, align_right), (left, top)) in enumerate(zip(POSITIONS, corners)):
        out += [
            f'      <Group name="{prefix}{index}" x="{left}" y="{top}" width="{size}" height="{size}">',
            '        <Condition>',
            '          <Expressions>',
        ]
        out += [f'            <Expression name="is{d}">{value} == {d}</Expression>' for d in glyphs]
        out.append('          </Expressions>')
        for digit, (regular, bold) in glyphs.items():
            out += [
                f'          <Compare expression="is{digit}">',
                f'            <PartDraw name="{prefix}{index}_{digit}" x="0" y="0" width="{size}" height="{size}">',
            ]
            for rectangle in glyph_rectangles(regular, bold, size, align_right):
                out += rectangle_xml(rectangle, None if ambient else weight, color, '              ')
            out += ['            </PartDraw>', '          </Compare>']
        out += ['        </Condition>', '      </Group>']
    out.append('    </Group>')
    return out


def color_options(colors):
    """ColorOption lines, each with its colors as #AARRGGBB."""
    return [f'      <ColorOption id="{option_id}" displayName="@string/{label}" '
            f'colors="{" ".join(f"#FF{c}" for c in hex_values)}" />'
            for option_id, label, hex_values in colors]


def drawing_xml(glyphs, size, corners, background, foreground, name):
    """Background and digits, in the colors these configuration values give."""
    out = [
        f'    <PartDraw name="{name}_background" x="0" y="0" width="{CANVAS}" height="{CANVAS}">',
        '      <Variant mode="AMBIENT" target="alpha" value="0" />',
        f'      <Rectangle x="0" y="0" width="{CANVAS}" height="{CANVAS}">',
        f'        <Fill color="{background}" />',
        '      </Rectangle>',
        '    </PartDraw>',
    ]
    out += time_xml(glyphs, size, corners, False, foreground, name)
    out += time_xml(glyphs, size, corners, True, foreground, name)
    return out


def watchface_xml(glyphs):
    size, corners = layout()
    out = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<!-- Generated by wearos/lslt/generate.py from watchfaces/lslt/src/c/digits.c: do not edit. -->',
        f'<WatchFace width="{CANVAS}" height="{CANVAS}" clipShape="CIRCLE">',
        '  <Metadata key="CLOCK_TYPE" value="DIGITAL" />',
        '  <Metadata key="PREVIEW_TIME" value="12:34:56" />',
        '  <UserConfigurations>',
        '    <ListConfiguration id="style" displayName="@string/style" defaultValue="preset">',
        '      <ListOption id="preset" displayName="@string/style_preset" />',
        '      <ListOption id="custom" displayName="@string/style_custom" />',
        '    </ListConfiguration>',
        '    <ColorConfiguration id="preset" displayName="@string/preset" defaultValue="0">',
    ]
    out += color_options(
        (str(index), f'preset{index}', (hex_of(background), hex_of(foreground)))
        for index, (background, foreground, _, _) in enumerate(PRESETS))
    out.append('    </ColorConfiguration>')
    for config, default in (('background', DEFAULT_BACKGROUND),
                            ('foreground', DEFAULT_FOREGROUND)):
        out.append(f'    <ColorConfiguration id="{config}" displayName="@string/{config}" '
                   f'defaultValue="{option_id(default)}">')
        # The color twice: the watch face does not follow the editor when an
        # option holds a single color.
        out += color_options(
            (option_id(name), f'color_{color_id(name)}', (hex_value, hex_value))
            for name, hex_value in PEBBLE_COLORS)
        out.append('    </ColorConfiguration>')
    out += [
        '  </UserConfigurations>',
        '  <Scene backgroundColor="#FF000000">',
        # One drawing per style: a preset gives both colors, or the background
        # and foreground settings do.
        '    <ListConfiguration id="style">',
    ]
    for option, background, foreground in (
            ('preset', '[CONFIGURATION.preset.0]', '[CONFIGURATION.preset.1]'),
            ('custom', '[CONFIGURATION.background.0]', '[CONFIGURATION.foreground.0]')):
        out += [
            f'      <ListOption id="{option}">',
            f'        <Group name="{option}" x="0" y="0" width="{CANVAS}" height="{CANVAS}">',
        ]
        out += ['      ' + line for line in
                drawing_xml(glyphs, size, corners, background, foreground, option)]
        out += ['        </Group>', '      </ListOption>']
    out += ['    </ListConfiguration>', '  </Scene>', '</WatchFace>', '']
    return '\n'.join(out)


def strings_xml():
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<!-- Generated by wearos/lslt/generate.py: do not edit. -->',
           '<resources>']
    out += [f'  <string name="color_{color_id(name)}">{name}</string>'
            for name, _ in PEBBLE_COLORS]
    out += [f'  <string name="preset{index}">{english}</string>'
            for index, (_, _, english, _) in enumerate(PRESETS)]
    out += ['</resources>', '']
    return '\n'.join(out)


def strings_fr_xml():
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<!-- Generated by wearos/lslt/generate.py: do not edit. -->',
           '<resources>']
    out += [f'  <string name="preset{index}">{french}</string>'
            for index, (_, _, _, french) in enumerate(PRESETS)]
    out += ['</resources>', '']
    return '\n'.join(out)


def render(glyphs, time, background, foreground, ambient=False, pixels=CANVAS):
    """The watch face at a time, drawn from the same Linears as the XML."""
    from PIL import Image, ImageDraw

    supersample = 4
    side = CANVAS * supersample
    image = Image.new('RGB', (side, side), '#000000')
    draw = ImageDraw.Draw(image)
    if not ambient:
        draw.rectangle((0, 0, side, side), fill=f'#{background}')
    hour, minute, second = time
    digits = [hour // 10, hour % 10, minute // 10, minute % 10]
    weights = [0] * 4 if ambient else [minute / 59, minute / 59, second / 59, second / 59]
    size, corners = layout()
    color = f'#{foreground}'
    for index, (digit, weight, (left, top)) in enumerate(zip(digits, weights, corners)):
        regular, bold = glyphs[digit]
        for x, y, width, height in glyph_rectangles(regular, bold, size, POSITIONS[index][2]):
            x0, y0 = (left + x(weight)) * supersample, (top + y(weight)) * supersample
            x1 = x0 + width(weight) * supersample
            y1 = y0 + height(weight) * supersample
            draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=color)
    mask = Image.new('L', (side, side), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, side - 1, side - 1), fill=255)
    round_image = Image.new('RGB', (side, side), '#000000')
    round_image.paste(image, mask=mask)
    return round_image.resize((pixels, pixels), Image.LANCZOS)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--check', action='store_true',
                        help='fail if the XML files are not up to date')
    args = parser.parse_args()

    glyphs = read_glyphs(DIGITS_C)
    files = {
        WATCHFACE_XML: watchface_xml(glyphs),
        STRINGS_XML: strings_xml(),
        STRINGS_FR_XML: strings_fr_xml(),
    }

    if args.check:
        stale = [p for p, text in files.items()
                 if not p.exists() or p.read_text() != text]
        for path in stale:
            print(f'{path.relative_to(ROOT)} is not up to date: run wearos/lslt/generate.py',
                  file=sys.stderr)
        sys.exit(1 if stale else 0)

    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    PREVIEW_PNG.parent.mkdir(parents=True, exist_ok=True)
    render(glyphs, (12, 34, 56), '000000', 'FFFFFF', pixels=300).save(PREVIEW_PNG)
    PREVIEWS_DIR.mkdir(exist_ok=True)
    for slug, time in PREVIEW_SHOTS:
        render(glyphs, time, *PREVIEW_COLORS).save(PREVIEWS_DIR / f'{slug}.png')
    render(glyphs, PREVIEW_SHOTS[1][1], *PREVIEW_COLORS, ambient=True).save(
        PREVIEWS_DIR / 'ambient.png')


if __name__ == '__main__':
    main()
