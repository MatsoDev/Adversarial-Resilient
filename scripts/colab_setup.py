"""Read-only environment, CUDA, numpy<2, and Drive-layout smoke check for Colab Pro.

Never installs or mutates Python packages; prints compact JSON diagnostics so
environment provenance can be archived alongside experiment JSON outputs.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from importlib import import_module
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.data.preprocessing import code_revision, write_json_atomic
from src.utils.provenance import package_version

DRIVE_SUBDIRS = ("raw", "processed", "models", "results", "manifests", "mlruns", "notebooks")
CHECKED_MODULES = (
    "numpy",
    "scipy",
    "pandas",
    "sklearn",
    "matplotlib",
    "torch",
    "art",
    "mlflow",
)


def inspect_environment(
    *,
    drive_root: Path | None = None,
    init_drive_dirs: bool = False,
    cleverhans_path: Path | None = None,
) -> dict:
    """Collect runtime versions, CUDA health, numpy<2 compatibility, and Drive checks."""
    imports: dict[str, dict[str, str | bool | None]] = {}
    import_failures: list[str] = []
    for name in CHECKED_MODULES:
        try:
            mod = import_module(name)
            imports[name] = {"ok": True, "version": getattr(mod, "__version__", None)}
        except Exception as exc:
            imports[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            import_failures.append(name)

    numpy_version = package_version("numpy") or str(imports.get("numpy", {}).get("version") or "")
    numpy_major = int(numpy_version.split(".", 1)[0]) if numpy_version[:1].isdigit() else None

    cuda_available = False
    gpu_name = None
    gpu_vram_gb = None
    torch_cuda = None
    if imports.get("torch", {}).get("ok"):
        import torch

        torch_cuda = torch.version.cuda
        cuda_available = bool(torch.cuda.is_available())
        if cuda_available:
            props = torch.cuda.get_device_properties(0)
            gpu_name = props.name
            gpu_vram_gb = round(props.total_memory / (1024**3), 2)

    cleverhans_status: dict[str, str | bool | None] = {"ok": False, "version": None}
    added_path = False
    if cleverhans_path is not None:
        resolved = str(Path(cleverhans_path).resolve())
        if resolved not in sys.path:
            sys.path.insert(0, resolved)
            added_path = True
    try:
        import cleverhans.torch.attacks.fast_gradient_method  # noqa: F401

        cleverhans_status = {"ok": True, "version": package_version("cleverhans")}
    except Exception as exc:
        cleverhans_status = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        if added_path:
            sys.path.pop(0)

    drive_info: dict | None = None
    if drive_root is not None:
        root = Path(drive_root)
        if init_drive_dirs:
            for sub in DRIVE_SUBDIRS:
                (root / sub).mkdir(parents=True, exist_ok=True)
        drive_info = {
            "root": str(root),
            "exists": root.is_dir(),
            "subdirs": {sub: (root / sub).is_dir() for sub in DRIVE_SUBDIRS},
        }

    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "code_revision": code_revision(),
        "mlflow_allow_file_store": os.environ.get("MLFLOW_ALLOW_FILE_STORE"),
        "cuda_available": cuda_available,
        "torch_cuda_version": torch_cuda,
        "gpu_name": gpu_name,
        "gpu_vram_gb": gpu_vram_gb,
        "numpy_version": numpy_version or None,
        "numpy_lt_2": (numpy_major < 2) if numpy_major is not None else None,
        "lightgbm_version": package_version("lightgbm"),
        "cleverhans_torch": cleverhans_status,
        "imports": imports,
        "import_failures": import_failures,
        "drive": drive_info,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drive-root", type=Path, help="e.g. /content/drive/MyDrive/arsm")
    parser.add_argument(
        "--init-drive-dirs",
        action="store_true",
        help="Create the standard ARSM subdirectories under --drive-root",
    )
    parser.add_argument("--cleverhans-path", type=Path)
    parser.add_argument("--output", type=Path, help="Optional JSON file path to write diagnostics")
    args = parser.parse_args(argv)
    if args.init_drive_dirs and args.drive_root is None:
        parser.error("--init-drive-dirs requires --drive-root")
    report = inspect_environment(
        drive_root=args.drive_root,
        init_drive_dirs=args.init_drive_dirs,
        cleverhans_path=args.cleverhans_path,
    )
    if args.output:
        write_json_atomic(args.output, report)
    print(json.dumps(report, indent=2))
    return 0 if not report["import_failures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
