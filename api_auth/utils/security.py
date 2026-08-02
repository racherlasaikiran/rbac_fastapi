import secrets, random, string
from jose import jwt
from settings import env
from passlib.context import CryptContext
from datetime import datetime, timedelta, timezone


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
PEPPER = env.get("API_KEY_PEPPER")
HASH_ALGORITHM = "HS384" # Fixed throughout - DO NOT CHANGE!!!
AUTH_SCHEME = "Bearer" # Fixed throughout - DO NOT CHANGE!!!

# Login password associated methods

def generate_random_password():
    length = random.randint(8, 16)
    required = [
        random.choice(string.ascii_lowercase),
        random.choice(string.ascii_uppercase),
        random.choice(string.digits),
    ]
    remaining_length = length - len(required)
    all_chars = string.ascii_letters + string.digits
    required += random.choices(all_chars, k=remaining_length)
    random.shuffle(required)
    return ''.join(required)


def hash_password(password: str):
    return pwd_context.hash(password)


def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)


# Access and refresh tokens

def generate_access_jwt(user_obj):
    # Stateless access_token JWT for user login - authentication
    expire = datetime.now(timezone.utc) + timedelta(hours=12)
    payload = {
        "user_id": user_obj.id,
        "exp": expire,
        "iat": datetime.now(timezone.utc)
    }
    token = jwt.encode(payload, env.get("SECRET_KEY"), algorithm="HS384")
    return token


def generate_refresh_jwt(user_obj):
    # Stateful refresh_token JWT for persistence over longer duration
    expire = datetime.now(timezone.utc) + timedelta(days=30)
    payload = {
        "user_id": user_obj.id,
        "exp": expire,
        "iat": datetime.now(timezone.utc)
    }
    token = jwt.encode(payload, env.get("SECRET_KEY"), algorithm="HS384")
    return token


def decode_jwt(token):
    payload = jwt.decode(token=token, key=env.get("SECRET_KEY"), algorithms=["HS384"])
    return payload


# API Keys (off the frontend)

def generate_access_key():
    return secrets.token_hex(16)


def generate_secret():
    return secrets.token_urlsafe(48)


def hash_secret(secret):
    combined = secret + PEPPER
    return pwd_context.hash(combined)


def verify_secret(secret, stored_hash):
    # Secret is stateless, show to user only once, or notify over other medium (email)
    combined = secret + PEPPER
    return pwd_context.verify(combined, stored_hash)


def generate_api_key():
    # Stateful API key for restricted data access - authorization
    access_key = generate_access_key()
    secret = generate_secret()
    secret_hash = hash_secret(secret)
    return {
        "access_key": access_key, # store against user
        "secret_hash": secret_hash, # store against user
        "secret": secret,   # show once to copy over clipboard
    }

