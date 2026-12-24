"""Fetch a versioned WCEP discovery corpus, without treating mentions as fitted events.

Standard library only. Cache exact API responses and record their hashes. Offline
rebuilds use that cache; --refresh explicitly replaces it. No LLM, keys or paid API.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
import gzip
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.parse import unquote, urlencode, urljoin
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "data/trajectories/historical/events"
BASE = "https://en.wikipedia.org"
MONTHS = ("", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
FRANCE = re.compile(
    r"\b(?:France|French|Macron|Hollande|Sarkozy|Fillon|M[eé]lenchon|Le Pen|"
    r"Bayrou|Hamon|P[eé]cresse|Zemmour|Jadot|Taubira|S[eé]gol[eè]ne Royal|Bardella|Attal|"
    r"Jospin|Chirac|Villepin|Darmanin|Dupont-Aignan)\b", re.I
)


@dataclass
class Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Node | str] = field(default_factory=list)

    def has_class(self, name: str) -> bool:
        return name in self.attrs.get("class", "").split()

    def descendants(self, tag: str | None = None):
        for child in self.children:
            if isinstance(child, Node):
                if tag is None or child.tag == tag:
                    yield child
                yield from child.descendants(tag)

    def text(self, *, skip_lists: bool = False, skip_external: bool = False) -> str:
        def pieces(node):
            if isinstance(node, str):
                return node
            if node.tag in {"script", "style", "figure"}:
                return ""
            if skip_lists and node.tag in {"ul", "ol"}:
                return ""
            if skip_external and node.tag == "a" and node.has_class("external"):
                return ""
            return "".join(pieces(c) for c in node.children)
        return re.sub(r"\s+", " ", "".join(pieces(c) for c in self.children)).strip()


class Tree(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def leaf_items(node: Node, context: tuple[Node, ...] = ()):
    for child in node.children:
        if not isinstance(child, Node) or child.tag != "li":
            continue
        lists = [c for c in child.children if isinstance(c, Node) and c.tag in {"ul", "ol"}]
        if lists:
            for sublist in lists:
                yield from leaf_items(sublist, (*context, child))
        elif child.text():
            yield child, context


def own_links(node: Node) -> list[Node]:
    """Links from this item's description, excluding nested child stories."""
    result = []
    for child in node.children:
        if isinstance(child, Node) and child.tag not in {"ul", "ol"}:
            if child.tag == "a":
                result.append(child)
            result.extend(own_links(child))
    return result


def parse_month(payload: dict) -> tuple[list[dict], list[str]]:
    page = payload["parse"]
    root = Tree(page["text"]).root
    records, days = [], []
    for day in root.descendants():
        if not day.has_class("current-events-main"):
            continue
        match = re.fullmatch(r"(\d{4})_([A-Za-z]+)_(\d{1,2})", day.attrs.get("id", ""))
        if not match:
            raise ValueError(f"Unrecognized day identity: {day.attrs.get('id')}")
        year, month, number = match.groups()
        stamp = date(int(year), MONTHS.index(month), int(number)).isoformat()
        days.append(stamp)
        content = next((n for n in day.descendants() if n.has_class("current-events-content")), None)
        if content is None:
            raise ValueError(f"Missing content container for {stamp}")
        category = None
        for child in content.children:
            if not isinstance(child, Node):
                continue
            if child.has_class("current-events-content-heading"):
                category = child.text()
            elif child.tag not in {"ul", "ol"} and not any(child.descendants("ul")):
                heading = next(child.descendants("b"), None)
                if heading is not None:
                    category = heading.text()
            elif child.tag in {"ul", "ol"}:
                for item, parents in leaf_items(child):
                    summary = item.text(skip_external=True)
                    context = [p.text(skip_lists=True, skip_external=True) for p in parents]
                    links = [link for n in (*parents, item) for link in own_links(n)]
                    sources = sorted({urljoin(BASE, a.attrs["href"]) for a in links
                                      if a.has_class("external") and a.attrs.get("href", "").startswith(("http://", "https://", "//"))})
                    entities = sorted({urljoin(BASE, a.attrs["href"]) for a in links
                                       if a.attrs.get("href", "").startswith("/wiki/")})
                    identity = json.dumps([stamp, context, summary], ensure_ascii=False)
                    record_id = "wcep:" + sha256(identity.encode()).hexdigest()[:24]
                    evidence = " ".join([summary, *context, *(unquote(u).replace('_', ' ') for u in entities)])
                    matches = sorted({m.group(0).lower() for m in FRANCE.finditer(evidence)})
                    records.append({
                        "sourceRecordId": record_id,
                        "date": stamp,
                        "dateSemantics": "WCEP daily listing date; occurrence and first-publication times require verification",
                        "summary": summary,
                        "context": context,
                        "sourceCategory": category,
                        "sourceUrls": sources,
                        "entityUrls": entities,
                        "franceMatchTerms": matches,
                        "pageTitle": page["title"],
                        "pageRevisionId": page["revid"],
                        "pageUrl": BASE + "/w/index.php?" + urlencode({"oldid": page["revid"]}) + "#" + day.attrs["id"],
                        "license": "CC-BY-SA-4.0 (Wikipedia summary; linked publishers retain their rights)",
                        "reviewStatus": "unreviewed",
                        "occurrenceId": None,
                        "eventType": None,
                        "generationMode": "unclassified",
                        "rateFitEligible": False,
                    })
    if not days:
        raise ValueError(f"No supported daily containers in {page['title']}; do not interpret as zero events")
    if len(days) != len(set(days)):
        raise ValueError(f"Duplicate daily containers in {page['title']}")
    return records, days


