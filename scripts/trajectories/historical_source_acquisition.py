"""Acquire existing historical evidence links with explicit, resumable receipts.

A successful download is not source verification, occurrence coding, coverage
completion or independent acceptance. Publisher bodies stay in the ignored raw
cache; the research bundle contains hashes, access outcomes and short metadata.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from hashlib import sha256
import json
import gzip
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from scripts.trajectories.historical_events import DEFAULT_OUT, Tree

MAX_BYTES = 5_000_000


def read_lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def acquisition_targets(events=DEFAULT_OUT):
    """Existing queues, publisher verifications and newly supplied references."""
    targets = {}
    queue_paths = ("benchmark/france-presidential-wcep-reconciliation.jsonl",
                   "benchmark/non-election-wcep/provisional-ontology-triage.jsonl")
    for path in queue_paths:
        for row in read_lines(events / path):
            for url in row["sourceUrls"]:
                targets.setdefault(url, set()).add(row["sourceRecordId"])
    # Explicit global-shock exceptions can have no France keyword and therefore
    # never appear in the France-filtered queue. Preserve their original links.
    policy = json.loads((events / "benchmark/counting-policy-presidential-20-week-v2.json").read_text())
    exceptions = {r["sourceRecordId"] for r in policy["inclusion"]["globalShockExceptions"]}
    with gzip.open(events / "global-context.jsonl.gz", "rt") as stream:
        for line in stream:
            row = json.loads(line)
            if row["sourceRecordId"] in exceptions:
                for url in row["sourceUrls"]:
                    targets.setdefault(url, set()).add(row["sourceRecordId"])
    for row in json.loads((events / "annotations/publisher-verifications.json").read_text())["records"]:
        targets.setdefault(row["url"], set()).add(row["sourceRecordId"])
    extras = events / "completion/additional-source-targets.jsonl"
    if extras.exists():
        for row in read_lines(extras):
            targets.setdefault(row["url"], set()).update(row["sourceRecordIds"])
    # Keep manually curated alternate sources separate from the discovery list,
    # which historical_window_completion regenerates on every preparation run.
    alternatives = events / "completion/alternative-source-targets.jsonl"
    if alternatives.exists():
        for row in read_lines(alternatives):
            targets.setdefault(row["url"], set()).update(row["sourceRecordIds"])
    return targets


def inspect_html(data, charset="utf-8"):
    try:
        html = data.decode(charset, errors="replace")
    except LookupError:
        html = data.decode("utf-8", errors="replace")
    tree = Tree(html).root
    title = next((node.text() for node in tree.descendants("title")), "")
    metas = {node.attrs.get("property", node.attrs.get("name", "")): node.attrs.get("content", "")
             for node in tree.descendants("meta")}
    title = metas.get("og:title", title)
    article = next(tree.descendants("article"), None)
    main = article or next(tree.descendants("main"), None) or next(tree.descendants("body"), tree)
    text = main.text()
    challenge = re.search(r"access denied|just a moment|robot check|verify you are human|attention required|checking your browser", title, re.I)
    status = "access_challenge" if challenge else "html_retrieved_claim_review_pending"
    if re.search(r"no page found|page not found|404 not found|page unavailable", title, re.I):
        status = "soft_404_not_evidence"
    if len(text) < 200 and status == "html_retrieved_claim_review_pending":
        status = "insufficient_text_claim_review_pending"
    metadata = {"accessStatus": status, "title": " ".join(title.split()[:24]),
                "publicationMetadataUnverified": {key: value for key, value in metas.items()
                    if key.lower() in {"article:published_time", "article:modified_time", "date", "datepublished", "pubdate"}},
                "extractedCharacters": len(text)}
    return metadata, text


def reclassify_receipt(receipt):
    """Detect misleading successful redirects without certifying any article."""
    title = receipt.get("title", "")
    if re.search(r"no page found|page not found|404 not found|page unavailable", title, re.I):
        receipt["accessStatus"] = "soft_404_not_evidence"
    before = urlsplit(receipt["requestedUrl"])
    after = urlsplit(receipt.get("resolvedUrl", receipt["requestedUrl"]))
    if (receipt.get("httpStatus") == 200 and before.path not in {"", "/"}
            and after.path in {"", "/"}):
        receipt["accessStatus"] = "homepage_redirect_not_evidence"
    return receipt


def acquire_one(url, source_ids, events, *, offline=False, timeout=12):
    key = sha256(url.encode()).hexdigest()
    raw = events / "raw/completion-publishers"
    raw.mkdir(parents=True, exist_ok=True)
    metadata_path = raw / (key + ".receipt.json")
    if metadata_path.exists():
        receipt = json.loads(metadata_path.read_text())
        receipt["sourceRecordIds"] = sorted(source_ids)
        receipt = reclassify_receipt(receipt)
        if receipt.get("rawFile") and not (events / receipt["rawFile"]).exists():
            receipt["accessStatus"] = "raw_cache_missing_not_reproducible"
        elif receipt.get("rawFile") and sha256((events / receipt["rawFile"]).read_bytes()).hexdigest() != receipt.get("bodySHA256"):
            receipt["accessStatus"] = "raw_cache_hash_mismatch_not_reproducible"
        return receipt
    now = datetime.now(timezone.utc).isoformat()
    receipt = {"receiptId": "fetch:" + key[:24], "requestedUrl": url,
        "sourceRecordIds": sorted(source_ids), "retrievedAt": now,
        "claimReviewStatus": "pending", "independentStatus": "pending",
        "coverageProof": False}
    if offline:
        return {**receipt, "accessStatus": "not_acquired_offline"}
    try:
        request = Request(url, headers={"User-Agent": "ObservatoirePresidentielle/0.3 (historical-source research)"})
        with urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_BYTES + 1)
            receipt.update({"httpStatus": response.status, "resolvedUrl": response.geturl(),
                            "contentType": response.headers.get("Content-Type", "")})
            charset = response.headers.get_content_charset() or "utf-8"
        if len(data) > MAX_BYTES:
            receipt["accessStatus"] = "response_exceeds_limit_not_cached"
        else:
            path = raw / (key + ".body")
            path.write_bytes(data)
            receipt.update({"bodySHA256": sha256(data).hexdigest(), "bytes": len(data),
                            "rawFile": str(path.relative_to(events))})
            if "html" in receipt["contentType"]:
                metadata, text = inspect_html(data, charset)
                receipt.update(metadata)
                (raw / (key + ".text")).write_text(text)
            else:
                receipt["accessStatus"] = "non_html_retrieved_review_pending"
    except HTTPError as error:
        receipt.update({"accessStatus": "http_error", "httpStatus": error.code, "error": str(error)})
    except Exception as error:
        receipt.update({"accessStatus": "retrieval_error", "error": f"{type(error).__name__}: {error}"})
    receipt = reclassify_receipt(receipt)
    metadata_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    return receipt


def build(events=DEFAULT_OUT, *, offline=False, workers=4, timeout=12):
    events = Path(events)
    targets = acquisition_targets(events)
    output = events / "completion"
    output.mkdir(exist_ok=True)
    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(acquire_one, url, ids, events, offline=offline, timeout=timeout): url
                for url, ids in sorted(targets.items())}
        for job in as_completed(jobs):
            results.append(job.result())
            if len(results) % 25 == 0:
                print(f"Acquisition receipts {len(results)}/{len(targets)}", flush=True)
    results.sort(key=lambda row: row["requestedUrl"])
    path = output / "source-acquisition-receipts.jsonl"
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in results))
    report = {"schemaVersion": 1, "status": "source_access_audit_not_occurrence_validation",
        "targetUrls": len(targets), "receipts": len(results),
        "accessStatuses": dict(sorted(Counter(row["accessStatus"] for row in results).items())),
        "httpStatuses": dict(sorted(Counter(str(row.get("httpStatus")) for row in results).items())),
        "receiptSHA256": sha256(path.read_bytes()).hexdigest(),
        "sourceVerification": "Pending manual claim/date review; HTTP 200 alone never certifies content",
        "independentReview": "Pending; not inferred from a download or a second inspection by the same model",
        "rateFitEligible": False}
    (output / "source-acquisition-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--timeout", type=int, default=12)
    args = parser.parse_args()
    build(args.events, offline=args.offline, workers=args.workers, timeout=args.timeout)


if __name__ == "__main__":
    main()
