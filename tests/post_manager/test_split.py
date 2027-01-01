import pytest

from sulguk import RenderResult, transform_html
from sulguk.data import MessageEntity
from sulguk.post_manager.split import split_result, utf16_len


def bold(offset: int, length: int) -> MessageEntity:
    return MessageEntity(type="bold", offset=offset, length=length)


def test_utf16_len():
    assert utf16_len("abc") == 3
    assert utf16_len("😀") == 2
    assert utf16_len("") == 0


def test_split_short_result_returns_same_result():
    result = RenderResult(text="hello", entities=[bold(0, 5)])

    assert split_result(result, limit=5) == [result]


def test_split_empty_result():
    result = RenderResult(text="", entities=[])

    assert split_result(result) == [result]


def test_split_hard_cut_without_spaces():
    result = RenderResult(text="abcdefghij", entities=[bold(0, 10)])

    chunks = split_result(result, limit=4)

    assert [chunk.text for chunk in chunks] == ["abcd", "efgh", "ij"]
    assert [chunk.entities for chunk in chunks] == [
        [bold(0, 4)],
        [bold(0, 4)],
        [bold(0, 2)],
    ]


def test_split_uses_utf16_length():
    result = RenderResult(text="a😀b😀c", entities=[])

    chunks = split_result(result, limit=3)

    assert [chunk.text for chunk in chunks] == ["a😀", "b😀", "c"]
    assert all(utf16_len(chunk.text) <= 3 for chunk in chunks)


def test_split_prefers_newline():
    result = RenderResult(text="hello\nworld", entities=[])

    chunks = split_result(result, limit=8)

    assert [chunk.text for chunk in chunks] == ["hello\n", "world"]


def test_split_prefers_space_without_newline():
    result = RenderResult(text="hello world", entities=[])

    chunks = split_result(result, limit=8)

    assert [chunk.text for chunk in chunks] == ["hello ", "world"]


def test_split_prefers_newline_over_space():
    result = RenderResult(text="a\nb cdefg", entities=[])

    chunks = split_result(result, limit=8)

    assert [chunk.text for chunk in chunks] == ["a\n", "b cdefg"]


def test_split_clips_and_shifts_entities():
    result = transform_html("<b>Hello world</b>")

    chunks = split_result(result, limit=7)

    assert [chunk.text for chunk in chunks] == ["Hello ", "world"]
    assert chunks[0].entities == [bold(0, 6)]
    assert chunks[1].entities == [bold(0, 5)]


@pytest.mark.parametrize("limit", [2, 3, 5, 10, 4096])
def test_split_chunks_fit_limit_and_keep_text(limit):
    text = "one two\nthree four😀five six"
    result = RenderResult(text=text, entities=[bold(0, 10)])

    chunks = split_result(result, limit=limit)

    assert "".join(chunk.text for chunk in chunks) == text
    assert all(utf16_len(chunk.text) <= limit for chunk in chunks)


def test_split_rejects_non_positive_limit():
    result = RenderResult(text="abc", entities=[])

    with pytest.raises(ValueError):
        split_result(result, limit=0)


def test_split_rejects_limit_too_small_for_emoji():
    result = RenderResult(text="😀", entities=[])

    with pytest.raises(ValueError):
        split_result(result, limit=1)
