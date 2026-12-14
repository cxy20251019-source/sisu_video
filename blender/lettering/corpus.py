"""Rebuild the 22 texture plates for the corpus dome."""
from functools import lru_cache
from math import cos, degrees, pi, radians, sin, tau
from pathlib import Path
import random
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
TEX = ROOT / 'build' / 'blender_tex'
OUT = ROOT / 'build' / 'ghibli_assets'
PREFIX = 's13_corpus_'
LEVELS = (0.0, 3.32, 6.64)
BAY_ANGLES = tuple(radians(10 + 20 * index) for index in range(18))
LANGUAGES = (
    'Portuguese', 'Spanish', 'French', 'English', 'Chinese', 'Russian', 'German', 'Dutch', 'Swedish',
    'Esperanto', 'Uzbek', 'Kazakh', 'Tajik', 'Belarusian', 'Ukrainian', 'Polish', 'Czech', 'Hungarian',
    'Romanian', 'Italian', 'Greek', 'Latin', 'Japanese', 'Korean', 'Vietnamese', 'Indonesian', 'Malay',
    'Javanese', 'Sundanese', 'Thai', 'Khmer', 'Bengali', 'Hindi', 'Urdu', 'Pashto', 'Classical Nahuatl',
    'Sanskrit', 'Turkish', 'Persian', 'Arabic', 'Hebrew', 'Ancient Greek', 'Classical Syriac', 'Pahlavi', 'Swahili',
    'Serbian', 'Classical Hebrew', 'Yucatec Maya', 'Akkadian', 'Sumerian', 'Ottoman Turkish', 'Gandhari', 'Old English', 'Sign Language',
)

# Gallery order is left to right when looking from the entrance. The band
# dimensions leave the central column slightly overlapping only the inner ends.
# level, azimuth, width, line, small language label, font family, ink palette
WORDS = (
    (0, 148, 4.90, 'Мир · Дружба · Слово', 'РУССКИЙ', 'serif', 'ice'),
    (0, 172, 4.85, 'Lumière · Culture', 'FRANÇAIS', 'serif', 'gold'),
    (0, 34, 5.45, 'Wisdom · Dialogue · Harmony', 'ENGLISH', 'serif', 'ice'),
    (0, 7, 4.60, 'Mundo · Palabra', 'ESPAÑOL', 'serif', 'gold'),
    (0, -18, 3.80, 'Encontro · Mundo', 'PORTUGUÊS', 'serif', 'ice'),
    (0, 197, 3.80, 'Sprache · Welt', 'DEUTSCH', 'serif', 'gold'),
    (1, 145, 5.15, '和而不同 · 文明互鉴', '中文', 'cjk', 'gold'),
    (1, 119, 4.70, '世界 · 友谊 · 光', '中文', 'cjk', 'ice'),
    (1, 66, 4.75, 'Λόγος · Κόσμος', 'ΕΛΛΗΝΙΚΑ', 'serif', 'gold'),
    (1, 39, 4.90, 'Veritas · Concordia', 'LATINA', 'serif', 'ice'),
    (1, 10, 3.65, '対話 · ことば', '日本語', 'cjk', 'gold'),
    (1, 174, 3.75, 'Parola · Incontro', 'ITALIANO', 'serif', 'ice'),
    (2, 149, 4.55, 'Dünya · Dostluk', 'TÜRKÇE', 'serif', 'ice'),
    (2, 119, 4.90, 'Світ · Слово', 'УКРАЇНСЬКА', 'serif', 'gold'),
    (2, 64, 4.70, 'Świat · Słowo', 'POLSKI', 'serif', 'ice'),
    (2, 34, 4.65, '세계 · 우정', '한국어', 'korean', 'gold'),
    (2, 7, 3.68, 'Dunia · Bahasa', 'INDONESIA', 'serif', 'ice'),
    (2, 175, 3.65, 'Svět · Slovo', 'ČEŠTINA', 'serif', 'gold'),
)
TITLE_ZH = '上外高质量多语种语料库'
TITLE_DETAIL = '覆盖 50 余种语言'
FONTS = {
    'serif': ('cambria.ttc', 0),
    'cjk': ('NotoSerifSC-VF.ttf', 0),
    'korean': ('malgun.ttf', 0),
    'label': ('arial.ttf', 0),
}
PALETTE = (
    '#a64e3d', '#bf6746', '#c98652', '#c89a63', '#d1b886', '#808b80',
    '#65958e', '#367978', '#316578', '#4a7796', '#566d9a', '#3d5579',
    '#644c63', '#8e575d', '#a26961', '#87976e', '#587b63', '#c6a677',
    '#925b36', '#73909e', '#cbc3a3', '#923e3a', '#ab743d', '#8493a2',
    '#334957', '#82757f', '#629798', '#b89b51', '#986443', '#e0cda4',
    '#847b62', '#a44739',
)


