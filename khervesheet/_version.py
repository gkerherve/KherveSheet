"""Runtime-derived version string.

The version is `0.1.{commit_count}+{short_sha}`, where commit_count comes
from `git rev-list --count HEAD` so it monotonically bumps on every
commit without anyone having to edit a constant. When the package is
run outside a git checkout (e.g. an installed copy with no .git
folder, such as a frozen build) we read the ``VERSION`` file the build
bakes into the package, and only then fall back to ``_FALLBACK``.

``commit_number()`` is the commit count alone and ``display_version()``
the "v703" the title bar shows (as KherveTeX shows its version).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import re
import subprocess
from functools import lru_cache
from pathlib import Path

_FALLBACK = "0.1.0"


@lru_cache(maxsize=1)
def get_version() -> str:
    root = Path(__file__).resolve().parent.parent
    if not (root / ".git").exists():
        return _baked() or _FALLBACK
    try:
        count = subprocess.check_output(
            ["git", "rev-list", "--count", "HEAD"],
            cwd=root, stderr=subprocess.DEVNULL,
        ).strip().decode()
        sha = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root, stderr=subprocess.DEVNULL,
        ).strip().decode()
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return _FALLBACK
    return f"0.1.{count}+{sha}" if count and sha else _FALLBACK


def _baked() -> str:
    """The version written into khervesheet/VERSION at build time."""
    try:
        text = (Path(__file__).resolve().parent / "VERSION").read_text(
            encoding="utf-8").strip()
    except OSError:
        return ""
    return text if re.match(r"^\d+\.\d+\.\d+", text) else ""


def commit_number() -> int:
    """How many commits built this version (0 when unknown)."""
    m = re.match(r"^\d+\.\d+\.(\d+)", get_version())
    return int(m.group(1)) if m else 0


def display_version() -> str:
    """"v703": the commit number, as the title bar shows it."""
    n = commit_number()
    return f"v{n}" if n else f"v{get_version()}"
