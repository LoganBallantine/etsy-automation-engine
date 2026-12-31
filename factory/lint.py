"""Lints: cross-compatible formula whitelist, and US English spelling for buyer-facing copy."""
import re

ALLOWED = {"SUM", "SUMIFS", "COUNTIFS", "COUNTA", "COUNTIF", "AVERAGEIFS", "INDEX", "MATCH", "IF", "IFERROR", "AND",
           "OR", "NOT", "MIN", "MAX", "ROUND", "DATE", "YEAR", "MONTH", "DAY", "EDATE", "EOMONTH", "TODAY", "TEXT",
           "REPT", "MOD", "INT", "ROW", "ISBLANK", "ISNUMBER", "LEN", "ABS",
           "INDIRECT"}  # INDIRECT: Google Sheets conditional formats can only read other tabs through it

_STRING = re.compile(r'"(?:[^"]|"")*"')
_FUNC = re.compile(r"([A-Z][A-Z0-9.]*)\s*\(")

# British spellings (and their inflections) that must not reach US buyers.
_UK = re.compile(r"\b(colour\w*|favourite\w*|organis\w*|cheque\w*|catalogue\w*|centre\w*|behaviour\w*|licence\w*|"
                 r"analys(?:e|ed|es|ing)\b|programme\w*|travell\w*|cancell(?:ed|ing)\b|labell\w*|jewellery|grey\w*|"
                 r"mum\b|mums\b|maths\b|practis\w*)", re.I)


def formula_violations(formulas: list[str]) -> list[str]:
    bad: list[str] = []
    for f in formulas:
        body = _STRING.sub('""', f)  # names inside string literals are text, not calls
        if "{" in body:
            bad.append("{array literal}")
        for name in _FUNC.findall(body.upper()):
            if name not in ALLOWED:
                bad.append(name)
    return sorted(set(bad))


def spelling_violations(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in _UK.finditer(text or "")})
