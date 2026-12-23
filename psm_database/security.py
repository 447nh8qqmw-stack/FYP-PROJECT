"""Password hashing (standard library only, no plaintext passwords)."""
import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000          # OWASP 2023 recommendation for PBKDF2-HMAC-SHA256
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128


def validate_password_strength(password: str, emel: str = "") -> None:
    """Raise ValueError if the password is too weak to be accepted."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Kata laluan mesti sekurang-kurangnya {MIN_PASSWORD_LENGTH} aksara.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"Kata laluan tidak boleh melebihi {MAX_PASSWORD_LENGTH} aksara.")
    if password.strip() != password:
        raise ValueError("Kata laluan tidak boleh bermula atau berakhir dengan ruang kosong.")
    if emel and password.lower() == emel.strip().lower():
        raise ValueError("Kata laluan tidak boleh sama dengan emel.")
    if len(set(password)) < 4:
        raise ValueError("Kata laluan terlalu mudah (terlalu sedikit aksara berbeza).")


def hash_password(password: str) -> str:
    """Return 'pbkdf2_sha256$iterations$salt_hex$hash_hex' with a random salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"{ALGORITHM}${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time check of a password against a stored hash."""
    try:
        algorithm, iterations, salt_hex, hash_hex = stored_hash.split("$")
        if algorithm != ALGORITHM:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False
