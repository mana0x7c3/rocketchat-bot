import datetime as dt

from bot import parse_summary_command


def test_parse_valid_summary_command():
    parsed = parse_summary_command("resumen #general 2026-02-05")
    assert parsed is not None
    assert parsed.channel_name == "general"
    assert parsed.date == dt.date(2026, 2, 5)


def test_parse_rejects_invalid_date():
    parsed = parse_summary_command("resumen #general 05-02-2026")
    assert parsed is None


def test_parse_rejects_other_text():
    parsed = parse_summary_command("hola bot")
    assert parsed is None
