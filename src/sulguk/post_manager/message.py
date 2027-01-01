from dataclasses import dataclass

from aiogram.types import InputRichMessage, MessageEntity

from sulguk import RenderResult, transform_html, transform_rich
from .file import load_file
from .params import EditArgs, SendArgs
from .split import split_result


@dataclass(frozen=True)
class TextMessage:
    text: str
    entities: list[MessageEntity]


def load_result(
    filename: str,
    args: SendArgs | EditArgs,
) -> RenderResult | InputRichMessage:
    html = load_file(filename)
    if args.rich is not None:
        return transform_rich(html, mode=args.rich, base_url=args.base_url)
    return transform_html(html, base_url=args.base_url)


def make_text_message(result: RenderResult) -> TextMessage:
    return TextMessage(
        text=result.text,
        entities=[MessageEntity.model_validate(e) for e in result.entities],
    )


def load_message(
    filename: str,
    args: SendArgs | EditArgs,
) -> TextMessage | InputRichMessage:
    result = load_result(filename, args)
    if isinstance(result, InputRichMessage):
        return result
    return make_text_message(result)


def load_messages(
    filename: str,
    args: SendArgs,
) -> list[TextMessage] | InputRichMessage:
    result = load_result(filename, args)
    if isinstance(result, InputRichMessage):
        return result
    results = split_result(result) if args.split else [result]
    return [make_text_message(part) for part in results]
