"""Fetch versioned INSEE inputs for the synthetic-panel population-weight sidecar."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen
import zipfile


SOURCES = {
    "population": "https://www.insee.fr/fr/statistiques/fichier/8581810/TD_POP1A_2022_csv.zip",
    "cog": "https://www.insee.fr/fr/statistiques/fichier/8740222/cog_ensemble_2026_csv.zip",
}


def download(url: str, output: Path) -> str:
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    digest = sha256()
    try:
        with os.fdopen(fd, "wb") as destination, urlopen(url, timeout=60) as response:
            while chunk := response.read(1024 * 1024):
                destination.write(chunk)
                digest.update(chunk)
        os.replace(temporary, output)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=Path("data/radar/raw"))
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    population_path = args.out_dir / "TD_POP1A_2022_csv.zip"
    cog_path = args.out_dir / "cog_ensemble_2026_csv.zip"
    hashes = {
        "population": download(SOURCES["population"], population_path),
        "cog": download(SOURCES["cog"], cog_path),
    }
    with zipfile.ZipFile(cog_path) as archive:
        for name in ("v_departement_2026.csv", "v_commune_2026.csv"):
            member = archive.getinfo(name)
            target = args.out_dir / name
            target.write_bytes(archive.read(member))
    manifest = {
        "schemaVersion": 1,
        "downloadedAt": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "population": {"url": SOURCES["population"], "file": population_path.name, "sha256": hashes["population"]},
            "cog": {"url": SOURCES["cog"], "file": cog_path.name, "sha256": hashes["cog"]},
        },
        "extracted": ["v_departement_2026.csv", "v_commune_2026.csv"],
    }
    (args.out_dir / "population-weight-sources-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
