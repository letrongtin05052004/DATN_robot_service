"""PBKDF2-SHA256 password hashing & CLI helper for CDT14 Dashboard."""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import os
from pathlib import Path

SCHEME = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 600_000
SALT_BYTES = 16


def hash_password(password: str, iterations: int = DEFAULT_ITERATIONS) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string")
    if iterations < 1000:
        raise ValueError("Iterations must be >= 1000")
    salt = os.urandom(SALT_BYTES)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    salt_b64 = base64.b64encode(salt).decode("ascii")
    dk_b64 = base64.b64encode(dk).decode("ascii")
    return f"{SCHEME}${iterations}${salt_b64}${dk_b64}"


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time verification against an encoded PBKDF2-SHA256 hash."""
    if not isinstance(password, str) or not isinstance(encoded, str):
        return False
    parts = encoded.split("$")
    if len(parts) != 4 or parts[0] != SCHEME:
        return False
    try:
        iterations = int(parts[1])
        if iterations < 1000:
            return False
        salt = base64.b64decode(parts[2].encode("ascii"), validate=True)
        expected = base64.b64decode(parts[3].encode("ascii"), validate=True)
    except Exception:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


# Precomputed dummy hash used to equalize timing when a username does not exist.
DUMMY_HASH = hash_password("cdt14-dummy-timing-guard", iterations=DEFAULT_ITERATIONS)


def write_default_toml(target: Path, iterations: int = DEFAULT_ITERATIONS) -> Path:
    """Write default cdt14.toml with hashed CDT14 (OPERATOR) and fmeiuh (VIEWER) accounts."""
    h_op = hash_password("123", iterations=iterations)
    h_view = hash_password("12345", iterations=iterations)
    content = (
        "# CDT14 Dashboard local configuration (chmod 0600, gitignored)\n"
        "[server]\n"
        'bind = "0.0.0.0:8080"\n'
        "tls = false\n"
        "\n"
        "[users.CDT14]\n"
        'role = "OPERATOR"\n'
        f'hash = "{h_op}"\n'
        "\n"
        "[users.fmeiuh]\n"
        'role = "VIEWER"\n'
        f'hash = "{h_view}"\n'
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    os.chmod(target, 0o600)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="CDT14 Dashboard PBKDF2 password utility")
    parser.add_argument("--init-default", metavar="PATH", help="Generate default cdt14.toml with chmod 0600")
    parser.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS, help="PBKDF2 iterations")
    args = parser.parse_args()
    if args.init_default:
        out = write_default_toml(Path(args.init_default), iterations=args.iterations)
        print(f"Wrote {out} (mode 0600)")
        return
    pw = getpass.getpass("Password: ")
    print(hash_password(pw, iterations=args.iterations))


if __name__ == "__main__":
    main()
