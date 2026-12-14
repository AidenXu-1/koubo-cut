"""两路片头共用的实字检查。只核对识别特征，含义、构图和节奏交给剪辑。"""
import re
import subprocess
import unicodedata


def _line(value):
    if not isinstance(value, str) or any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in value):
        return ""
    return value.strip()


def require_chinese(value):
    text = _line(value)
    if (not re.search(r"[\u3400-\u9fff\U00020000-\U000323af]", text)
            or re.search(r"第[一二]行标题|待填写", text)
            or re.sub(r"\W", "", text) in {"中文标题", "待定", "占位"}):
        raise ValueError("片头缺中文实字。按这条口播写一句标题，可单行或分行排")
    return text


def reported_problem(note):
    # “未被挡”“没有被遮挡”是常见的正向复查结果。
    text = re.sub(r"(?:没有|没|未见|未|无|不)(?:被[^，。；\n]{0,6}?)?(?:遮挡|遮住|挡住|盖住|压住|裁切|挡|遮|裁|缺失|错位)", "", note)
    return bool(re.search(r"未见|看不清|没看到|缺失|没出现|未出现|被[^，。；\n]{0,6}?(?:挡|遮|盖|裁|压住)|"
                          r"挡住了|看不到|不可见|未通过|没查|未查|待修|错位|压住了|不存在|"
                          r"(?:没有|没|未)(?:显示|看见|手写|呈现|渲染|导出)", text))


def observed(note, en):
    """沿用逐帧记录，只核对本条手写词和具体观察，不要求照背一种评价。"""
    norm = " ".join(note.lower().split())
    term = r"(?<![a-z0-9])" + re.escape(" ".join(en.lower().split())) + r"(?![a-z0-9])"
    return (bool(re.search(term, norm)) and bool(re.search(r"片头|题字|手写|艺术字|英文字|cherolina", norm))
            and not reported_problem(norm))


def _ink(path, second, box):
    """只筛查实际图像的浅金细笔画，不推断字义、字体或审美。box 为 1080×1920 坐标。"""
    import numpy as np
    # 以同一尺寸复核剪映截图、审片图和成片，亮度差排除大块黄底。
    seek = [] if second is None else ["-ss", str(second)]
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *seek, "-i", str(path), "-frames:v", "1",
                          "-vf", "scale=540:960:flags=lanczos", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    if raw.returncode or len(raw.stdout) != 540*960*3:
        raise ValueError("片头画面无法抽取，请核对完整画面、时点和文件")
    pixels = np.frombuffer(raw.stdout, dtype=np.uint8).reshape(960,540,3)[:480]
    if box:
        x,y,w,h = box
        pixels = pixels[max(0,int((y-h)/2)):int((y+h)/2), max(0,int((x-w*.8)/2)):int((x+w*.8)/2)]
    if min(pixels.shape[:2]) < 9:
        return None
    r,g,b = pixels.astype(np.int16).transpose(2,0,1)
    light = (r + 2*g + b)//4
    inside = np.s_[3:-3,3:-3]
    ink = (r >= 144) & (g >= 131) & (r >= g-12) & (g > b+13) & (r-g < 65)
    across = np.maximum(light[:-6,3:-3],light[6:,3:-3])
    down = np.maximum(light[3:-3,:-6],light[3:-3,6:])
    hits = ink[inside] & (light[inside] - np.minimum(across,down) >= 28)
    if hits.sum() < 12 or min(hits.any(0).sum(),hits.any(1).sum()) < 6:
        return None
    return hits


def reviewed_box(path, rectangles):
    """按画面中手写字的实际活动范围找到复查位置。允许英文跟随标题移动。"""
    hits = _ink(path, None, None)
    if hits is None:
        return None
    best, score = None, 0
    for l,t,r,b in rectangles:
        region = hits[max(0,t//2-3):b//2-3, max(0,l//2-3):r//2-3]
        if min(region.shape) < 6 or min(region.any(0).sum(), region.any(1).sum()) < 6:
            continue
        n = region.sum()
        if n >= 12 and n > score:
            # 转为与剪映相同的中心点、宽高表示，补偿字形边缘与字号框的误差。
            best = [(l+r)/2,(t+b)/2,(r-l)*.72,(b-t)*.55]
            score = n
    return best


def visible_ink(path, *, second=None, box=None, reference=None):
    """成片和同一时刻审过的图对位比笔画，允许压缩和缩放造成的小偏差。"""
    hits = _ink(path, second, box)
    if hits is None:
        return False
    if reference is None:
        return True
    before = _ink(reference, None, box)
    if before is None:
        return False
    from PIL import Image, ImageFilter
    import numpy as np
    around = np.asarray(Image.fromarray(hits.astype(np.uint8)).filter(ImageFilter.MaxFilter(7)))
    return bool(around[before].mean() >= .45)


def require_english(value):
    text = _line(value).lower()
    token = re.sub(r"[^a-z0-9]", "", text)
    if (not re.search("[a-z]", text) or re.search(r"[\u3400-\u9fff]", text)
            or token in {"todo", "tbd", "na", "placeholder", "english", "englishhere", "englishtext",
                         "englishtitle", "yourtitle", "titlehere", "yourtexthere", "loremipsum",
                         "null", "undefined", "xxx", "en"}):
        raise ValueError("片头缺手写英文实字。为本条标题写贴切的英文短语，字幕译文另填")
    return text
