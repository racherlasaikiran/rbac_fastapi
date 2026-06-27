import re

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


