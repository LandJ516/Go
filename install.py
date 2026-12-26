"""Create a fresh installation of the two Go skills. Existing paths are never replaced."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
FILES = ("go-learn/SKILL.md", "go-learn/agents/openai.yaml", "go-learn/references/record.md",
         "go-write/SKILL.md", "go-write/agents/openai.yaml", "go-write/scripts/memory.py")


def main():
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10+ required")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    dest = home.resolve() / "skills"
    targets = [dest / name for name in ("go-learn", "go-write")]
    for path in targets:
        if path.exists() or path.is_symlink():
            sys.exit(f"Already present, no installation performed: {path}")
    contents = {name: (ROOT / "skills" / name).read_bytes() for name in FILES}
    for path in targets:
        path.mkdir(parents=True, exist_ok=False)
    for name, content in contents.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(content)
        if target.read_bytes() != content:
            sys.exit(f"Verification failed: {target}")
    for path in targets:
        print(f"Installed: {path}")


if __name__ == "__main__":
    main()
