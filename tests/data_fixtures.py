"""Synthetic dataset fixtures for the Sprint 2 tests (no real data needed)."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path

GENERAL_FIELDS = (
    "size",
    "vsize",
    "has_debug",
    "exports",
    "imports",
    "has_relocations",
    "has_resources",
    "has_signature",
    "has_tls",
    "symbols",
)
HEADER_OPTIONAL_FIELDS = (
    "major_image_version",
    "minor_image_version",
    "major_linker_version",
    "minor_linker_version",
    "major_operating_system_version",
    "minor_operating_system_version",
    "major_subsystem_version",
    "minor_subsystem_version",
    "sizeof_code",
    "sizeof_headers",
    "sizeof_heap_commit",
)
DATADIRECTORY_NAMES = (
    "EXPORT_TABLE",
    "IMPORT_TABLE",
    "RESOURCE_TABLE",
    "EXCEPTION_TABLE",
    "CERTIFICATE_TABLE",
    "BASE_RELOCATION_TABLE",
    "DEBUG",
    "ARCHITECTURE",
    "GLOBAL_PTR",
    "TLS_TABLE",
    "LOAD_CONFIG_TABLE",
    "BOUND_IMPORT",
    "IAT",
    "DELAY_IMPORT_DESCRIPTOR",
    "CLR_RUNTIME_HEADER",
)


def fake_sha(seed: int | str) -> str:
    return hashlib.sha256(str(seed).encode("utf-8")).hexdigest()


def ember_record(
    seed: int | str,
    label: int,
    appeared: str,
    *,
    size: int = 4096,
    sections: list[dict] | None = None,
    imports: dict[str, list[str]] | None = None,
    exports: list[str] | None = None,
    datadirectories: list[dict] | None = None,
    histogram: list[int] | None = None,
    byteentropy: list[int] | None = None,
) -> dict:
    if sections is None:
        sections = [
            {
                "name": ".text",
                "size": 1024,
                "entropy": 6.1,
                "vsize": 1000,
                "props": ["CNT_CODE", "MEM_EXECUTE", "MEM_READ"],
            },
            {
                "name": ".data",
                "size": 512,
                "entropy": 2.5,
                "vsize": 500,
                "props": ["CNT_INITIALIZED_DATA", "MEM_READ", "MEM_WRITE"],
            },
        ]
    if imports is None:
        imports = {"KERNEL32.dll": ["CreateFileA", "ReadFile"], "USER32.dll": ["MessageBoxA"]}
    if exports is None:
        exports = ["ExportedFunction"]
    if datadirectories is None:
        datadirectories = [
            {"name": name, "size": index * 10, "virtual_address": index * 100}
            for index, name in enumerate(DATADIRECTORY_NAMES)
        ]
    if histogram is None:
        histogram = [1] * 256
    if byteentropy is None:
        byteentropy = [2] * 256
    record = {
        "sha256": fake_sha(seed),
        "md5": fake_sha(f"md5-{seed}")[:32],
        "appeared": appeared,
        "label": label,
        "avclass": "",
        "histogram": histogram,
        "byteentropy": byteentropy,
        "strings": {
            "numstrings": 10,
            "avlength": 5.5,
            "printabledist": [1] * 96,
            "printables": 96,
            "entropy": 3.2,
            "paths": 1,
            "urls": 2,
            "registry": 0,
            "MZ": 1,
        },
        "general": {
            "size": size,
            "vsize": size * 2,
            "has_debug": 1,
            "exports": len(exports),
            "imports": sum(len(values) for values in imports.values()),
            "has_relocations": 0,
            "has_resources": 1,
            "has_signature": 0,
            "has_tls": 0,
            "symbols": 0,
        },
        "header": {
            "coff": {
                "timestamp": 1234567890,
                "machine": "I386",
                "characteristics": ["CHARA_32BIT_MACHINE", "EXECUTABLE_IMAGE"],
            },
            "optional": {
                "subsystem": "WINDOWS_GUI",
                "dll_characteristics": [],
                "magic": "PE32",
                **{field: index for index, field in enumerate(HEADER_OPTIONAL_FIELDS)},
            },
        },
        "section": {"entry": sections[0]["name"] if sections else "", "sections": sections},
        "imports": imports,
        "exports": exports,
        "datadirectories": datadirectories,
    }
    return record


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=False) + "\n")


def write_ember_source(
    root: Path,
    *,
    train_files: list[list[dict]],
    test_records: list[dict],
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for index, records in enumerate(train_files):
        write_jsonl(root / f"train_features_{index}.jsonl", records)
    write_jsonl(root / "test_features.jsonl", test_records)
    return root


CICIDS_COLUMNS = (
    " Destination Port",
    " Flow Duration",
    " Fwd Header Length",
    " Fwd Header Length.1",
    " Flow Bytes/s",
    " Label",
)


def cicids_rows(
    count_benign: int = 30, count_attack: int = 15, *, offset: int = 0
) -> list[list[object]]:
    rows: list[list[object]] = []
    for index in range(count_benign):
        rows.append(
            [
                1000 + offset + index,
                10 + offset + index,
                40 + offset + index,
                40 + offset + index,
                100.0 + offset + index,
                "BENIGN",
            ]
        )
    attack_labels = ["DDoS", "Web Attack \ufffd Brute Force", "PortScan"]
    for index in range(count_attack):
        rows.append(
            [
                2000 + offset + index,
                100 + offset + index,
                50 + offset + index,
                50 + offset + index,
                200.0 + offset + index,
                attack_labels[index % len(attack_labels)],
            ]
        )
    return rows


def write_cicids_source(
    root: Path,
    *,
    files: dict[str, list[list[object]]],
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, rows in files.items():
        with open(root / name, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(CICIDS_COLUMNS)
            writer.writerows(rows)
    return root


def standard_cicids_source(root: Path) -> Path:
    """Two files with benign/attack rows, one within-file and one cross-file duplicate."""
    monday = cicids_rows()
    tuesday = cicids_rows(count_benign=10, count_attack=5, offset=10_000)
    duplicate = list(monday[0])
    monday.append(duplicate)
    tuesday.append(list(monday[1]))
    return write_cicids_source(
        root,
        files={
            "Monday-WorkingHours.pcap_ISCX.csv": monday,
            "Tuesday-WorkingHours.pcap_ISCX.csv": tuesday,
        },
    )


def build_synthetic_bundle(
    root: Path,
    *,
    architecture: str = "mlp",
    require_frozen: bool = True,
    constant_logit: float | None = None,
    val_accuracy: float = 0.95,
    test_accuracy: float = 0.96,
    linear_weights: bool = False,
) -> tuple[Path, dict]:
    """Build a deterministic synthetic model bundle under ``root``."""
    import numpy as np
    import torch
    from src.data.preprocessing import sha256_file, write_json_atomic
    from src.models.frozen import BUNDLE_FILES, PREPROCESSING, make_model

    root.mkdir(parents=True, exist_ok=True)
    if architecture == "mlp":
        config = {"architecture": "mlp", "hidden": [8], "dropout": 0.0}
    else:
        config = {"architecture": "cnn", "dropout": 0.0}
    model = make_model(config, 2381)
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
        if linear_weights:
            # Positive weights on the first/last layers make sum(features) drive the score.
            model.net[0].weight.fill_(0.001)
            model.net[-1].weight.fill_(1.0)
            model.net[-1].bias.fill_(-0.2)
        if constant_logit is not None:
            model.net[-1].bias.fill_(constant_logit)
    torch.save(model.state_dict(), root / "weights.pt")
    np.savez(
        root / "scaler.npz",
        mean=np.zeros(2381, dtype=np.float64),
        scale=np.ones(2381, dtype=np.float64),
    )
    write_json_atomic(root / "features.json", [f"f{i}" for i in range(2381)])
    artifacts = {
        key: {
            "file": filename,
            "size_bytes": (root / filename).stat().st_size,
            "sha256": sha256_file(root / filename),
        }
        for key, filename in BUNDLE_FILES.items()
    }
    preprocessing_sha = hashlib.sha256(
        (PREPROCESSING + artifacts["scaler"]["sha256"]).encode()
    ).hexdigest()
    is_qualified = require_frozen and val_accuracy >= 0.93 and test_accuracy >= 0.93
    if is_qualified:
        status = "frozen"
    elif require_frozen or val_accuracy < 0.93:
        status = "blocked_validation_accuracy"
    else:
        status = "blocked_subset"
    record = {
        "schema_version": 1,
        "dataset": "ember2018",
        "feature_count": 2381,
        "generated_at": "2027-01-01T00:00:00+00:00",
        "manifest_sha256": "a" * 64,
        "feature_schema_sha256": artifacts["features"]["sha256"],
        "preprocessing": PREPROCESSING,
        "preprocessing_sha256": preprocessing_sha,
        "selected_config": config,
        "temperature": 1.0,
        "operating_threshold": 0.5,
        "subset": not is_qualified,
        "test_evaluated": is_qualified,
        "status": status,
        "model_version": "baseline_v1" if is_qualified else "sprint4_candidate",
        "validation_metrics": {"accuracy": val_accuracy},
        "test_metrics": {"accuracy": test_accuracy} if is_qualified else None,
        "test_operating_point": {"threshold": 0.5, "recall": 0.95} if is_qualified else None,
        "artifacts": artifacts,
    }
    write_json_atomic(root / "bundle.json", record)
    return root, record


def assert_valid_pdf_xref(pdf_bytes: bytes) -> None:
    """Assert the header, trailer and xref offsets of a generated PDF 1.4 report."""
    assert pdf_bytes.startswith(b"%PDF-1.4\n")
    assert pdf_bytes.rstrip().endswith(b"%%EOF")
    match = re.search(rb"startxref\n(\d+)\n%%EOF\s*$", pdf_bytes)
    assert match is not None
    xref_pos = int(match.group(1))
    assert pdf_bytes[xref_pos : xref_pos + 5] == b"xref\n"
    xref_section = pdf_bytes[xref_pos:].split(b"trailer\n", 1)[0].decode("ascii").splitlines()
    assert xref_section[0] == "xref"
    start_id, count = map(int, xref_section[1].split())
    assert start_id == 0
    assert count >= 6
    entries = xref_section[2:]
    assert len(entries) == count
    assert entries[0] == "0000000000 65535 f "
    for obj_num, entry in enumerate(entries[1:], start=1):
        offset_str, gen_str, flag = entry.split()
        assert gen_str == "00000" and flag == "n"
        offset = int(offset_str)
        expected_prefix = f"{obj_num} 0 obj\n".encode("ascii")
        assert pdf_bytes[offset : offset + len(expected_prefix)] == expected_prefix
