# Google Colab Pro & Drive Workflow

This guide defines the reproducible Google Colab Pro + Google Drive (5 TB) workflow for the two-domain ARSM reset:

- **Priority 1 (`EMBER2018`):** M1 GPU tuning (`TabularMLP`, `TabularCNN`, plus `HistGBDT`/optional `LightGBM`), validation-only selection before the single-shot `200,000`-row official test gate, pilot-timed then `1,000`-row × `3`-seed attacks (`FGSM`, `PGD`, `CW-L2`, optional CleverHans cross-check), converged `TabularCNN` surrogate transfer, and regenerated `adversarial_ember_v1`.
- **Priority 2 (`CIC-IDS-2017`):** Prepared and run **after** Phase 1 results are banked (comparing both stratified `70/15/15` and a day/capture-file chronological split).

> **Repo hygiene:** Keep `.ipynb` notebooks exclusively in Google Drive under `notebooks/`. Never commit datasets, model weights/metadata, `.env`, `mlruns/`, or Jupyter notebooks to Git.

## 1. Google Drive Directory Layout

```text
/content/drive/MyDrive/arsm/
├── raw/            # Optional raw EMBER-Dataset (9.4G) archive; CIC-IDS-Dataset (844M) raw CSVs
├── processed/      # Verified .npy arrays + manifest.json (ember2018/, cicids2017/)
├── models/         # Checkpoints, scalers, bundle.json, .joblib (never committed to Git)
├── results/        # Compact JSON reports returned to docs/results/
├── manifests/      # Returned dataset/adversarial manifests for docs/data/manifests/
├── mlruns/         # Local MLflow store (requires MLFLOW_ALLOW_FILE_STORE=true)
└── notebooks/      # Thin Colab .ipynb runner notebooks (Drive only)
```

### Do you need to upload raw `EMBER-Dataset` (`9.4G`)?

- **To run Phase 1 on Colab:** No — uploading only `data/processed/ember2018/` (`7.2G`, manifest SHA-256 `53643be4950cab02d5230a227dfde4d809d0438c69c9a16811d0a30edc01d84f`) is enough for `tune_baseline.py`, `train_ember_gbdt.py`, `train_ember_surrogate.py`, `run_attacks.py`, and `generate_adversarial_dataset.py`. None of those scripts read raw JSONL.
- **Keep raw `~/Documents/EMBER-Dataset` locally (or back it up to Drive `raw/`):** Do **not** permanently delete the raw JSONL until the project is archived/defended, because `scripts/preprocess.py --dataset ember` and `scripts/eda_datasets.py --dataset ember` require raw JSONL (existing EMBER EDA JSON already matches `53643be4...`).
- **For Phase 2 (`CIC-IDS-2017`):** Upload the `844M` raw UNB/CIC CSVs to `raw/CIC-IDS-Dataset/` so Colab preprocesses and runs EDA once, caching arrays to `processed/cicids2017/`.

## 2. NVMe Staging Rule (Never Memmap Over Drive FUSE)

At the start of every Colab session, copy processed `.npy` arrays from Drive to local NVMe (`/content/data/`) before training or attacking:

```bash
mkdir -p /content/data/ember2018
cp -av /content/drive/MyDrive/arsm/processed/ember2018/. /content/data/ember2018/
sha256sum /content/data/ember2018/manifest.json
```

Write **all** completed outputs (`--output-dir`, `--report`, `--output`, `--manifest-out`, `--tracking-uri`) directly to `/content/drive/MyDrive/arsm/...` so preempted sessions never lose banked checkpoints or JSON reports.

## 3. Environment & `numpy<2` Safety Check

**Never install `requirements-torch.txt` inside Colab** — it pins CPU-only `+cpu` wheels and would replace Colab's CUDA PyTorch runtime.

Before running any long job:

1. Check preinstalled CUDA `torch` and `numpy` versions first.
2. Only install runtime dependencies missing or incompatible **without** blindly downgrading Colab's `numpy` unless you verify `scipy`, `pandas`, `scikit-learn`, and `matplotlib` still import cleanly afterward (a `numpy<2` downgrade against `numpy>=2`-compiled wheels breaks C extensions or forces a kernel restart).
3. Run `scripts/colab_setup.py` to log exact versions, GPU model/VRAM, CUDA version, Git SHA, and import health to Drive:

```bash
export MLFLOW_ALLOW_FILE_STORE=true
python scripts/colab_setup.py \
  --drive-root /content/drive/MyDrive/arsm \
  --init-drive-dirs \
  --output /content/drive/MyDrive/arsm/results/colab_env_smoke.json
```

4. Keep `cleverhans==4.0.0` isolated in a `--no-deps --target` overlay (matching `requirements-cleverhans-torch.txt`) and verify it via `--cleverhans-path` before launching `--cleverhans`:

```bash
python -m pip install --no-deps --target /content/cleverhans-torch -r requirements-cleverhans-torch.txt
python scripts/colab_setup.py --cleverhans-path /content/cleverhans-torch
```

## 4. Checkpointing, MLflow & Single-Shot Test Gate

- Export `MLFLOW_ALLOW_FILE_STORE=true` before any MLflow command (`mlflow==3.19.0` requirement).
- Use `scripts/tune_baseline.py --skip-test` and `scripts/train_ember_gbdt.py` (without `--allow-test-once`) during validation sweeps so `TabularMLP`, `TabularCNN`, `HistGBDT`, and optional `LightGBM` are compared strictly on the validation 50/25/25 split (`ADR-03`).
- Only if a single locked winner qualifies at `>= 93%` operating-validation accuracy, evaluate the official `200,000`-row test split **once**.
- Always run a `256`-row timing pilot (`--samples 256`) before launching the `1,000`-row × `3`-seed sweep (`--seed 42`, `1337`, `2026`), especially for `CW-L2`.
- Return **only** compact JSON reports, manifests, and SHA-256 metadata to this repo (`docs/results/` and `docs/data/manifests/`); keep `.pt`, `.joblib`, `.npz`, `.npy`, and `mlruns/` in Google Drive.
