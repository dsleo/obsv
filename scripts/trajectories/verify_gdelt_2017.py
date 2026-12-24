"""Check reconstructed 2017 GDELT receipts and the frozen output identity.

Without --archives this validates the portable manifest and compressed output.
With --archives it also hashes the separately retained local daily ZIPs.
This does not certify original acquisition times or completeness of news coverage.
"""
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"


def digest(path, *, compressed=False):
    value = sha256()
    opener = gzip.open if compressed else open
    with opener(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def verify(events=EVENTS, *, archives=False):
    manifest = json.loads((events / "gdelt-events-fr-presidential-2017-window.manifest.json").read_text())
    review = json.loads((events / "gdelt-candidate-actor-review-2017-window.manifest.json").read_text())
    start, end = date(2016, 12, 4), date(2017, 4, 22)
    expected = {(start + timedelta(days=i)).strftime("%Y%m%d") + ".export.CSV.zip" for i in range((end-start).days+1)}
    receipts = manifest["archiveReceipts"]
    names = [row["file"] for row in receipts]
    if manifest.get("status") != "reconstructed_from_retained_archives_not_original_acquisition_receipts" or manifest["window"]["start"] != start.isoformat() or manifest["window"]["end"] != end.isoformat():
        raise ValueError("Wrong 2017 reconstructed provenance or window")
    if len(names) != len(expected) or set(names) != expected or not manifest.get("archiveCoverageComplete"):
        raise ValueError("Incomplete or duplicate daily archive receipts")
    output = manifest["output"]
    if Path(output["file"]).name != output["file"]:
        raise ValueError("Invalid output filename")
    artifact = events / output["file"]
    if artifact.stat().st_size != output["bytes"] or digest(artifact) != output["sha256"]:
        raise ValueError("Compressed output does not match reconstructed manifest")
    plain = digest(artifact, compressed=True)
    if plain != output["uncompressedSha256"] or plain != review["sourceDatasetSha256"] or plain != manifest["reconstruction"]["rebuiltUncompressedSha256"]:
        raise ValueError("Uncompressed output does not match frozen review and reconstruction")
    if archives:
        raw = events / "raw/gdelt-events-1.0"
        for receipt in receipts:
            archive = raw / receipt["file"]
            if archive.stat().st_size != receipt["bytes"] or digest(archive) != receipt["sha256"]:
                raise ValueError(f"Retained archive differs: {receipt['file']}")
    return {"status": "reconstruction_verified", "dailyArchives": len(names), "localArchivesHashed": archives,
            "uncompressedSha256": plain, "originalAcquisitionReceiptsRecovered": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", action="store_true", help="also hash all 140 separately retained local ZIPs")
    args = parser.parse_args()
    print(json.dumps(verify(archives=args.archives), indent=2))


if __name__ == "__main__":
    main()
