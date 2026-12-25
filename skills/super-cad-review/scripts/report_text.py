# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Preflight visible engineering copy. Never pass SVG path data or appendix rows."""
import re
import unicodedata

# Geometry IDs mix hexadecimal letters and digits. Exempt common drawing labels.
_TECH = re.compile(
    r"(?<![a-z])(?:W\s*C\s*S|object[\s_-]*id|handle|entity[\s_-]*id)(?![a-z])"
    r"|(?:世界|全局)坐标|句柄|实体\s*(?:ID|编号)|图元\s*ID"
    r"|(?<![A-Z0-9甲乙丙])(?:[XY]\s*[:=]\s*[+-]?\d|[XY]\s+[+-]?\d{4,})"
    r"|\*[AUDEX]\d{2,}"
    r"|(?<!\d)[+-]?\d{1,3}(?:,\d{3}){2,}(?:\.\d+)?"
    r"|(?<![A-Z0-9甲乙丙])\d{7,}(?![A-Z0-9])"
    r"|(?<![A-Z0-9甲乙丙])\d{6}(?![A-Z0-9])"
    r"|(?<![A-Z0-9])(?:[A-F0-9]{3,}\s*/\s*)+[0-9A-F]{3,}(?![A-Z0-9])"
    r"|(?<![A-Z0-9甲乙丙])(?:[A-F0-9]{1,8}\s*/\s*)+(?=[A-F0-9]*[A-F])[A-F0-9]{3,}(?![A-Z0-9])"
    r"|(?<![A-Z0-9甲乙丙])(?=[A-F0-9]*[A-F])(?=[A-F0-9]*\d)[A-F0-9]{4,}(?![A-Z0-9])",
    re.I,
)
_LABEL = re.compile(r"(?i)^(?:[ABC]\d{3}|\d{3}F|[A-F]\d{1,2}/[A-F]\d{1,2}|[A-F]\d{1,2}/\d+)$")

def find_technical(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text)
    return list(dict.fromkeys(m[0] for m in _TECH.finditer(normalized)
                               if not _LABEL.fullmatch(m[0])))

def check_body(text: str, context: str = "正文") -> None:
    bad = find_technical(text)
    if bad:
        raise ValueError(f"{context}含技术定位字段，请移至附录 " + "、".join(bad[:6]))

def main():
    import json,sys
    sections=json.load(sys.stdin.buffer)
    if not isinstance(sections,list) or not sections:
        raise ValueError("空白报告")
    for i,s in enumerate(sections,1):
        check_body(s, f"第 {i} 页")

if __name__ == "__main__":
    main()

