"""Install only the standalone Go conversation skill with python -B install_talk.py."""
import os
from pathlib import Path

FILES = ("SKILL.md", "agents/openai.yaml", "references/writing.md")


def main():
    source = Path(__file__).resolve().parent / "skills" / "go-talk"
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    target = home.resolve() / "skills" / "go-talk"
    content = {name: (source / name).read_bytes() for name in FILES}
    if target.exists() or target.is_symlink():
        raise SystemExit(f"Already present, installation skipped: {target}")
    target.mkdir(parents=True, exist_ok=False)
    for name, data in content.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)
        if path.read_bytes() != data:
            raise SystemExit(f"Verification failed: {path}")
    print(f"Installed: {target}")


if __name__ == "__main__":
    main()
