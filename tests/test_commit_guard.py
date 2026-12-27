import os
import subprocess
from pathlib import Path
from secrets import token_hex


def test_guard_uses_only_isolated_index(tmp_path):
    guard = Path(".githooks/pre-commit").resolve()
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def git(*args):
        return subprocess.run(
            ["git", *args], env=env, cwd=tmp_path, check=True, capture_output=True
        )

    git("init", "-q")
    (tmp_path / ".git/hooks/pre-commit").symlink_to(guard)
    (tmp_path / ".gitignore").write_text(".env*\n!.env.example\n")
    fake = token_hex()

    def check(blocked):
        result = subprocess.run(
            ["git", "hook", "run", "pre-commit"],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            check=False,
        )
        assert (result.returncode != 0) == blocked
        assert fake.encode() not in result.stdout + result.stderr

    example = tmp_path / ".env.example"
    key = "PRICER_ADMIN_PASSWORD"
    example.write_text(key + "_HASH=\n")
    git("add", ".env.example")
    check(False)
    for filename in (".env", ".env.local", "service.env"):
        (tmp_path / filename).write_text("unrelated")
        git("add", "-f", filename)
        check(True)
        git("update-index", "--force-remove", filename)
    for file in (example, tmp_path / "config.txt"):
        for suffix in ("", "_HASH"):
            file.write_text(f"export {key}{suffix} = '{fake}'\n")
            git("add", file.name)
            file.write_text("")
            check(True)
            git("add", file.name)
            check(False)
