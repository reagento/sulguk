import pytest

from sulguk import UnknownTagMode, transform_html


def test_unknown_tag_default_raises():
    with pytest.raises(ValueError, match="Unsupported tag: custom-tag"):
        transform_html("<p>a<custom-tag>x</custom-tag>b</p>")


def test_unknown_tag_raise_mode():
    with pytest.raises(ValueError, match="Unsupported tag: custom-tag"):
        transform_html(
            "<p>a<custom-tag>x</custom-tag>b</p>",
            unknown_tag_mode=UnknownTagMode.RAISE,
        )


def test_unknown_tag_ignore_skips_subtree_and_keeps_tail():
    result = transform_html(
        "<p>a<custom-tag><b>hidden</b><other>deep</other></custom-tag> b</p>",
        unknown_tag_mode=UnknownTagMode.IGNORE,
    )

    assert result.text == "a b\n\n"
    assert result.entities == []


def test_unknown_tag_span_renders_inline():
    result = transform_html(
        "<p>a<custom-tag>hello</custom-tag>b</p>",
        unknown_tag_mode=UnknownTagMode.SPAN,
    )

    assert result.text == "ahellob\n\n"
    assert result.entities == []


def test_unknown_tag_span_preserves_nested_entities():
    result = transform_html(
        "<p>a<custom-tag><b>bold</b></custom-tag>b</p>",
        unknown_tag_mode=UnknownTagMode.SPAN,
    )

    assert result.text == "aboldb\n\n"
    assert result.entities == [{"type": "bold", "offset": 1, "length": 4}]


def test_unknown_tag_div_renders_block():
    result = transform_html(
        "a<custom-tag>hello</custom-tag>b",
        unknown_tag_mode=UnknownTagMode.DIV,
    )

    assert result.text == "a\nhello\nb"
    assert result.entities == []


def test_unknown_tag_mode_accepts_string_value():
    result = transform_html(
        "<p>a<custom-tag>hello</custom-tag>b</p>",
        unknown_tag_mode="span",  # type: ignore[arg-type]
    )

    assert result.text == "ahellob\n\n"


def test_unknown_tag_mode_rejects_invalid_value():
    with pytest.raises(ValueError, match="not a valid UnknownTagMode"):
        transform_html("<p>a</p>", unknown_tag_mode="invalid")  # type: ignore[arg-type]
