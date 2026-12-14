"""封面 v3（11-08 用户）：前中后景——背景（原帧）→ 白→浅灰巨字 → 抠出来的人物压在字上。
用法：python3 layered.py <帧目录> <输出目录>（帧目录里要有 a_55.5.png/m_55.5.png、b_3.0.png/m_3.0.png，m_* 由 seg_still.swift 生成）"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance, ImageChops
ASSETS = Path(__file__).resolve().parents[2] / "assets/fonts"
FONT = str(ASSETS / "猴尊宋体.ttf")
EN = str(ASSETS / "Cherolina.otf")
RED = (222, 38, 38)

def load(frame, mask, crop, size, cut_left):
    im = Image.open(frame).convert("RGB"); m = Image.open(mask).convert("L").resize(im.size)
    ImageDraw.Draw(m).rectangle([0, 0, cut_left, im.size[1]], fill=0)      # 去掉画面边上学员的手臂
    m = m.filter(ImageFilter.GaussianBlur(1.2))
    return im.crop(crop).resize(size, Image.LANCZOS), m.crop(crop).resize(size, Image.LANCZOS)

def words(img, parts, size, en, en_k=0.4):
    """parts: [(文字, cx, cy)]；整句按阅读顺序白→浅灰；返回加了字的图和最后一段的框"""
    W, H = img.size; f = ImageFont.truetype(FONT, size)
    total = sum(len(t) for t, _, _ in parts); done = 0
    for t, cx, cy in parts:
        m = Image.new("L", (W, H)); d = ImageDraw.Draw(m); w = d.textlength(t, font=f); x = cx - w / 2; y = cy - size * 0.62
        d.text((x, y), t, font=f, fill=255)
        g = Image.new("RGB", (W, H)); gd = ImageDraw.Draw(g)
        for px in range(W):
            tt = max(0, min(1, (done + len(t) * (px - x) / w) / total)); v = round(255 - 36 * tt)
            gd.line([(px, 0), (px, H)], fill=(v, v, v))
        sh = m.filter(ImageFilter.GaussianBlur(size * 0.045)).point(lambda v: min(255, int(v * 1.1)))
        img.paste(Image.new("RGB", (W, H), (20, 20, 20)), (int(size * 0.02), int(size * 0.035)), sh)
        img.paste(g, (0, 0), m); done += len(t); last = (x, y, w)
    return img, last

def english(img, last, size, en, en_k):
    x, y, w = last; W = img.size[0]
    ef = ImageFont.truetype(EN, int(size * en_k)); ed = ImageDraw.Draw(img); ew = ed.textlength(en, font=ef)
    ex = min(x + w - ew + size * 0.15, W - ew - 30)
    ed.text((ex, y + size * 0.88), en, font=ef, fill=RED, stroke_width=2, stroke_fill=RED)

def compose(bg, person_mask, parts, size, en="i know you don't know", top_dark=0, en_k=0.4):
    base = ImageEnhance.Contrast(ImageEnhance.Color(bg).enhance(0.85)).enhance(1.05)
    person = base.copy()
    back = base.copy()
    if top_dark:                                                     # 只压暗背景层，人物不变暗
        W, H = back.size; g = Image.new("L", (W, H)); gd = ImageDraw.Draw(g)
        for py in range(H): gd.line([(0, py), (W, py)], fill=round(top_dark * max(0, 1 - py / (H * 0.55))))
        back.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), g)
    # 人物在背景层也压一层暗影，前后更分得开
    _, last = words(back, parts, size, en, en_k)
    back.paste(person, (0, 0), person_mask)                           # 人物压在字上
    english(back, last, size, en, en_k)                               # 英文在最上层，不被人挡
    return back

if __name__ == "__main__":
    d, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    # 3:4 手扶头
    bg, m = load(d / "b_3.0.png", d / "m_3.0.png", (120, 110, 1020, 1310), (1080, 1440), 80)
    compose(bg, m, [("人微言轻", 540, 430)], 390, top_dark=110, en_k=0.28).save(out / "封面_3比4.jpg", quality=93)
    # 9:16 手扶头
    bg, m = load(d / "b_3.0.png", d / "m_3.0.png", (60, 0, 1080, 1813), (1080, 1920), 80)
    compose(bg, m, [("人微言轻", 540, 560)], 390, top_dark=110, en_k=0.28).save(out / "封面_9比16.jpg", quality=93)
    # 4:3 分两侧，说话那帧（11-08 用户：封面只要 3:4 和 4:3）
    bg, m = load(d / "a_55.5.png", d / "m_55.5.png", (0, 300, 1080, 1110), (1440, 1080), 100)
    compose(ImageEnhance.Brightness(bg).enhance(0.82), m, [("人微", 285, 420), ("言轻", 1165, 420)], 380, en_k=0.27).save(out / "封面_4比3.jpg", quality=93)
    # 16:9 分两侧，说话那帧
    bg, m = load(d / "a_55.5.png", d / "m_55.5.png", (0, 330, 1080, 938), (1920, 1080), 100)
    compose(ImageEnhance.Brightness(bg).enhance(0.82), m, [("人微", 450, 560), ("言轻", 1500, 560)], 440, en_k=0.26).save(out / "封面_16比9.jpg", quality=93)
