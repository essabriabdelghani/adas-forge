"""Keep command line paths of the maintenance scripts inside the backend folder."""
import os
from pathlib import Path

BACKEND = os.path.realpath(Path(__file__).resolve().parents[1])


def inside(value: str | os.PathLike, root: str = BACKEND) -> Path:
    """Resolve links and `..` first, then refuse anything outside root. Relative paths start at root."""
    path = os.path.realpath(os.path.join(root, value))
    if not path.startswith(os.path.join(root, "")):
        raise ValueError(f"Choose a path inside {root}.")
    return Path(path)
