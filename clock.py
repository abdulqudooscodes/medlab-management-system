"""The lab's own time zone. The admin picks it in Settings."""
from datetime import datetime
from zoneinfo import ZoneInfo, available_timezones

DEFAULT = "Asia/Karachi"
ZONES = sorted(available_timezones())
_current = DEFAULT


def set_zone(name):
    global _current
    _current = name if name in ZONES else DEFAULT


def zone():
    return _current


def now():
    return datetime.now(ZoneInfo(_current)).replace(tzinfo=None)
