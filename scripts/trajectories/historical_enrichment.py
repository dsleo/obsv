"""Cache campaign sources and extract attributable evidence passages.

This supplements discovery, not incidence coverage. No candidate passage becomes
an occurrence automatically. Wikipedia references remain unverified publisher
links until a separate source review is recorded.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

from scripts.trajectories.historical_events import DEFAULT_OUT, Node, Tree

BASE = "https://fr.wikipedia.org"


def write_jsonl(path: Path, rows: list[dict]):
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode()
    if path.suffix == ".gz":
        with path.open("wb") as handle:
            with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
                zipped.write(data)
    else:
        path.write_bytes(data)


def read_jsonl(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def extract_passages(payload: dict, source: dict) -> list[dict]:
    page = payload["parse"]
    base = source.get("baseUrl", BASE)
    root = Tree(page["text"]).root
    references = {}
    for node in root.descendants("li"):
        if node.attrs.get("id", "").startswith("cite_note"):
            references[node.attrs["id"]] = sorted({a.attrs["href"] for a in node.descendants("a")
                                                    if a.attrs.get("href", "").startswith(("https://", "http://"))})
    rows, seen = [], set()
    section = "Introduction"

    def walk(node: Node, table_context: str | None = None):
        if any(node.has_class(c) for c in ("reflist", "references", "mw-references-wrap", "navbox", "toc", "metadata")):
            return
        if node.attrs.get("id", "").startswith("cite_note"):
            return
        if node.tag == "tr":
            table_context = node.text()[:3000]
        yield node, table_context
        for child in node.children:
            if isinstance(child, Node):
                yield from walk(child, table_context)

    for node, table_context in walk(root):
        if node.tag in {"h2", "h3", "h4"}:
            section = node.text().replace("modifier le code", "").strip(" []")
        # Leaf table cells matter: candidate declaration dates often live there.
        if node.tag not in {"p", "li", "td"} or any(n.tag in {"p", "li", "td"} for n in node.descendants()):
            continue
        text = node.text()
        if len(text) < 40 or len(text) > 10000:
            continue
        digest = sha256((source["id"] + "\n" + text).encode()).hexdigest()[:24]
        if digest in seen:
            continue
        seen.add(digest)
        links = list(node.descendants("a"))
        cited = set()
        for a in links:
            href = a.attrs.get("href", "")
            if href.startswith("#cite_note"):
                cited.update(references.get(href[1:], []))
            elif href.startswith(("http://", "https://")):
                cited.add(href)
        rows.append({
            "passageId": "passage:" + digest, "sourceDocumentId": source["id"],
            "campaignIds": source["campaignIds"], "section": section, "text": text,
            "tableContext": table_context,
            "pageRevisionId": page["revid"], "pageTitle": page["title"],
            "pageUrl": base + "/w/index.php?" + urlencode({"oldid": page["revid"]}),
            "citedPublisherUrls": sorted(cited),
            "entityUrls": sorted({urljoin(base, a.attrs["href"]) for a in links if a.attrs.get("href", "").startswith("/wiki/")}),
            "license": "CC-BY-SA-4.0", "reviewStatus": "unreviewed",
            "temporalUse": "retrospective evidence; no historical availability time asserted",
        })
    if not rows:
        raise ValueError(f"No evidence passages found in {page['title']}")
    return rows


def build(out: Path = DEFAULT_OUT, *, offline: bool = False) -> dict:
    config = json.loads((out / "enrichment-sources.json").read_text())
    raw = out / "raw/enrichment"
    raw.mkdir(parents=True, exist_ok=True)
    documents, passages, failures = [], [], []
    limited = False
    for source in config["sources"]:
        base = source.get("baseUrl", BASE)
        path = raw / (source["id"] + ".json")
        url = base + "/w/api.php?" + urlencode({"action": "parse", "page": source["title"], "prop": "text|revid", "redirects": 1, "format": "json", "formatversion": 2})
        try:
            if not path.exists():
                if offline or limited:
                    raise FileNotFoundError(f"No cached response: {source['id']}")
                request = Request(url, headers={"User-Agent": "ObservatoirePresidentielle/0.2 (historical campaign research)"})
                for attempt in range(3):
                    try:
                        with urlopen(request, timeout=30) as response:
                            data = response.read()
                        break
                    except HTTPError as exc:
                        if exc.code not in {429, 503} or attempt == 2:
                            raise
                        retry = exc.headers.get("Retry-After", "")
                        delay = max(15 * (attempt + 1), int(retry) if retry.isdigit() else 0)
                        if delay > 60:
                            raise
                        print(f"Backoff {delay}s for {source['id']}", flush=True)
                        time.sleep(delay)
                payload = json.loads(data)
                if "parse" not in payload:
                    raise ValueError(payload.get("error"))
                extract_passages(payload, source)
                path.write_bytes(data)
                time.sleep(2)
            data = path.read_bytes()
            payload = json.loads(data)
            rows = extract_passages(payload, source)
            passages.extend(rows)
            documents.append({
                **source, "resolvedTitle": payload["parse"]["title"], "pageRevisionId": payload["parse"]["revid"],
                "pageUrl": base + "/w/index.php?" + urlencode({"oldid": payload["parse"]["revid"]}),
                "requestUrl": url, "rawFile": str(path.relative_to(out)), "sha256": sha256(data).hexdigest(),
                "retrievedAt": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                "retrievalTimeBasis": "cache file modification time", "passages": len(rows),
                "license": "CC-BY-SA-4.0", "sourceKind": "retrospective_secondary",
            })
            print(f"{source['id']}: {len(rows)} passages", flush=True)
        except Exception as exc:
            if isinstance(exc, HTTPError) and exc.code in {429, 503}:
                limited = True
            failures.append({"sourceDocumentId": source["id"], "error": str(exc)})
            print(f"FAILED {source['id']}: {exc}", flush=True)
    write_jsonl(out / "source-documents.jsonl", documents)
    write_jsonl(out / "evidence-passages.jsonl.gz", passages)
    manifest = {
        "schemaVersion": 1, "builderSha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "configSha256": sha256((out / "enrichment-sources.json").read_bytes()).hexdigest(),
        "documents": len(documents), "passages": len(passages), "failures": failures,
        "attribution": "Wikipedia contributors; CC BY-SA 4.0. Parsed and normalized passages, sections and reference links; linked publishers retain their rights.",
        "licenseUrl": "https://creativecommons.org/licenses/by-sa/4.0/",
        "rateFitEligible": False,
        "artifacts": {name: {"sha256": sha256((out / name).read_bytes()).hexdigest(), "bytes": (out / name).stat().st_size}
                      for name in ("source-documents.jsonl", "evidence-passages.jsonl.gz")},
    }
    (out / "enrichment-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    result = build(args.out, offline=args.offline)
    print(json.dumps({k: result[k] for k in ("documents", "passages", "failures")}))
    if result["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
