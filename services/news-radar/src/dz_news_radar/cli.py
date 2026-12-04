from __future__ import annotations

import argparse
from getpass import getpass

from .auth import hash_password
from .config import get_settings
from .database import connect, initialize_database
from .normalization import utc_now


def reset_admin_password() -> int:
    parser = argparse.ArgumentParser(description="Reset the local DZ MEDIA administrator password.")
    parser.add_argument("--username", default="admin", help="Existing local administrator username.")
    args = parser.parse_args()

    password = getpass("New password (minimum 12 characters): ")
    confirmation = getpass("Confirm new password: ")
    if password != confirmation:
        print("Passwords do not match.")
        return 2
    if len(password) < 12 or len(password) > 128:
        print("Password must be between 12 and 128 characters.")
        return 2

    settings = get_settings()
    initialize_database(settings.database_path)
    with connect(settings.database_path) as connection:
        user = connection.execute(
            "SELECT id FROM admin_users WHERE username = ?",
            (args.username.strip().lower(),),
        ).fetchone()
        if user is None:
            print("Administrator account was not found.")
            return 1
        salt, password_hash = hash_password(password)
        now = utc_now()
        connection.execute(
            "UPDATE admin_users SET password_salt = ?, password_hash = ?, password_changed_at = ? WHERE id = ?",
            (salt, password_hash, now, user["id"]),
        )
        connection.execute(
            "UPDATE admin_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
            (now, user["id"]),
        )
        connection.execute(
            "DELETE FROM login_attempts WHERE username = ?",
            (args.username.strip().lower(),),
        )
    print("Administrator password reset. All previous sessions have been revoked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(reset_admin_password())
