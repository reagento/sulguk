import asyncio
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot
from aiogram.types import Chat, ChatFullInfo, Message, MessageOriginChannel

from sulguk import transform_html, transform_rich
from sulguk.post_manager.editor import edit
from sulguk.post_manager.exceptions import MessageTooLongError
from sulguk.post_manager.params import parse_args
from sulguk.post_manager.sender import (
    get_linked_message,
    is_linked_message,
    send,
)

CHANNEL = Chat(id=1, type="channel", username="channel")
GROUP = Chat(id=2, type="supergroup")
HTML = '<a href="post">Post</a>'
BASE = "https://example.com/"
LONG_HTML = "<b>" + " ".join(["word"] * 1000) + "</b>"


@pytest.fixture
def bot():
    bot = AsyncMock(spec=Bot)
    bot.get_chat.return_value = ChatFullInfo.model_construct(
        id=CHANNEL.id,
        username=CHANNEL.username,
        linked_chat_id=GROUP.id,
    )
    return bot


@pytest.fixture
def post(tmp_path):
    path = tmp_path / "post.html"
    path.write_text(HTML)
    return str(path)


def test_rich_default():
    args = parse_args(["send", "@channel", "post.html", "--rich"])
    assert args.rich == "html"


def test_split_flag_disabled_by_default():
    args = parse_args(["send", "@channel", "post.html"])
    assert not args.split


def test_split_flag_enabled():
    args = parse_args(["send", "@channel", "post.html", "--split"])
    assert args.split


def test_split_conflicts_with_rich():
    with pytest.raises(SystemExit):
        parse_args(["send", "@channel", "post.html", "--split", "--rich"])


def test_edit_rejects_split():
    with pytest.raises(SystemExit):
        parse_args(
            [
                "edit",
                "https://t.me/channel/12",
                "post.html",
                "--split",
            ],
        )


def test_send_text(bot, post):
    args = parse_args(["send", "@channel", post])
    asyncio.run(send(bot, args))
    assert bot.send_message.await_args.kwargs["text"] == "Post"


@pytest.mark.parametrize("mode", ["html", "blocks"])
def test_send_rich(bot, post, tmp_path, monkeypatch, mode):
    comment = tmp_path / "comment.html"
    comment.write_text("Comment")
    linked = Message(message_id=34, date=1, chat=GROUP)
    lookup = AsyncMock(return_value=linked)
    monkeypatch.setitem(get_linked_message, "poll", lookup)
    args = parse_args(
        [
            "send",
            "@channel",
            post,
            str(comment),
            "--rich",
            mode,
            "--base-url",
            BASE,
        ],
    )
    asyncio.run(send(bot, args))

    sent, reply = bot.send_rich_message.await_args_list
    assert sent.kwargs["chat_id"] == CHANNEL.id
    assert sent.kwargs["rich_message"] == transform_rich(HTML, mode, BASE)
    assert reply.kwargs["chat_id"] == GROUP.id
    assert reply.kwargs["reply_parameters"].message_id == linked.message_id
    assert reply.kwargs["rich_message"] == transform_rich("Comment", mode)


def test_edit_post(bot, post):
    args = parse_args(["edit", "https://t.me/channel/12", post])
    asyncio.run(edit(bot, args))
    data = bot.edit_message_text.await_args.kwargs
    assert (data["chat_id"], data["message_id"]) == (CHANNEL.id, 12)
    assert data["text"] == "Post"


def test_edit_rich_comment(bot, post):
    args = parse_args(
        [
            "edit",
            "https://t.me/channel/12?comment=56",
            post,
            "--rich",
        ],
    )
    asyncio.run(edit(bot, args))
    bot.edit_message_text.assert_awaited_once_with(
        chat_id=GROUP.id,
        message_id=56,
        rich_message=transform_rich(HTML),
    )


