"""Install/synchronize the project venv after pulling; no datasets are downloaded."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENT_FILES = (
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-security.txt",
    "requirements-torch.txt",
)


def parse_pinned_requirements(root: Path, filenames: tuple[str, ...]) -> dict[str, str]:
    """Parse exact ``==`` pins from requirement files without importing packages."""
    pins: dict[str, str] = {}
    for filename in filenames:
        for raw_line in (root / filename).read_text(encoding="utf-8").splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line or line.startswith(("-r", "--")):
                continue
            line = line.split(";", 1)[0].strip()
            if "==" not in line:
                continue
            name, version = line.split("==", 1)
            name = name.split("[", 1)[0].strip()
            version = version.strip()
            if name and version:
                pins[name] = version
    return pins


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-only", action="store_true", help="Check installed versions without installing"
    )
    args = parser.parse_args(argv)
    if sys.version_info[:2] not in {(3, 11), (3, 12)}:
        parser.error("Use Python 3.11 or 3.12")
    env = ROOT / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        if args.check_only:
            parser.error("Missing .venv; run without --check-only first")
        venv.EnvBuilder(with_pip=True).create(env)
    if not args.check_only:
        for filename in ("requirements-dev.txt", "requirements-torch.txt"):
            subprocess.run(
                [str(python), "-m", "pip", "install", "-r", str(ROOT / filename)], check=True
            )
    # Read each direct pin and verify metadata without importing native libraries.
    pins = parse_pinned_requirements(ROOT, REQUIREMENT_FILES)
    code = (
        "import importlib.metadata as m, json, sys\n"
        "p = json.loads(sys.argv[1])\n"
        "bad = []\n"
        "for n, v in p.items():\n"
        "    try:\n"
        "        inst = m.version(n)\n"
        "    except m.PackageNotFoundError:\n"
        '        bad.append(f"{n}: expected {v}, not installed")\n'
        "    else:\n"
        "        if inst != v:\n"
        '            bad.append(f"{n}: expected {v}, installed {inst}")\n'
        'print("\\n".join(bad) if bad else "All direct requirements match the project pins.")\n'
        "sys.exit(bool(bad))\n"
    )

    subprocess.run([str(python), "-c", code, json.dumps(pins)], check=True)
    subprocess.run([str(python), "-m", "pip", "check"], check=True)
    print(
        "Ready: .venv Python -m uvicorn api.main:app --port 8000 --no-proxy-headers; open /dashboard/"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
