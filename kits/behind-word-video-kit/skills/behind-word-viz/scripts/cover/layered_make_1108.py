"""1108 六条封面：前中后景（原帧→巨字→抠像人物压字），3:4 + 4:3。用法 python3 make.py <输出根目录>"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import sys, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageFont, ImageFilter, ImageEnhance
from layered import compose, FONT
H = Path(__file__).parent
SPEC = {  # 主字（≤4）、4:3 左右拆分、英文
 1: ("这行没了", ("这行", "没了"), "in three months"),
 2: ("只拼专注", ("只拼", "专注"), "focus wins"),
 3: ("别选火的", ("别选", "火的"), "pick what you love"),
 4: ("AI缺人", ("AI", "缺人"), "yet no jobs"),
 5: ("我不服", ("我", "不服"), "i don't buy it"),
 6: ("先学两周", ("先学", "两周"), "two weeks first"),
}
def fit(text, size, maxw):
    f = ImageFont.truetype(FONT, size)
    w = f.getlength(text)
    return int(size * min(1, maxw / w))
def head(mask):
    a = np.asarray(mask) > 128
    rows = np.where(a.sum(1) > 40)[0]; top = rows[0]
    band = a[top:top + 300]; cols = np.where(band.any(0))[0]
    return top, cols.min(), cols.max()
def go(c, outdir):
    text, (l, r), en = SPEC[c]
    fr = Image.open(H / f"f{c}.png").convert("RGB")
    m = Image.open(H / f"m{c}.png").convert("L").resize(fr.size).filter(ImageFilter.GaussianBlur(1.5))
    top, hx0, hx1 = head(m); W0, H0 = fr.size
    # 3:4：1440×1920 裁窗，头顶落在 34% 高处 → 1080×1440
    y0 = max(0, min(H0 - 1920, top - int(0.34 * 1920)))
    bg = fr.crop((0, y0, 1440, y0 + 1920)).resize((1080, 1440), Image.LANCZOS)
    mm = m.crop((0, y0, 1440, y0 + 1920)).resize((1080, 1440), Image.LANCZOS)
    s = fit(text, 390, 1000)
    compose(bg, mm, [(text, 540, 430)], s, en=en, top_dark=110, en_k=0.28 * 390 / s if s < 390 else 0.28).convert("RGB").save(outdir / "封面_3比4.jpg", quality=93)
    # 4:3（竖拍原片）：右边放 3:4 人物，背后同帧放大虚化压暗，左边两行字
    y0 = max(0, min(H0 - 1920, top - int(0.30 * 1920)))
    fg = fr.crop((0, y0, 1440, y0 + 1920)).resize((810, 1080), Image.LANCZOS)
    fm = m.crop((0, y0, 1440, y0 + 1920)).resize((810, 1080), Image.LANCZOS)
    bg = fr.crop((0, y0, 1440, y0 + 1080)).resize((1440, 1080)).filter(ImageFilter.GaussianBlur(28))
    bg = ImageEnhance.Brightness(bg).enhance(0.55)
    feather = Image.new("L", (810, 1080), 255)
    for i in range(140):
        feather.paste(round(255 * i / 140), (i, 0, i + 1, 1080))
    bg.paste(fg, (630, 0), feather)
    pm = Image.new("L", (1440, 1080)); pm.paste(fm, (630, 0))
    s = min(fit(l, 330, 620), fit(r, 330, 620))
    compose(bg, pm, [(l, 340, 400), (r, 340, 400 + s * 1.08)], s, en=en, en_k=0.3).convert("RGB").save(outdir / "封面_4比3.jpg", quality=93)
    print(c, "head", top, hx0, hx1)
if __name__ == "__main__":
    out = Path(sys.argv[1])
    for c in SPEC:
        d = out / f"c{c}"; d.mkdir(parents=True, exist_ok=True); go(c, d)
