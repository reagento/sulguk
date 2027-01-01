from sulguk import RenderResult

MAX_MESSAGE_LENGTH = 4096


def utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _fit_index(text: str, limit: int) -> int:
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if utf16_len(text[:middle]) <= limit:
            low = middle
        else:
            high = middle - 1
    return low


def _find_break(text: str, max_index: int) -> int:
    prefix = text[:max_index]
    for delimiter in ("\n", " "):
        position = prefix.rfind(delimiter)
        if position > 0:
            return position + 1
    return max_index


def split_result(
    result: RenderResult,
    limit: int = MAX_MESSAGE_LENGTH,
) -> list[RenderResult]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    if utf16_len(result.text) <= limit:
        return [result]

    chunks: list[RenderResult] = []
    rest = result
    while utf16_len(rest.text) > limit:
        max_index = _fit_index(rest.text, limit)
        if max_index == 0:
            raise ValueError("limit is too small to fit the next character")
        break_index = _find_break(rest.text, max_index)
        chunks.append(rest.cut(0, break_index))
        rest = rest.cut(break_index)
    if rest.text:
        chunks.append(rest)
    return chunks