def test_linked_message():
    origin = MessageOriginChannel(date=1, chat=CHANNEL, message_id=12)
    linked = Message(message_id=34, date=1, chat=GROUP, forward_origin=origin)
    post = Message(message_id=12, date=1, chat=CHANNEL)
    assert is_linked_message(linked, post)
    other_post = Message(message_id=13, date=1, chat=CHANNEL)
    other_chat = Message(message_id=12, date=1, chat=GROUP)
    assert not is_linked_message(linked, other_post)
    assert not is_linked_message(linked, other_chat)


def test_send_without_split_sends_single_message(bot, tmp_path):
    path = tmp_path / "long.html"
    path.write_text(LONG_HTML)
    bot.send_message.return_value = Message(
        message_id=10,
        date=1,
        chat=CHANNEL,
    )
    args = parse_args(["send", "@channel", str(path)])

    asyncio.run(send(bot, args))

    assert bot.send_message.await_count == 1
    text = bot.send_message.await_args.kwargs["text"]
    assert text == transform_html(LONG_HTML).text


def test_send_long_post_with_split(bot, tmp_path):
    path = tmp_path / "long.html"
    path.write_text(LONG_HTML)
    bot.send_message.side_effect = [
        Message(message_id=10, date=1, chat=CHANNEL),
        Message(message_id=11, date=1, chat=CHANNEL),
    ]
    args = parse_args(["send", "@channel", str(path), "--split"])

    asyncio.run(send(bot, args))

    calls = bot.send_message.await_args_list
    assert len(calls) == 2
    texts = [call.kwargs["text"] for call in calls]
    assert "".join(texts) == transform_html(LONG_HTML).text
    assert all(len(text.encode("utf-16-le")) // 2 <= 4096 for text in texts)
    assert all(call.kwargs["chat_id"] == CHANNEL.id for call in calls)
    assert all(call.kwargs["reply_parameters"] is None for call in calls)
    first_entity = calls[0].kwargs["entities"][0]
    second_entity = calls[1].kwargs["entities"][0]
    assert (first_entity.type, first_entity.offset, first_entity.length) == (
        "bold",
        0,
        4095,
    )
    assert (
        second_entity.type,
        second_entity.offset,
        second_entity.length,
    ) == (
        "bold",
        0,
        904,
    )


def test_send_long_comment_replies_chain(bot, tmp_path, monkeypatch):
    post = tmp_path / "post.html"
    post.write_text("Post")
    comment = tmp_path / "comment.html"
    comment.write_text(LONG_HTML)
    linked = Message(message_id=34, date=1, chat=GROUP)
    lookup = AsyncMock(return_value=linked)
    monkeypatch.setitem(get_linked_message, "poll", lookup)
    bot.send_message.side_effect = [
        Message(message_id=10, date=1, chat=CHANNEL),
        Message(message_id=50, date=1, chat=GROUP),
        Message(message_id=51, date=1, chat=GROUP),
    ]
    args = parse_args(
        [
            "send",
            "@channel",
            str(post),
            str(comment),
            "--split",
        ],
    )

    asyncio.run(send(bot, args))

    calls = bot.send_message.await_args_list
    assert len(calls) == 3
    main, first, second = calls
    assert main.kwargs["chat_id"] == CHANNEL.id
    assert main.kwargs["reply_parameters"] is None
    assert first.kwargs["chat_id"] == GROUP.id
    assert first.kwargs["reply_parameters"].message_id == linked.message_id
    assert second.kwargs["chat_id"] == GROUP.id
    assert second.kwargs["reply_parameters"].message_id == 50
    comment_text = "".join(
        [
            first.kwargs["text"],
            second.kwargs["text"],
        ],
    )
    assert comment_text == transform_html(LONG_HTML).text


def test_edit_long_message_fails(bot, tmp_path):
    path = tmp_path / "long.html"
    path.write_text(LONG_HTML)
    args = parse_args(["edit", "https://t.me/channel/12", str(path)])

    with pytest.raises(MessageTooLongError):
        asyncio.run(edit(bot, args))

    bot.edit_message_text.assert_not_awaited()
