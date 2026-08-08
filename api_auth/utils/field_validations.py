import re
from datetime import datetime


VALID_DATE_FORMAT = "%Y-%m-%d"
VALID_TIME_FORMAT = "%H:%M"
TIME_PATTERN = re.compile(r"^\d{2}:\d{2}$")


def is_email_valid(email):
    # Example: adminuser1@domain.com
    email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return re.match(email_pattern, email) is not None


def is_phone_valid(phone):
    return str(phone).isdigit() and len(str(phone)) <= 16


def is_password_valid(password):
    # At least one uppercase letter, one lowecase letter and one number
    if len(password) < 8: return False
    if not re.search(r"[A-Z]", password): return False
    if not re.search(r"[a-z]", password): return False
    if not re.search(r"[0-9]", password): return False
    return True


def to_timestring(timestamp):
    if isinstance(timestamp, datetime):
        return (
            timestamp.strftime("%b %d, %Y %I:%M %p")
            if timestamp else None
        )
    return None


def is_date_valid(datestring):
    try:
        if datestring:
            return datetime.strptime(datestring, VALID_DATE_FORMAT)
        return None
    except ValueError:
        return None


def datestr_to_date(datestring):
    if is_date_valid(datestring):
        return datetime.strptime(datestring, VALID_DATE_FORMAT).date()
    return None


def is_time_valid(timestring):
    try:
        if timestring:
            return datetime.strptime(timestring, VALID_TIME_FORMAT)
        return None
    except ValueError:
        return None


def timestr_to_time(timestring):
    if is_time_valid(timestring):
        return datetime.strptime(timestring, VALID_DATE_FORMAT).time()
    return None