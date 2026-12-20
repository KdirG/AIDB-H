"""
AIDB-H Official MITRE Synthea HL7 FHIR R4 Dataset Loader
Downloads and parses genuine HL7 FHIR R4 patient bundles directly from:
  - MITRE Synthea Downloads: https://synthea.mitre.org/downloads
  - MITRE Synthea GitHub:    https://github.com/synthetichealth/synthea
  - Official Sample Archive: https://synthetichealth.github.io/synthea-sample-data/downloads/latest/synthea_sample_data_fhir_latest.zip
Zero fabricated/hardcoded patient data.
"""

import json
import os
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

SYNTHEA_DOWNLOADS_PAGE = "https://synthea.mitre.org/downloads"
SYNTHEA_GITHUB_REPO = "https://github.com/synthetichealth/synthea"
SYNTHEA_ZIP_URLS = [
    "https://raw.githubusercontent.com/synthetichealth/synthea-sample-data/main/downloads/latest/synthea_sample_data_fhir_latest.zip",
    "https://synthetichealth.github.io/synthea-sample-data/downloads/latest/synthea_sample_data_fhir_latest.zip",
]


def resolve_synthea_fhir_dir() -> Path:
    env_dir = os.environ.get("AIDB_SYNTHEA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).resolve()
    root_dir = Path(__file__).resolve().parents[3]
    return root_dir / "clinical-data" / "synthea-cache" / "fhir"


def list_official_synthea_files(fhir_dir: Optional[Path] = None) -> List[Path]:
    target = fhir_dir or resolve_synthea_fhir_dir()
    if not target.is_dir():
        return []
    files = [
        p for p in sorted(target.glob("*.json"))
        if not p.name.lower().startswith(("hospitalinformation", "practitionerinformation"))
    ]
    return files


def download_official_synthea_archive(fhir_dir: Optional[Path] = None, timeout: int = 60) -> List[Path]:
    """Downloads and extracts the official MITRE Synthea FHIR R4 sample ZIP archive."""
    target = fhir_dir or resolve_synthea_fhir_dir()
    target.mkdir(parents=True, exist_ok=True)
    zip_path = target.parent / "synthea_sample_data_fhir_latest.zip"

    last_err: Optional[Exception] = None
    downloaded = False
    for url in SYNTHEA_ZIP_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AIDB-H-Synthea-Loader/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp, open(zip_path, "wb") as out_f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)
            downloaded = True
            break
        except Exception as exc:
            last_err = exc

    if not downloaded and not zip_path.exists():
        raise RuntimeError(
            f"MITRE Synthea resmi arşivi indirilemedi ({SYNTHEA_DOWNLOADS_PAGE}): {last_err}"
        )

    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            if not member.is_dir() and member.filename.lower().endswith(".json"):
                base_name = os.path.basename(member.filename)
                out_file = target / base_name
                with zf.open(member, "r") as src, open(out_file, "wb") as dst:
                    dst.write(src.read())

    return list_official_synthea_files(target)


def load_official_synthea_bundle(
    index: int = 0,
    filename: Optional[str] = None,
    force_download: bool = False,
    fhir_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Loads a real HL7 FHIR R4 Bundle JSON directly from the official MITRE Synthea dataset."""
    target = fhir_dir or resolve_synthea_fhir_dir()
    files = list_official_synthea_files(target)
    if force_download or not files:
        files = download_official_synthea_archive(target)
    if not files:
        raise FileNotFoundError(
            f"MITRE Synthea FHIR R4 hasta dosyası bulunamadı ({target}). "
            f"Lütfen {SYNTHEA_DOWNLOADS_PAGE} kaynağından indirin."
        )

    selected: Optional[Path] = None
    if filename:
        for f in files:
            if f.name == filename:
                selected = f
                break
    if selected is None:
        selected = files[index % len(files)]

    with open(selected, "r", encoding="utf-8") as fh:
        bundle = json.load(fh)

    bundle["_aidb_synthea_meta"] = {
        "source_portal": SYNTHEA_DOWNLOADS_PAGE,
        "source_repo": SYNTHEA_GITHUB_REPO,
        "source_zip_url": SYNTHEA_ZIP_URLS[0],
        "source_file": selected.name,
        "total_available_patients": len(files),
    }
    return bundle


def generate_synthea_bundle(index: int = 0) -> Dict[str, Any]:
    """Backward-compatible entry point returning a real official MITRE Synthea FHIR R4 Bundle."""
    return load_official_synthea_bundle(index=max(0, index))