def months_for(campaigns: list[dict]) -> list[tuple[int, int]]:
    months = set()
    for c in campaigns:
        cursor = date.fromisoformat(c["start"]).replace(day=1)
        end = date.fromisoformat(c["end"])
        while cursor <= end:
            months.add((cursor.year, cursor.month))
            cursor = date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
    return sorted(months)


def memberships(stamp: str, campaigns: list[dict]) -> list[str]:
    return [c["id"] for c in campaigns if c["start"] <= stamp <= c["end"]]


def fetch_month(year: int, month: int, raw: Path, *, offline: bool, refresh: bool) -> tuple[dict, dict]:
    path = raw / f"{MONTHS[month]}-{year}.json"
    meta_path = path.with_suffix(".meta.json")
    title = f"Portal:Current events/{MONTHS[month]} {year}"
    url = BASE + "/w/api.php?" + urlencode({
        "action": "parse", "page": title, "prop": "text|revid", "format": "json", "formatversion": 2,
    })
    if refresh or not path.exists():
        if offline:
            raise FileNotFoundError(f"No cached response: {path}")
        request = Request(url, headers={"User-Agent": "ObservatoirePresidentielle/0.1 (historical event research; local reproducible corpus)"})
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
                    raise  # Leave a long server-requested pause to a later run.
                print(f"Rate limited; waiting {delay}s before retrying {title}", flush=True)
                time.sleep(delay)
        payload = json.loads(data)
        if "error" in payload:
            raise ValueError(str(payload["error"]))
        parse_month(payload)  # Reject unsupported/error responses before caching.
        path.write_bytes(data)
        meta_path.write_text(json.dumps({"retrievedAt": datetime.now(timezone.utc).isoformat(), "requestUrl": url}, indent=2) + "\n")
        time.sleep(2)
    data = path.read_bytes()
    metadata = json.loads(meta_path.read_text()) if meta_path.exists() else {
        "retrievedAt": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
        "retrievalTimeBasis": "cache file modification time", "requestUrl": url,
    }
    return json.loads(data), {
        **metadata, "file": str(path.relative_to(raw.parent)), "sha256": sha256(data).hexdigest(),
        "bytes": len(data), "title": title,
    }


