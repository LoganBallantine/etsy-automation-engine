from factory import lint


def test_allows_whitelist():
    assert lint.formula_violations(['=IFERROR(SUMIFS(A:A,B:B,">="&C1),0)', "=REPT(\"█\",ROUND(A1/B1*10,0))"]) == []


def test_flags_query_arrayformula_xlookup():
    v = lint.formula_violations(["=QUERY(A:B,\"select A\")", "=ARRAYFORMULA(A1:A5*2)", "=XLOOKUP(1,A:A,B:B)", "={1,2,3}"])
    assert {"QUERY", "ARRAYFORMULA", "XLOOKUP", "{array literal}"} <= set(v)


def test_ignores_function_names_inside_strings():
    assert lint.formula_violations(['="FILTER"&A1', '=IF(A1="UNIQUE(x)",1,0)']) == []


def test_flags_colour_favourite():
    assert set(lint.spelling_violations("Pick a Colour for your favourite category")) == {"colour", "favourite"}


def test_allows_color():
    assert lint.spelling_violations("Pick a color, organize your favorites, write a check") == []


def test_practice_noun_allowed():
    assert lint.spelling_violations("Best practice tips") == []
