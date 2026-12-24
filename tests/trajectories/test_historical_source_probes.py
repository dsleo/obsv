import io
import unittest
import zipfile

from scripts.trajectories.historical_source_probes import bnf_catalogue, gkg_records


def archive(name, content):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr(name, content)
    stream.seek(0)
    return zipfile.ZipFile(stream)


class SourceProbeTests(unittest.TestCase):
    def test_translated_upstream_id_reuse_does_not_merge_distinct_articles(self):
        row = [""] * 27
        row[:5] = ["20170125120000-T18", "20170125120000", "1", "example.org", "https://example.org/a"]
        row[9] = "1#France#FR#FR#46#2#FR"
        first = "\t".join(row)
        row[4] = "https://example.org/b"
        second = "\t".join(row)
        rows, _ = gkg_records(archive("translated.csv", first + "\n" + second + "\n"))
        self.assertEqual(rows[0]["upstreamRecordId"], rows[1]["upstreamRecordId"])
        self.assertNotEqual(rows[0]["sourceRecordId"], rows[1]["sourceRecordId"])
        self.assertEqual(len(rows), 2)

    def test_gkg_column_mapping_and_missing_old_titles(self):
        row = [""] * 27
        row[0:5] = ["20170125120000-1", "20170125120000", "1", "example.org", "https://example.org/a"]
        row[7], row[9], row[11] = "ELECTION;", "1#France#FR#FR#46#2#FR", "francois fillon"
        old = "\t".join(row)
        row[0], row[26] = "20220303120000-1", "<PAGE_TITLE>France &amp; election</PAGE_TITLE>"
        modern = "\t".join(row)
        rows, diagnostic = gkg_records(archive("data.csv", old + "\n" + modern + "\ninvalid\n"))
        self.assertEqual(diagnostic, {"rawRows": 3, "malformedRows": 1, "franceCandidateRows": 2})
        self.assertIsNone(rows[0]["title"])
        self.assertEqual(rows[1]["title"], "France & election")
        self.assertFalse(rows[0]["rateFitEligible"])
        self.assertEqual(rows[0]["persons"], ["francois fillon"])

    def test_bnf_is_a_source_catalogue_not_event_data(self):
        data = 'url;frequency;depth;typology;election;geography;party;candidate\nhttps://example.org;daily;host;media;presidential;France;;\n'
        rows, diagnostic = bnf_catalogue(archive("Data_elections_bnf_2017.csv", data))
        self.assertEqual(diagnostic[0]["records"], 1)
        self.assertEqual(rows[0]["year"], 2017)
        self.assertEqual(rows[0]["url"], "https://example.org")
        self.assertNotIn("date", rows[0])


if __name__ == "__main__":
    unittest.main()
