import asyncio
import logging
from collections.abc import Awaitable, Callable

from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    ChatFullInfo,
    InputRichMessage,
    LinkPreviewOptions,
    Message,
    MessageOriginChannel,
    ReplyParameters,
)

from .chat_info import get_chat
from .exceptions import LinkedMessageNotFoundError
from .links import make_link, unparse_link
from .message import TextMessage, load_messages
from .params import SendArgs

logger = logging.getLogger(__name__)


def is_linked_message(candidate: Message, post: Message) -> bool:
    origin = candidate.forward_origin
    return (
        isinstance(origin, MessageOriginChannel)
        and origin.chat.id == post.chat.id
        and origin.message_id == post.message_id
    )


async def get_linked_message_chat(
    bot: Bot,
    chat: ChatFullInfo,
    message: Message,
    pause: float = 1,
    interval: float = 10,
    retries: int = 10,
) -> Message | None:
    if not chat.linked_chat_id:
        return None
    await asyncio.sleep(pause)
    for _ in range(retries):
        linked_chat = await get_chat(bot, chat_id=chat.linked_chat_id)
        pinned_message = linked_chat.pinned_message
        if not pinned_message:
            logger.info("No pinned message, retrying")
        elif not is_linked_message(pinned_message, message):
            logger.info("Pinned message is not the one we wait for, retrying")
        else:
            return linked_chat.pinned_message
        await asyncio.sleep(interval)
    return None


class EventListener:
    def __init__(self) -> None:
        self.message: Message | None = None

    async def on_message(
        self,
        message: Message,
        dispatcher: Dispatcher,
    ) -> None:
        self.message = message
        await dispatcher.stop_polling()


async def get_linked_message_polling(
    bot: Bot,
    chat: ChatFullInfo,
    message: Message,
) -> Message | None:
    if not chat.linked_chat_id:
        return None

    dp = Dispatcher()
    listener = EventListener()
    dp.message(
        F.chat.id == chat.linked_chat_id,
        F.forward_origin.chat.id == message.chat.id,
        F.forward_origin.message_id == message.message_id,
    )(listener.on_message)
    await asyncio.wait_for(dp.start_polling(bot), timeout=10)
    return listener.message


LinkedMessageLookup = Callable[
    [Bot, ChatFullInfo, Message],
    Awaitable[Message | None],
]
get_linked_message: dict[str, LinkedMessageLookup] = {
    "poll": get_linked_message_polling,
    "getChat": get_linked_message_chat,
}


async def send_message(
    bot: Bot,
    chat_id: int,
    content: TextMessage | InputRichMessage,
    reply_parameters: ReplyParameters | None = None,
) -> Message:
    if isinstance(content, InputRichMessage):
        return await bot.send_rich_message(
            chat_id=chat_id,
            rich_message=content,
            reply_parameters=reply_parameters,
        )
    return await bot.send_message(
        chat_id=chat_id,
        text=content.text,
        entities=content.entities,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_parameters=reply_parameters,
    )


async def send_file(
    bot: Bot,
    chat_id: int,
    filename: str,
    args: SendArgs,
    reply_to: int | None = None,
) -> list[Message]:
    content = load_messages(filename, args)
    parts: list[TextMessage | InputRichMessage]
    if isinstance(content, InputRichMessage):
        parts = [content]
    else:
        parts = content

    sent: list[Message] = []
    reply_parameters = (
        ReplyParameters(message_id=reply_to) if reply_to is not None else None
    )
    for part in parts:
        message = await send_message(
            bot,
            chat_id=chat_id,
            content=part,
            reply_parameters=reply_parameters,
        )
        sent.append(message)
        if reply_to is not None:
            reply_parameters = ReplyParameters(message_id=message.message_id)
    return sent


async def send(bot: Bot, args: SendArgs) -> None:
    chat = await get_chat(bot, args.destination.group_id)
    post_parts = await send_file(bot, chat.id, args.file[0], args)
    message = post_parts[0]
    message_link = make_link(chat, message)
    logger.info("Message sent: %s", unparse_link(message_link))
    for part in post_parts[1:]:
        part_link = make_link(chat, part)
        logger.info("Message part sent: %s", unparse_link(part_link))
    if len(args.file) < 2:
        return
    linked_message = await get_linked_message[args.mode](bot, chat, message)
    if not linked_message:
        logger.error("Cannot load linked message to leave a comment")
        raise LinkedMessageNotFoundError("No linked message found")
    for file in args.file[1:]:
        comment_parts = await send_file(
            bot,
            chat_id=linked_message.chat.id,
            filename=file,
            args=args,
            reply_to=linked_message.message_id,
        )
        for comment in comment_parts:
            comment_link = make_link(chat, message, comment)
            logger.info("Comment sent: %s", unparse_link(comment_link))
