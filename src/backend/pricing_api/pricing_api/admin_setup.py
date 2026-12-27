"""Interactive local setup. Never accept credentials on the command line."""

import sys
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import dotenv_values, set_key, unset_key

from pricing_api.credentials import MIN_ADMIN_PASSWORD, credential_error, hash_password


def main(add=False):
    if not sys.stdin.isatty():
        raise SystemExit("Run make admin-setup in a private terminal.")
    warnings.simplefilter("error", GetPassWarning)
    username = getpass("Admin username (hidden): ")
    password = getpass(f"Admin password (hidden, {MIN_ADMIN_PASSWORD}+ characters): ")
    error = credential_error(username, password)
    if error:
        raise SystemExit(error)
    if password != getpass("Repeat password (hidden): "):
        raise SystemExit("Passwords differ.")
    path = Path(".env")
    if path.is_symlink():
        raise SystemExit("Expected a private regular .env file.")
    encoded = hash_password(password)
    if add:
        from deals.store import Conflict
        from pricing_api.dependencies import get_store
        from pricing_api.settings import Settings

        settings = Settings()
        if username == settings.admin_username.get_secret_value() or len(username) > 120:
            raise SystemExit("Choose a unique username of up to 120 characters.")
        try:
            get_store(settings).add_admin(username, encoded)
        except Conflict as exc:
            raise SystemExit("Admin already exists.") from exc
        print("Admin created. Sign in with the new credentials.")
        return
    with TemporaryDirectory(dir=path.parent) as folder:
        candidate = Path(folder) / ".env"
        candidate.touch(mode=0o600)
        if path.exists():
            candidate.write_bytes(path.read_bytes())
        legacy = "PRICER_ADMIN_PASSWORD"
        if legacy in dotenv_values(candidate, interpolate=False):
            unset_key(candidate, legacy)
        set_key(candidate, "PRICER_ADMIN_USERNAME", username)
        set_key(candidate, "PRICER_ADMIN_PASSWORD_HASH", encoded)
        values = dotenv_values(candidate)
        if (
            values.get("PRICER_ADMIN_USERNAME") != username
            or values.get("PRICER_ADMIN_PASSWORD_HASH") != encoded
            or legacy in values
        ):
            raise SystemExit("Cannot safely update .env. Check its formatting.")
        candidate.chmod(0o600)
        candidate.replace(path)
    print("Restart the API to apply the credentials.")


if __name__ == "__main__":
    main(add=sys.argv[1:] == ["--add"])
