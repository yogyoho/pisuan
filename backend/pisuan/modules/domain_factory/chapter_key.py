"""章节标题归一化：领域知识工厂的章节聚合身份键收口。

0.7 线此函数追加在上游 `pisuan/utils/string_utils.py` 里；上游 0.8 把该文件的 truncate_utf8
移到了 `pisuan/shared/strings.py`。本函数是我方 additions，与上游无关，故独立成模块，
不再去改上游文件。
"""

import re


def normalize_chapter_key(title: str) -> str:
    """章节标题归一化：去前导多级编号 + 去所有内部空白（半角空格、全角空格、制表符等）。

    作为章节聚合身份键（canonical_chapter_key）的统一收口，如「1  总  则」→「总则」。纯编号返回空串。
    """
    text = (title or "").strip()
    if not text:
        return ""
    if re.fullmatch(r"\d+(?:\.\d+)*", text):
        return ""
    while True:
        m = re.match(r"^(\d+(?:\.\d+)*)\s*(\S.*)$", text)
        if not m:
            break
        text = m.group(2).strip()
    # \s 对 str 模式为 Unicode 语义，已覆盖全角空格(U+3000)与制表符
    return re.sub(r"\s+", "", text)
