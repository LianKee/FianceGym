"""Published HKEX securities calendar for the paper portfolio.

Source: HKEX CT/075/25 (2026), CT/077/26 (2027). Year coverage is
explicit: never infer a trading session when the annual calendar is missing.
This covers scheduled holidays, not unexpected exchange suspensions.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

HK = ZoneInfo('Asia/Hong_Kong')
# Dates transcribed from the exchange's annual securities-market circulars.
# https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2025/ce_SEHK_CT_075_2025.pdf
# https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2026/cc_SEHK_CT_077_2026.pdf
CALENDAR = {
    2026: (
        frozenset('01-01 02-17 02-18 02-19 04-03 04-06 04-07 05-01 05-25 06-19 07-01 10-01 10-19 12-25'.split()),
        frozenset('02-16 12-24 12-31'.split()),
    ),
    2027: (
        frozenset('01-01 02-08 02-09 03-26 03-29 04-05 05-13 06-09 07-01 09-16 10-01 10-08 12-27'.split()),
        frozenset('02-05 12-24 12-31'.split()),
    ),
}


def session(day):
    """'full', 'half', 'closed', or 'unknown' for a Hong Kong local date."""
    year = CALENDAR.get(day.year)
    if year is None:
        return 'unknown'
    holidays, half_days = year
    key = day.strftime('%m-%d')
    if day.weekday() >= 5 or key in holidays:
        return 'closed'
    return 'half' if key in half_days else 'full'


def is_completed_close(stamp, now):
    """Tencent participates in the HKEX closing auction.

    Official closing auction ends randomly at 16:08–16:10 (12:08–12:10
    on half-days). Accept the actual auction close timestamp or a short
    reporting lag through minute 15, and wait another 30 minutes after
    the latest possible auction close before validating the daily bar.
    https://www.hkex.com.hk/services/trading-hours-and-severe-weather-arrangements/trading-hours/securities-market?sc_lang=en
    """
    local = datetime.fromtimestamp(stamp, HK)
    kind = session(local.date())
    if kind not in ('full', 'half'):
        return False
    base = datetime.combine(local.date(), time(12 if kind == 'half' else 16), HK)
    earliest = (base + timedelta(minutes=8)).timestamp()
    latest = (base + timedelta(minutes=15)).timestamp()
    ready = (base + timedelta(minutes=40)).timestamp()
    return earliest <= stamp <= latest and now >= ready
