import json
import os
from getpass import getpass
from pathlib import Path
from string import ascii_letters, digits
from threading import Lock
from time import monotonic
from uuid import UUID, uuid4

from passwords import hash_password, verify_password

DEFAULT_DATA_DIR = Path(__file__).parent / "data"
DATA_DIR = Path(os.getenv("CIPHERCHAT_DATA_DIR", DEFAULT_DATA_DIR))
ACCOUNTS_DIR = DATA_DIR / "accounts"
ALLOWED_CHARACTERS = ascii_letters + digits + "_"
MAX_FAILURES = 3
COOLDOWN_SECONDS = 30
LOGIN_PAUSED = f"Login is paused for {COOLDOWN_SECONDS} seconds after {MAX_FAILURES} failed attempts."

login_locks = {}
failed_logins = {}


def normalize_username(name):
    name = name.strip()
    if not 1 <= len(name) <= 32:
        raise ValueError("Use 1-32 characters for the username.")

    for character in name:
        if character not in ALLOWED_CHARACTERS:
            raise ValueError("Use only letters A-Z, digits or underscores.")

    return name.lower()


def load_account(username):
    username = normalize_username(username)
    path = ACCOUNTS_DIR / f"{username}.json"
    try:
        with open(path, "r", encoding="utf-8") as file:
            account = json.load(file)
    except FileNotFoundError:
        return None

    if not isinstance(account, dict) or account.get("username") != username:
        raise ValueError("The saved account has an invalid username.")
    if not isinstance(account.get("user_id"), str) or "password_hash" not in account:
        raise ValueError("The saved account is incomplete.")
    stored_hash = account["password_hash"]
    if stored_hash is not None and not isinstance(stored_hash, str):
        raise ValueError("The saved password hash is invalid.")
    UUID(account["user_id"])  # Check that the saved ID is a valid UUID.
    return account


def user_id_reply(name):
    try:
        username = normalize_username(name)
    except ValueError:
        return "Usage: /id <username> (1-32 letters A-Z, digits, or underscores)."

    try:
        account = load_account(username)
    except (OSError, ValueError):
        return "The server couldn't read this account."

    if account is None or account["password_hash"] is None:
        return "User does not exist."
    return f"User ID for {username}: {account['user_id']}"


def register_user(username, password):
    username = normalize_username(username)
    if len(password) < 8:
        raise ValueError("Use at least 8 characters for the password.")

    ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = ACCOUNTS_DIR / f"{username}.json"
    temporary_path = path.with_suffix(".tmp")

    created_temp = False
    try:
        # "x" creates the file only if no other signup has it.
        with open(temporary_path, "x", encoding="utf-8") as file:
            created_temp = True
            account = load_account(username)
            if account is None:
                account = {"username": username, "user_id": str(uuid4())}
            elif account["password_hash"] is not None:
                raise ValueError("That username is already registered.")

            # An old /id lookup may have saved an ID before registration.
            account["password_hash"] = hash_password(password)
            json.dump(account, file, indent=4)

        temporary_path.replace(path)
    except FileExistsError:
        raise ValueError(
            "Registration is already in progress for this username."
        ) from None
    except (OSError, ValueError, KeyboardInterrupt):
        if created_temp:
            temporary_path.unlink(missing_ok=True)
        raise

    return account["user_id"]


def login_user(username, password):
    account = load_account(username)
    if account is None or account["password_hash"] is None:
        return None

    username = account["username"]
    # setdefault() saves a new lock or returns the one already saved for this user.
    lock = login_locks.setdefault(username, Lock())

    # The lock lets only one login attempt at a time check this account.
    with lock:
        # get() returns (0, 0) if this user has no recorded failures.
        failed_attempts, last_failure_time = failed_logins.get(username, (0, 0))

        # monotonic() gives a stopwatch reading in seconds.
        seconds_since_last_failure = monotonic() - last_failure_time
        if seconds_since_last_failure >= COOLDOWN_SECONDS:
            failed_attempts = 0
        elif failed_attempts >= MAX_FAILURES:
            raise ValueError(LOGIN_PAUSED)

        if verify_password(password, account["password_hash"]):
            # pop() removes the entry. None avoids an error if it's already missing.
            failed_logins.pop(username, None)
            return account["user_id"]

        # Save the count and the latest failure time in the server's memory.
        failed_attempts += 1
        failed_logins[username] = (failed_attempts, monotonic())

        # Tell the user as soon as the third attempt fails.
        if failed_attempts >= MAX_FAILURES:
            raise ValueError(LOGIN_PAUSED)
        return None


if __name__ == "__main__":
    username = input("Create username: ")
    password = getpass("Create password (at least 8 characters): ")
    confirmation = getpass("Confirm password: ")

    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    try:
        user_id = register_user(username, password)
    except ValueError as error:
        raise SystemExit(str(error))
    except OSError as error:
        raise SystemExit(f"Could not read or save the account: {error}")

    print("Registration successful. User ID:", user_id)
