"""Render a Twitter/Reddit-style hook card for brainrot videos.

Output: a 1080x{height} PNG with transparent background containing a white
rounded rectangle with:
  - Avatar circle (colored placeholder)
  - Username + verified checkmark + decorative emoji
  - Tweet text (multi-line wrapped), with one word in red for emphasis
  - "Replies / likes" badge row
"""
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent

# Card config (designed for 1080-wide video)
CARD_W = 980
CARD_PAD = 32
CARD_RADIUS = 28
AVATAR_SIZE = 88
TWEET_FONT_SIZE = 44
USERNAME_FONT_SIZE = 38
STAT_FONT_SIZE = 32
PART_FONT_SIZE = 30
LINE_SPACING = 14
TEXT_COLOR = (15, 20, 25)
HIGHLIGHT_COLOR = (220, 30, 30)
USERNAME_COLOR = (15, 20, 25)
VERIFIED_BLUE = (29, 161, 242)
STAT_COLOR = (110, 118, 125)
CARD_FILL = (255, 255, 255)
CARD_BORDER = (220, 220, 220)


def _get_font(size, bold=True):
    candidates = (
        [r"C:\Windows\Fonts\seguibl.ttf", r"C:\Windows\Fonts\seguisb.ttf",
         r"C:\Windows\Fonts\arialbd.ttf"] if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def _emoji_font(size):
    """Color emoji font. seguiemj on Windows."""
    for c in [r"C:\Windows\Fonts\seguiemj.ttf"]:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return _get_font(size)


def _wrap_text(text, font, max_width, draw):
    """Word-wrap text to fit max_width, preserving the case of `highlight_word`
    detection done later. Returns list of lines (each is a list of words)."""
    words = text.split()
    lines = []
    cur = []
    for w in words:
        test = " ".join(cur + [w])
        bbox = draw.textbbox((0, 0), test, font=font)
        tw = bbox[2] - bbox[0]
        if tw <= max_width or not cur:
            cur.append(w)
        else:
            lines.append(cur)
            cur = [w]
    if cur:
        lines.append(cur)
    return lines


def render_card(
    tweet_text,
    username="RedditDino",
    highlight_word=None,
    part_number=None,
    out_path=None,
):
    """Render a hook card. Returns PIL.Image (RGBA, 1080xH transparent).

    tweet_text: the main hook string
    highlight_word: which word in tweet_text to color red (case-insensitive match)
    part_number: if 1/2/3, add "PART X" indicator
    """
    tweet_font = _get_font(TWEET_FONT_SIZE, bold=True)
    username_font = _get_font(USERNAME_FONT_SIZE, bold=True)
    stat_font = _get_font(STAT_FONT_SIZE, bold=True)
    part_font = _get_font(PART_FONT_SIZE, bold=True)
    emoji_font = _emoji_font(USERNAME_FONT_SIZE)

    # Layout — compute card height based on wrapped text
    tmp = Image.new("RGBA", (10, 10))
    tmp_draw = ImageDraw.Draw(tmp)
    text_max_w = CARD_W - 2 * CARD_PAD
    lines = _wrap_text(tweet_text, tweet_font, text_max_w, tmp_draw)

    header_h = max(AVATAR_SIZE, USERNAME_FONT_SIZE) + 8
    line_h = TWEET_FONT_SIZE + LINE_SPACING
    text_h = len(lines) * line_h + 8
    footer_h = STAT_FONT_SIZE + 24
    part_h = (PART_FONT_SIZE + 18) if part_number else 0
    card_h = CARD_PAD + part_h + header_h + 18 + text_h + 14 + footer_h + CARD_PAD

    # Compose on 1080-wide transparent canvas with a small drop shadow
    img_w = 1080
    img_h = card_h + 30  # extra for shadow
    img = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    card_x = (img_w - CARD_W) // 2
    card_y = 12

    # Drop shadow
    shadow = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle(
        (card_x + 6, card_y + 10, card_x + CARD_W + 6, card_y + card_h + 10),
        radius=CARD_RADIUS, fill=(0, 0, 0, 90),
    )
    # Cheap blur — pyramid downsize+upsize for soft shadow
    shadow = shadow.resize((img_w // 4, img_h // 4)).resize((img_w, img_h))
    img.alpha_composite(shadow)

    # Card body
    draw.rounded_rectangle(
        (card_x, card_y, card_x + CARD_W, card_y + card_h),
        radius=CARD_RADIUS, fill=CARD_FILL, outline=CARD_BORDER, width=1,
    )

    cur_y = card_y + CARD_PAD

    # Optional PART X badge
    if part_number:
        part_text = f"PART {part_number}"
        bbox = draw.textbbox((0, 0), part_text, font=part_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        badge_pad_x = 18
        badge_pad_y = 8
        bx = card_x + CARD_PAD
        by = cur_y
        draw.rounded_rectangle(
            (bx, by, bx + tw + 2 * badge_pad_x, by + th + 2 * badge_pad_y + 6),
            radius=12, fill=HIGHLIGHT_COLOR,
        )
        draw.text((bx + badge_pad_x, by + badge_pad_y), part_text, font=part_font, fill=(255, 255, 255))
        cur_y += th + 2 * badge_pad_y + 24

    # Header: avatar + username + verified check + decorative emoji
    av_x = card_x + CARD_PAD
    av_y = cur_y
    # Avatar — colored circle with first letter of username
    av_colors = [
        (235, 80, 60), (45, 130, 220), (235, 145, 50),
        (95, 175, 95), (175, 95, 175), (95, 175, 175),
    ]
    av_color = av_colors[hash(username) % len(av_colors)]
    draw.ellipse((av_x, av_y, av_x + AVATAR_SIZE, av_y + AVATAR_SIZE), fill=av_color)
    initial = username[0].upper()
    init_font = _get_font(AVATAR_SIZE - 24, bold=True)
    ibbox = draw.textbbox((0, 0), initial, font=init_font)
    iw, ih = ibbox[2] - ibbox[0], ibbox[3] - ibbox[1]
    draw.text(
        (av_x + (AVATAR_SIZE - iw) // 2 - ibbox[0],
         av_y + (AVATAR_SIZE - ih) // 2 - ibbox[1] - 4),
        initial, font=init_font, fill=(255, 255, 255),
    )

    # Username + verified
    name_x = av_x + AVATAR_SIZE + 18
    name_y = av_y + (AVATAR_SIZE - USERNAME_FONT_SIZE) // 2 - 6
    draw.text((name_x, name_y), username, font=username_font, fill=USERNAME_COLOR)
    bbox = draw.textbbox((0, 0), username, font=username_font)
    uname_w = bbox[2] - bbox[0]

    # Verified check (text approximation if emoji font not rendering color)
    check_x = name_x + uname_w + 10
    draw.ellipse(
        (check_x, name_y + 8, check_x + USERNAME_FONT_SIZE - 4, name_y + USERNAME_FONT_SIZE + 4),
        fill=VERIFIED_BLUE,
    )
    cf = _get_font(USERNAME_FONT_SIZE - 18, bold=True)
    draw.text(
        (check_x + 8, name_y + 8),
        "✓", font=cf, fill=(255, 255, 255),
    )

    cur_y = av_y + AVATAR_SIZE + 18

    # Tweet text — highlight one word in red if specified
    hl_norm = highlight_word.upper().strip(".,!?\"'") if highlight_word else None
    space_w = draw.textbbox((0, 0), " ", font=tweet_font)[2]
    for line_words in lines:
        x = card_x + CARD_PAD
        for i, w in enumerate(line_words):
            stripped = w.strip(".,!?\"'").upper()
            color = HIGHLIGHT_COLOR if (hl_norm and stripped == hl_norm) else TEXT_COLOR
            draw.text((x, cur_y), w, font=tweet_font, fill=color)
            bbox = draw.textbbox((0, 0), w, font=tweet_font)
            x += (bbox[2] - bbox[0]) + space_w
        cur_y += line_h
    cur_y += 14

    # Footer: two engagement badges (99+) and small icons
    badge_text = "99+"
    badge_pad = 14
    bbox = draw.textbbox((0, 0), badge_text, font=stat_font)
    bw = bbox[2] - bbox[0]
    bh = bbox[3] - bbox[1]
    fx = card_x + CARD_PAD
    fy = cur_y
    for _ in range(2):
        draw.rounded_rectangle(
            (fx, fy, fx + bw + 2 * badge_pad + 30, fy + bh + 2 * badge_pad),
            radius=20, fill=(245, 247, 250),
        )
        # Tiny chat-bubble dot decoration
        draw.ellipse(
            (fx + 12, fy + bh // 2 + 4, fx + 26, fy + bh // 2 + 18),
            fill=STAT_COLOR,
        )
        draw.text((fx + 32, fy + badge_pad - 2), badge_text, font=stat_font, fill=STAT_COLOR)
        fx += bw + 2 * badge_pad + 50

    if out_path:
        img.save(out_path)
    return img


if __name__ == "__main__":
    # Quick self-test
    out = ROOT / "cache" / "card_test.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img = render_card(
        tweet_text='At my college graduation dinner, my WEALTHY uncle asked, "Did the college fund I set up for you cover all four years?"',
        username="RedditDino",
        highlight_word="WEALTHY",
        part_number=1,
        out_path=str(out),
    )
    print(f"wrote {out}  ({img.size})")
