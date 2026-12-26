"""Install Go's self-contained project writing skill, without network access."""
import os
from pathlib import Path
import sys

FILES = ("SKILL.md", "agents/openai.yaml", "references/example.md")


def main():
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10+ required")
    source = Path(__file__).resolve().parent / "skills" / "go-project"
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    target = home.resolve() / "skills" / "go-project"
    if target.exists() or target.is_symlink():
        raise SystemExit(f"Already installed or path occupied: {target}")
    contents = {name: (source / name).read_bytes() for name in FILES}
    target.mkdir(parents=True, exist_ok=False)
    for name, data in contents.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)
        if path.read_bytes() != data:
            raise SystemExit(f"Verification failed: {path}")
    print(f"Installed: {target}")
    print("Open a new Codex chat and use $go-project.")


if __name__ == "__main__":
    main()
