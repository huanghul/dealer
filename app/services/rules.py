"""日程规则（T-03 起：历史判定、长度与时间校验；T-08 扩展冲突检测与多类型规则）。"""

from datetime import date, datetime

NAME_MAX_LENGTH = 50
CONTENT_MAX_LENGTH = 2000

DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M"
DATETIME_FORMAT = "%Y-%m-%d %H:%M"


def today_str(now=None):
    return (now or date.today()).strftime(DATE_FORMAT)


def parse_date(text):
    try:
        return datetime.strptime((text or "").strip(), DATE_FORMAT).date()
    except (TypeError, ValueError):
        return None


def parse_time(text):
    """接受 HH:MM 或 HH:MM:SS，统一返回 HH:MM；非法返回 None。"""
    candidate = (text or "").strip()
    for fmt in (TIME_FORMAT, "%H:%M:%S"):
        try:
            return datetime.strptime(candidate, fmt).strftime(TIME_FORMAT)
        except ValueError:
            continue
    return None


def is_history_end_date(end_date_text, today=None):
    """历史判定：结束日期 < 系统当前日期。"""
    parsed = parse_date(end_date_text)
    if parsed is None:
        return False
    return parsed < (today or date.today())


def is_past_moment(remind_at_text, now=None):
    """提醒时刻是否已过（精确到分钟）。"""
    try:
        moment = datetime.strptime(remind_at_text, DATETIME_FORMAT)
    except (TypeError, ValueError):
        return False
    return moment < (now or datetime.now())
