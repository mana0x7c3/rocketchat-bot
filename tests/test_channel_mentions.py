import datetime as dt

from bot import message_is_new_enough, should_respond_in_channel


def test_should_respond_in_channel_when_mentioned():
    assert should_respond_in_channel("hola @redbot puedes ayudar?", "redbot")


def test_should_not_respond_without_mention():
    assert not should_respond_in_channel("hola equipo", "redbot")


def test_message_is_new_enough_after_startup():
    startup = dt.datetime(2026, 2, 5, 20, 0, 0, tzinfo=dt.timezone.utc)
    message = {"ts": "2026-02-05T20:00:01.000Z"}
    assert message_is_new_enough(message, startup)


def test_message_is_not_new_enough_before_startup():
    startup = dt.datetime(2026, 2, 5, 20, 0, 0, tzinfo=dt.timezone.utc)
    message = {"ts": "2026-02-05T19:59:59.000Z"}
    assert not message_is_new_enough(message, startup)