def texture_path(stem):
    return TEX / f'{PREFIX}{stem}.png'


def create_textures():
    from collections import defaultdict
    from PIL import Image, ImageDraw, ImageFont
    from fontTools.ttLib import TTFont

    TEX.mkdir(parents=True, exist_ok=True)
    font_dir = Path('C:/Windows/Fonts')
    used_glyphs = defaultdict(set)

    @lru_cache(maxsize=None)
    def font(family, height):
        name, index = FONTS[family]
        return ImageFont.truetype(str(font_dir / name), height, index=index)

    @lru_cache(maxsize=None)
    def coverage(family):
        name, index = FONTS[family]
        with TTFont(font_dir / name, fontNumber=index, lazy=True) as face:
            return {code for code, glyph in face.getBestCmap().items() if glyph != '.notdef'}

    def check(text, family):
        chars = {char for char in text if not char.isspace()}
        missing = sorted(char for char in chars if ord(char) not in coverage(family))
        if missing:
            raise ValueError(f'{FONTS[family][0]} cannot render {missing}: {text}')
        used_glyphs[family].update(chars)

    def centered(draw, text, center, family, height, width, fill):
        check(text, family)
        face = font(family, height)
        measured = face.getlength(text)
        if measured > width:
            face = font(family, int(height * width / measured))
        left, top, right, bottom = face.getbbox(text)
        draw.text((center[0] - (left + right) / 2, center[1] - (top + bottom) / 2),
                  text, font=face, fill=fill)

    def rule(draw, y, width, tint, gap=90):
        middle = 1024
        for sign in (-1, 1):
            draw.line((middle + sign * gap, y, middle + sign * width, y),
                      fill=(*tint, 125), width=2)

    for index, (_, _, _, words, language, family, tone) in enumerate(WORDS):
        ink = (255, 228, 172) if tone == 'gold' else (206, 242, 255)
        img = Image.new('RGBA', (2048, 512), (*ink, 0))
        draw = ImageDraw.Draw(img)
        centered(draw, words, (1024, 226), family, 212, 1900, (*ink, 255))
        label_family = family if family in {'cjk', 'korean'} or language == 'ΕΛΛΗΝΙΚΑ' else 'label'
        centered(draw, language, (1024, 408), label_family, 48, 850, (*ink, 204))
        rule(draw, 407, 775, ink, 300)
        img.save(texture_path(f'words_{index + 1:02d}'))

    ink = (255, 234, 189)
    img = Image.new('RGBA', (2048, 512), (*ink, 0))
    draw = ImageDraw.Draw(img)
    centered(draw, TITLE_ZH, (1024, 155), 'cjk', 165, 1840, (*ink, 255))
    centered(draw, '·', (1024, 280), 'serif', 64, 100, (*ink, 255))
    centered(draw, TITLE_DETAIL, (1024, 389), 'cjk', 151, 1650, (223, 244, 255, 255))
    rule(draw, 280, 510, ink)
    img.save(texture_path('title'))

    img = Image.new('RGBA', (2048, 1024), (33, 40, 48, 255))
    draw = ImageDraw.Draw(img)
    for index, language in enumerate(LANGUAGES):
        col, row = index % 6, index // 6
        x, y = (col + 0.5) * 2048 / 6, (row + 0.5) * 1024 / 9
        centered(draw, language.upper(), (x, y), 'label', 34, 275, (238, 214, 166, 255))
    img.save(texture_path('catalogue'))

    atlas = Image.new('RGBA', (2048, 2048), (77, 59, 54, 255))
    draw = ImageDraw.Draw(atlas)
    rng = random.Random(540077)
    spine_titles = ('LANGUAGES', 'DIALOGUES', 'ATLAS', 'LUMIÈRE', 'ЛОГОС', '典籍', '文脉',
                    'CULTURE', 'HARMONY', 'VERITAS', '世界', 'MUNDO', 'ARCHIVE', 'POETICA',
                    'LOGOS', 'WISDOM', '友谊', 'SPRACHE', 'WORD', 'SLOVO', 'MEMORY')
    for index, shade in enumerate(PALETTE):
        x, y = (index % 16) * 128, (index // 16) * 1024
        base = tuple(int(shade[i:i + 2], 16) for i in (1, 3, 5))
        gold = (min(255, base[0] + 80), min(242, base[1] + 67), min(203, base[2] + 47), 255)
        for column in range(128):
            light = (sin(column / 127 * pi) - 0.38) * 27 + rng.randrange(-4, 5)
            color = tuple(min(255, max(0, int(channel + light))) for channel in base)
            draw.line((x + column, y, x + column, y + 1023), fill=(*color, 255))
        for stripe in (58, 75, 902, 922, 955, 971) if index % 3 else (54, 88, 104, 879, 934):
            draw.line((x + 12, y + stripe, x + 115, y + stripe), fill=gold, width=3 + index % 3)
        draw.rounded_rectangle((x + 12, y + 144, x + 115, y + 830), radius=17, outline=gold, width=2)
        title = spine_titles[index % len(spine_titles)]
        family = 'cjk' if index % len(spine_titles) in (5, 6, 10, 16) else 'serif'
        strip = Image.new('RGBA', (510, 72))
        centered(ImageDraw.Draw(strip), title, (255, 36), family, 51, 490, gold)
        atlas.alpha_composite(strip.transpose(Image.Transpose.ROTATE_270), (x + 28, y + 182))
        mid = y + 753
        draw.polygon([(x + 64, mid - 25), (x + 83, mid), (x + 64, mid + 25), (x + 45, mid)], outline=gold, width=4)
        draw.ellipse((x + 60, mid - 5, x + 68, mid + 4), fill=gold)
    atlas.save(texture_path('spines'))

    ink = (171, 221, 240)
    img = Image.new('RGBA', (2048, 1536), (*ink, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((32, 27, 2015, 1508), radius=55, fill=(107, 175, 209, 76), outline=(*ink, 218), width=9)
    draw.rounded_rectangle((77, 69, 1970, 1465), radius=44, outline=(*ink, 145), width=3)
    for x, words, family in ((493, 'Lumière', 'serif'), (1024, '和而不同', 'cjk'), (1555, 'Λόγος', 'serif')):
        centered(draw, words, (x, 280), family, 102, 485, (255, 231, 185, 244))
    for row in range(13):
        y = 465 + 65 * row
        for left in (233, 1070):
            x = left
            for _ in range(8 if row % 5 else 5):
                finish = x + rng.randint(38, 86)
                draw.line((x, y, finish, y), (*ink, rng.randrange(83, 171)), width=5)
                x = finish + rng.randrange(12, 28)
    img.save(texture_path('leaf'))

    for family, chars in sorted(used_glyphs.items()):
        print(f'GLYPHS {family}: {len(chars)} distinct mapped characters', flush=True)
    print(f'RGBA MAPS: {len(WORDS) + 4}', flush=True)


if __name__ == "__main__":
    create_textures()
