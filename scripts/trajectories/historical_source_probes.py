"""Download BnF's source catalogue and bounded GDELT GKG archive probes.

These are source-discovery records, not an occurrence log. Run with --offline to
rebuild exports from cached source ZIPs. No third-party dependencies or API keys.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
from html import unescape
import io
import json
from pathlib import Path
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import zipfile

from scripts.trajectories.historical_events import DEFAULT_OUT, FRANCE

BNF_URL = "https://www.data.gouv.fr/api/1/datasets/r/83fbbf34-09b1-4b14-90bd-11ad16ad6467"
GKG_FILES = tuple(f"{stamp}{feed}.gkg.csv.zip"
                  for stamp in ("20170125120000", "20220303120000")
                  for feed in ("", ".translation"))


def cached_zip(url: str, path: Path, offline: bool) -> tuple[zipfile.ZipFile, dict]:
    meta = path.with_suffix(path.suffix + ".meta.json")
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        with urlopen(Request(url, headers={"User-Agent": "ObservatoirePresidentielle/0.1 (historical research)"}), timeout=45) as response:
            data, resolved = response.read(), response.url
        zipfile.ZipFile(io.BytesIO(data)).testzip()
        path.write_bytes(data)
        meta.write_text(json.dumps({"retrievedAt": datetime.now(timezone.utc).isoformat(), "resolvedUrl": resolved}) + "\n")
    data = path.read_bytes()
    provenance = json.loads(meta.read_text()) if meta.exists() else {
        "retrievedAt": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
        "retrievalTimeBasis": "cache file modification time",
    }
    return zipfile.ZipFile(io.BytesIO(data)), {
        **provenance, "requestUrl": url, "file": "raw/" + path.name,
        "sha256": sha256(data).hexdigest(), "bytes": len(data),
    }


def bnf_catalogue(archive: zipfile.ZipFile) -> tuple[list[dict], list[dict]]:
    records, summaries = [], []
    for member in sorted(archive.namelist()):
        if not member.endswith(".csv"):
            continue
        year = re.search(r"(\d{4})\.csv$", member).group(1)
        rows = list(csv.reader(io.StringIO(archive.read(member).decode("utf-8-sig")), delimiter=";"))
        header, data = rows[0], rows[1:]
        counts = Counter()
        for row in data:
            if not row or not row[0].strip():
                continue
            counts["records"] += 1
            # Column order is stable across releases; preserve original strings,
            # including upstream mojibake in the 2022 file, for later review.
            records.append({
                "year": int(year), "url": row[0], "collectionFrequency": row[1],
                "collectionDepth": row[2], "typology": row[3], "electionTypes": row[4],
                "geography": row[5], "party": row[6] if len(row) > 6 else "",
                "candidate": row[7] if len(row) > 7 else "", "originalRow": row,
                "sourceFile": member, "license": "Licence Ouverte (BnF)",
            })
        summaries.append({"year": int(year), "records": counts["records"], "originalHeader": header})
    return records, summaries


def gkg_records(archive: zipfile.ZipFile) -> tuple[list[dict], dict]:
    records, total, malformed = [], 0, 0
    for member in archive.namelist():
        with archive.open(member) as handle:
            for raw in handle:
                total += 1
                columns = raw.decode("utf-8", errors="replace").rstrip("\r\n").split("\t")
                if len(columns) != 27:
                    malformed += 1
                    continue
                # Sources can be non-web records; only retain real article URLs.
                if urlparse(columns[4]).scheme not in {"http", "https"}:
                    continue
                title = re.search(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", columns[26], re.S)
                title = unescape(title.group(1)) if title else None
                evidence = " ".join([columns[9], columns[11], columns[13], title or ""])
                matches = sorted({m.group(0).lower() for m in FRANCE.finditer(evidence)})
                if not matches:
                    continue
                records.append({
                    # Translated archives reuse upstream IDs across languages.
                    # Namespace by archive and exact source row; preserve the
                    # upstream value separately rather than dropping collisions.
                    "sourceRecordId": "gdelt-gkg:" + sha256(member.encode() + b"\n" + raw).hexdigest()[:24],
                    "upstreamRecordId": columns[0], "sourceArchiveMember": member,
                    "gkgObservedAt": columns[1],
                    "observedTimeSemantics": "GDELT processing timestamp; not verified publication or occurrence time",
                    "url": columns[4], "sourceDomain": columns[3], "title": title,
                    "persons": columns[11].split(";") if columns[11] else [],
                    "organizations": columns[13].split(";") if columns[13] else [],
                    "themes": columns[7].split(";") if columns[7] else [],
                    "locationsRaw": columns[9], "translationInfo": columns[25],
                    "franceMatchTerms": matches, "reviewStatus": "unreviewed",
                    "occurrenceId": None, "rateFitEligible": False,
                })
    return records, {"rawRows": total, "malformedRows": malformed, "franceCandidateRows": len(records)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    raw = args.out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    bnf, meta = cached_zip(BNF_URL, raw / "bnf-election-sites.zip", args.offline)
    sites, yearly = bnf_catalogue(bnf)
    with (args.out / "bnf-source-catalogue.jsonl.gz").open("wb") as handle:
        import gzip
        with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
            for site in sites:
                zipped.write((json.dumps(site, ensure_ascii=False, sort_keys=True) + "\n").encode())
    probes, articles = [], []
    for name in GKG_FILES:
        archive, provenance = cached_zip("https://data.gdeltproject.org/gdeltv2/" + name, raw / name, args.offline)
        rows, diagnostic = gkg_records(archive)
        probes.append({**provenance, **diagnostic, "feed": "translated" if ".translation." in name else "original"})
        articles.extend(rows)
    (args.out / "gdelt-probe-articles.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in articles))
    report = {
        "schemaVersion": 2, "rateFitEligible": False,
        "builderSha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "selectorRegex": FRANCE.pattern,
        "bnf": {**meta, "sourceRecords": len(sites), "uniqueUrls": len({s['url'] for s in sites}), "byYear": yearly,
                "sourcePage": "https://www.data.gouv.fr/datasets/collectes-du-web-electoral-par-la-bnf",
                "limitation": "Site selection metadata, not articles or events. Archived contents require on-site research access. Multiple election types per year. 2022 contains upstream mojibake, preserved verbatim."},
        "gdelt": {"probes": probes, "franceCandidateRows": len(articles), "uniqueArticleUrls": len({r['url'] for r in articles}),
                  "sourceRecordIdPolicy": "SHA-256 of archive member plus exact source row; upstream GKG IDs are preserved and may collide across languages",
                  "upstreamIdCollisionGroups": sum(count > 1 for count in Counter(r['upstreamRecordId'] for r in articles).values()),
                  "limitation": "Two deliberately selected 15-minute timestamps, original and translated GKG feeds, not continuous coverage or a rate estimate. Multiple records may share a URL. No CAMEO-to-campaign ontology equivalence assumed."},
        "artifacts": {name: {"sha256": sha256((args.out / name).read_bytes()).hexdigest(), "bytes": (args.out / name).stat().st_size}
                      for name in ("bnf-source-catalogue.jsonl.gz", "gdelt-probe-articles.jsonl")},
    }
    (args.out / "source-probes.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"bnfSourceRecords": len(sites), "gdeltFranceCandidates": len(articles)}))


if __name__ == "__main__":
    main()
