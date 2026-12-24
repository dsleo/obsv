"""Backfill CAMEO-coded GDELT events for one declared French research window.

Downloads daily GDELT 1.0 exports into the ignored raw cache, keeps records
whose event date falls in the window and whose action location or named actors
connect them to France. `--france-only` omits the named political-actor roster.
These are machine-coded news
records for discovery and comparison, not a complete or adjudicated occurrence
census. Exact archives and per-file hashes are retained for reproducibility.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from hashlib import md5, sha256
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from zipfile import ZipFile
import io
import gzip


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "data/trajectories/historical/events"
START = date(2016, 12, 4)
END = date(2017, 4, 22)
ACTORS = re.compile(r"\b(macron|fillon|hamon|jadot|le pen|m[eé]lenchon|bayrou|valls|hollande|arthaud|asselineau|dupont.?aignan|lassalle|poutou|cheminade|juppe|pecresse|ciotti|taubira|rivasi|rousseau)\b", re.I)


def days(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def fetch_one(day: date, raw_dir: Path, start_stamp: bytes, end_stamp: bytes,
              france_only: bool = False):
    stamp = day.strftime("%Y%m%d")
    name = f"{stamp}.export.CSV.zip"
    path = raw_dir / name
    url = f"https://data.gdeltproject.org/events/{name}"
    if not path.exists():
        request = Request(url, headers={"User-Agent": "observatoire-presidentielle historical research contact: data pipeline"})
        for attempt in range(4):
            try:
                with urlopen(request, timeout=180) as response:
                    data = response.read()
                break
            except HTTPError as exc:
                if exc.code == 404:
                    return {"file": name, "url": url, "error": {"status": exc.code, "message": str(exc)},
                            "candidateRows": []}
                if exc.code not in {429, 500, 502, 503, 504} or attempt == 3:
                    raise
                delay = min(60, 10 * (attempt + 1))
                print(f"GDELT HTTP {exc.code}; retrying {name} in {delay}s", flush=True)
                time.sleep(delay)
            except (TimeoutError, URLError) as exc:
                if attempt == 3:
                    raise
                delay = min(60, 10 * (attempt + 1))
                print(f"GDELT download issue for {name} ({exc}); retrying in {delay}s", flush=True)
                time.sleep(delay)
        temp = path.with_suffix(path.suffix + ".part")
        temp.write_bytes(data)
        temp.replace(path)
    data = path.read_bytes()
    with ZipFile(io.BytesIO(data)) as archive:
        members = archive.namelist()
    if len(members) != 1:
        raise ValueError(f"Expected one CSV member in {name}, found {members}")
    awk = r'''BEGIN { FS="\t" }
        length($2)==8 && $2 >= start && $2 <= end &&
        ($52=="FR" || $8=="FRA" || $18=="FRA" ||
         tolower($7 " " $17) ~ /(macron|fillon|hamon|jadot|le pen|m[e]lenchon|bayrou|valls|hollande|arthaud|asselineau|dupont.?aignan|lassalle|poutou|cheminade|juppe|pecresse|ciotti|taubira|rivasi|rousseau)/) { print }'''
    unzip = subprocess.Popen(["unzip", "-p", str(path), members[0]], stdout=subprocess.PIPE)
    selected = subprocess.run(["awk", "-v", f"start={start_stamp.decode()}", "-v", f"end={end_stamp.decode()}", awk],
                              stdin=unzip.stdout, stdout=subprocess.PIPE, check=True)
    unzip.stdout.close()
    if unzip.wait() != 0:
        raise ValueError(f"Could not decompress {name}")
    rows = []
    for raw in selected.stdout.splitlines():
        fields = raw.split(b"\t")
        if len(fields) != 58:
            raise ValueError(f"Unexpected GDELT column count {len(fields)} in {name}")
        event_day = fields[1]
        parsed_day = date(int(event_day[:4]), int(event_day[4:6]), int(event_day[6:8]))
        decode = lambda value: value.decode("utf-8", "replace")
        action_country = decode(fields[51])
        actor_country1, actor_country2 = decode(fields[7]), decode(fields[17])
        candidate_actor_match = bool(ACTORS.search(decode(fields[6]) + " " + decode(fields[16])))
        if action_country != "FR" and "FRA" not in {actor_country1, actor_country2} and (france_only or not candidate_actor_match):
            # AWK's portable regex is deliberately a coarse prefilter. Apply
            # Python word boundaries here so substrings such as “Sihamoni” do
            # not become false matches for “Hamon”.
            continue
        rows.append({
            "globalEventId": decode(fields[0]), "eventDate": parsed_day.isoformat(),
            "monthYear": decode(fields[2]), "year": decode(fields[3]),
            "actor1Code": decode(fields[5]), "actor1Name": decode(fields[6]), "actor1CountryCode": actor_country1,
            "actor2Code": decode(fields[15]), "actor2Name": decode(fields[16]), "actor2CountryCode": actor_country2,
            "eventCode": decode(fields[26]), "eventBaseCode": decode(fields[27]), "eventRootCode": decode(fields[28]),
            "quadClass": decode(fields[29]), "goldsteinScale": decode(fields[30]),
            "numMentions": decode(fields[31]), "numSources": decode(fields[32]), "numArticles": decode(fields[33]), "avgTone": decode(fields[34]),
            "actionGeoFullName": decode(fields[50]), "actionGeoCountryCode": action_country,
            "actionGeoAdm1Code": decode(fields[52]), "dateAdded": decode(fields[56]), "sourceUrl": decode(fields[57]),
            "sourceArchive": name,
            "matchBasis": "action_geography_france" if action_country == "FR" else ("actor_country_france" if "FRA" in {actor_country1, actor_country2} else "named_campaign_actor"),
        })
    return {"file": name, "url": url, "bytes": len(data), "md5": md5(data).hexdigest(),
            "sha256": sha256(data).hexdigest(), "candidateRows": rows}


def build(out: Path = DEFAULT_OUT, *, start: date = START, end: date = END, workers: int = 4,
          dataset_id: str | None = None, france_only: bool = False):
    if end < start or workers < 1:
        raise ValueError("invalid date interval or worker count")
    raw_dir = out / "raw/gdelt-events-1.0"
    raw_dir.mkdir(parents=True, exist_ok=True)
    dates = list(days(start, end))
    start_stamp, end_stamp = start.strftime("%Y%m%d").encode(), end.strftime("%Y%m%d").encode()
    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch_one, day, raw_dir, start_stamp, end_stamp, france_only): day for day in dates}
        for index, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            results.append(result)
            if index % 10 == 0 or index == len(dates):
                print(f"Processed {index}/{len(dates)} daily archives", flush=True)
    results.sort(key=lambda result: result["file"])
    occurrences = {}
    for result in results:
        for row in result.pop("candidateRows", []):
            key = row["globalEventId"]
            prior = occurrences.get(key)
            if prior is not None and {k: v for k, v in prior.items() if k != "sourceArchive"} != {k: v for k, v in row.items() if k != "sourceArchive"}:
                # Retain version provenance and flag a disagreement for review.
                prior.setdefault("archiveVersions", [prior.pop("sourceArchive")])
                prior["archiveVersions"].append(row.pop("sourceArchive"))
                prior["conflictingArchiveVersion"] = True
            elif prior is None:
                occurrences[key] = row
    dataset_id = dataset_id or f"fr-window-{start.isoformat()}-{end.isoformat()}"
    output = out / f"gdelt-events-{dataset_id}.jsonl.gz"
    with output.open("wb") as raw_output:
        with gzip.GzipFile(fileobj=raw_output, mode="wb", mtime=0) as compressed:
            for row in sorted(occurrences.values(), key=lambda row: (row["eventDate"], row["globalEventId"])):
                compressed.write((json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))
    manifest = {
        "schemaVersion": 1, "datasetId": f"gdelt-1.0-{dataset_id}",
        "status": "machine_coded_discovery_events_not_adjudicated_occurrences",
        "source": "GDELT 1.0 Event Database daily archives; CAMEO event codes",
        "researchWindow": dataset_id,
        "window": {"start": start.isoformat(), "end": end.isoformat(), "inclusiveDays": len(dates), "weeks": len(dates) / 7},
        "archiveSelection": ("Daily archive filename dates intersect the research window; SQLDATE must be in-window and records must match France action geography or a French actor-country code."
                             if france_only else "Daily archive filename dates intersect the research window; SQLDATE must be in-window and records must match France action geography, a French actor-country code, or the named French political-actor roster."),
        "eventRecords": len(occurrences),
        "archiveFilesExpected": len(dates),
        "archiveFilesPresent": sum("error" not in result for result in results),
        "archiveCoverageComplete": all("error" not in result for result in results),
        "missingArchiveDays": [result["file"][:8] for result in results if "error" in result],
        "archiveFailures": [result for result in results if "error" in result],
        "archiveReceipts": results,
        "output": {"file": output.name, "sha256": sha256(output.read_bytes()).hexdigest(), "bytes": output.stat().st_size},
        "limitations": ["GDELT rows are automated source-reported political actions; multiple rows may describe one happening and coder errors remain.",
                        "Daily exports are keyed by the date the event was found in the news; late first reports of earlier events may be filed outside the selected window archives.",
                        "France geography and actor-country retrieval captures unrelated legal, diplomatic and general political events; electoral relevance needs coding.",
                        "GDELT coverage and source mix vary over time; a French action-location filter is not a complete-news denominator.",
                        "The first-source URL field does not provide complete article coverage, and syndicated copies are not deduplicated into canonical happenings."],
    }
    (out / f"gdelt-events-{dataset_id}.manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=START)
    parser.add_argument("--end", type=date.fromisoformat, default=END)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--dataset-id", default=None)
    parser.add_argument("--france-only", action="store_true", help="Exclude the named political actor roster; retain France action geography/French actor country only")
    args = parser.parse_args()
    report = build(start=args.start, end=args.end, workers=args.workers, dataset_id=args.dataset_id, france_only=args.france_only)
    print(json.dumps({key: report[key] for key in ("researchWindow", "window", "eventRecords", "archiveFilesPresent", "archiveFilesExpected", "archiveCoverageComplete", "missingArchiveDays", "output")}, indent=2))


if __name__ == "__main__":
    main()