def build(campaigns: list[dict], out: Path, *, offline: bool = False, refresh: bool = False) -> dict:
    if offline and refresh:
        raise ValueError("--offline and --refresh cannot be combined")
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    records, sources, failures, covered_days = {}, [], [], set()
    rate_limited = False
    for year, month in months_for(campaigns):
        try:
            if rate_limited and (refresh or not (raw / f"{MONTHS[month]}-{year}.json").exists()):
                raise RuntimeError("Not requested: server rate limit reached earlier in this run; resume later")
            payload, meta = fetch_month(year, month, raw, offline=offline, refresh=refresh)
            rows, days = parse_month(payload)
            covered_days.update(days)
            meta.update({"pageRevisionId": payload["parse"]["revid"], "parsedDays": len(days), "parsedRecords": len(rows)})
            sources.append(meta)
            for row in rows:
                member = memberships(row["date"], campaigns)
                if member:
                    row["campaignIds"] = member
                    records[row["sourceRecordId"]] = row
            print(f"{year}-{month:02}: {len(days)} days, {len(rows)} global records", flush=True)
        except Exception as exc:
            if isinstance(exc, HTTPError) and exc.code in {429, 503}:
                rate_limited = True
            failures.append({"month": f"{year}-{month:02}", "error": str(exc)})
            print(f"{year}-{month:02}: FAILED {exc}", flush=True)
    rows = sorted(records.values(), key=lambda r: (r["date"], r["sourceRecordId"]))
    selected = [r for r in rows if r["franceMatchTerms"]]
    # A deterministic gzip stream keeps byte hashes stable on offline rebuilds.
    with (out / "global-context.jsonl.gz").open("wb") as handle:
        with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
            for row in rows:
                zipped.write((json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode())
    (out / "france-candidates.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in selected))
    coverage = []
    for campaign in campaigns:
        start, end = date.fromisoformat(campaign["start"]), date.fromisoformat(campaign["end"])
        expected = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
        subset = [r for r in selected if campaign["id"] in r["campaignIds"]]
        observed = {r["date"] for r in subset}
        coverage.append({
            **campaign, "windowDays": len(expected), "calendarWeeks": len(expected) / 7,
            "daysWithParsedContainer": sum(d in covered_days for d in expected),
            "missingContainerDays": [d for d in expected if d not in covered_days],
            "daysWithoutFranceCandidate": sum(d in covered_days and d not in observed for d in expected),
            "franceCandidateRecords": len(subset),
            "globalContextRecords": sum(campaign["id"] in r["campaignIds"] for r in rows),
            "franceCandidatesWithSourceUrl": sum(bool(r["sourceUrls"]) for r in subset),
        })
    manifest = {
        "schemaVersion": 1, "status": "discovery_corpus_not_gold_events", "rateFitEligible": False,
        "builderSha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "campaignConfigSha256": sha256(json.dumps(campaigns, sort_keys=True).encode()).hexdigest(),
        "source": "English Wikipedia Current Events Portal; Wikipedia contributors",
        "license": "CC-BY-SA-4.0", "licenseUrl": "https://creativecommons.org/licenses/by-sa/4.0/",
        "attribution": "Each record links its source page revision and publisher references; modifications: parsed, normalized, date-windowed, France-filtered.",
        "selectionPolicy": "Case-insensitive France/French or named French political actor match in summary, context or internal entity URL. External publisher URLs excluded. Broad discovery filter, not an electoral relevance label.",
        "selectorRegex": FRANCE.pattern,
        "globalRecords": len(rows), "franceCandidateRecords": len(selected),
        "uniqueLinkedNewsUrls": len({u for r in selected for u in r["sourceUrls"]}),
        "campaigns": coverage, "sources": sources, "failures": failures,
        "candidateCategories": dict(Counter(r["sourceCategory"] for r in selected)),
        "artifacts": {name: {"sha256": sha256((out / name).read_bytes()).hexdigest(), "bytes": (out / name).stat().st_size}
                      for name in ("global-context.jsonl.gz", "france-candidates.jsonl")},
        "limitations": [
            "Retrospective curated English-language news selection; routine visits/proposals and local actors are undercovered.",
            "Source record IDs are not canonical occurrence IDs; repeated coverage and compound summaries require adjudication.",
            "A parsed day without a selected record is not an observed zero for political event incidence.",
            "Daily listing dates are not verified occurrence, publication or availability timestamps.",
            "Parent page revision does not pin transcluded daily templates. Exact cached responses and their SHA-256 digests are authoritative for this build.",
            "France filter omits external shocks; full global-context corpus is retained for a separately declared context selection policy.",
            "No impact, causal, generation-mode, actor-state or legal-stage labels are inferred.",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_OUT / "campaigns.json")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    manifest = build(json.loads(args.config.read_text())["campaigns"], args.out, offline=args.offline, refresh=args.refresh)
    print(json.dumps({k: manifest[k] for k in ("globalRecords", "franceCandidateRecords", "uniqueLinkedNewsUrls", "failures")}, indent=2))
    if manifest["failures"] or any(c["missingContainerDays"] for c in manifest["campaigns"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
