"""生成 xian-incident 应用图标（多尺寸 PNG）。用法：python make_icon.py"""
import math
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = (16, 24, 32, 48, 64, 128, 256)
FONT = '/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc'
FONT_FALLBACKS = ('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',)


def font_path():
    for path in (FONT, *FONT_FALLBACKS):
        if os.path.isfile(path):
            return path
    raise SystemExit('未找到 Noto Sans CJK Bold 字体')


def hand_ellipse(cx, cy, rx, ry, wobble, phase, n=160):
    pts = []
    for i in range(n + 1):
        t = 2 * math.pi * i / n
        k = 1 + wobble * math.sin(3 * t + phase) + wobble * .5 * math.sin(5 * t + phase * 2)
        pts.append((cx + rx * k * math.cos(t), cy + ry * k * math.sin(t)))
    return pts


def render(size=1024):
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 1024
    def sc(v): return v * s
    # 背景圆角方块
    d.rounded_rectangle((sc(28), sc(28), sc(996), sc(996)), radius=sc(210), fill=(16, 19, 25, 255))
    # 白色「石」
    font = ImageFont.truetype(font_path(), sc(500))
    box = d.textbbox((0, 0), '石', font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    tx, ty = (size - tw) / 2 - box[0], (size - th) / 2 - box[1] - sc(8)
    d.text((tx, ty), '石', font=font, fill=(248, 248, 250, 255))
    # 红色手绘圈
    pts = hand_ellipse(sc(512), sc(512), sc(398), sc(384), .035, .6)
    d.line(pts, fill=(255, 48, 56, 255), width=int(sc(46)), joint='curve')
    # 两端收笔的小圆点
    for x, y in (pts[0], pts[-1]):
        r = sc(23)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 48, 56, 255))
    # 青色、琥珀色点缀圈
    d.ellipse((sc(842), sc(150), sc(944), sc(252)), outline=(0, 185, 237, 255), width=int(sc(26)))
    d.ellipse((sc(96), sc(760), sc(182), sc(846)), outline=(255, 150, 23, 255), width=int(sc(24)))
    return im


def main():
    base = render(1024)
    for size in SIZES:
        out = base.resize((size, size), Image.Resampling.LANCZOS)
        out.save(os.path.join(HERE, f'xian-incident-{size}.png'))
    base.resize((256, 256), Image.Resampling.LANCZOS).save(os.path.join(HERE, 'xian-incident.png'))
    print('written', HERE)


if __name__ == '__main__':
    main()
