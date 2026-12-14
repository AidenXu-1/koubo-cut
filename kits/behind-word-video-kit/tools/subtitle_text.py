"""两路口播共用的译文检查。与圆窗实际显示规则一起做回归验证。"""
import re

EN_PUNCT = re.compile(r"""(?<![A-Za-z0-9])[.']|[.'](?![A-Za-z0-9])|(?<!\d)[,:]|[,:](?!\d)|[?!;"“”…，。？！：；]""")


def subtitle_english(raw):
    """返回显示文字，空串表示没有有效的单行译文。"""
    if not isinstance(raw, str) or "\n" in raw or "\r" in raw:
        return ""
    text = " ".join(EN_PUNCT.sub("", raw).split())
    if (not re.search(r"[A-Za-z0-9]", text) or re.search(r"[\u3400-\u9fff]", text)
            or re.fullmatch(r"todo|tbd|n/a|placeholder|english|translation|translate|null|undefined", text, re.I)):
        return ""
    return text
