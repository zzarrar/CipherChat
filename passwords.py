import bcrypt


def hash_password(password):
    """Create a salted bcrypt hash that can be saved in a text file."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("bcrypt accepts at most 72 bytes of UTF-8 password data.")

    salt = bcrypt.gensalt()
    password_hash = bcrypt.hashpw(password_bytes, salt)
    return password_hash.decode("utf-8")


def verify_password(password, stored_hash):
    """Check a password using the salt and cost inside the saved hash."""
    try:
        password_bytes = password.encode("utf-8")
        hash_bytes = stored_hash.encode("utf-8")
        return bcrypt.checkpw(password_bytes, hash_bytes)
    except ValueError:
        # An invalid hash or an overlong password cannot verify.
        return False
