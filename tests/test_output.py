"""The three ways the list is written out, and the command line around them."""
import contextlib
import csv
import io
import json
import unittest

from contracts_ending import TedError, cli, ending_soon, parse_notice
from contracts_ending.output import to_csv, to_json, to_table
from contracts_ending.ted import COLUMNS, Result

from .support import TODAY, http_error, load_answer, notices, offline_client, pages


def result(months=28, **options):
    parsed = [parse_notice(item) for item in notices()]
    rows = ending_soon(parsed, months=months, today=TODAY, **options)
    return Result(contracts=rows, query="form-type = result AND (place-of-performance IN (DEU) OR (buyer-country = DEU AND "
                                         "place-of-performance IN (00 anyw anyw-eea)))", today="2026-12-23", until="2029-04-23",
                  notices_matching=11, notices_read=11, notices_with_end=9, complete=True)


class Csv(unittest.TestCase):
    def test_header_and_rows(self):
        text = to_csv(result())
        lines = list(csv.reader(io.StringIO(text)))
        self.assertEqual(lines[0], COLUMNS)
        self.assertEqual(len(lines), 1 + 6)
        self.assertTrue(text.endswith("\n"))
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual([row["publication_number"] for row in rows],
                         ["796747-2025", "867362-2026", "888995-2026", "290689-2026", "589619-2024", "253613-2025"])

    def test_cells(self):
        rows = {row["publication_number"]: row for row in csv.DictReader(io.StringIO(to_csv(result())))}
        merged = rows["589619-2024"]
        self.assertEqual(merged["end"], "2027-12-31")
        self.assertEqual(merged["end_is_estimate"], "false")
        self.assertEqual(merged["days_left"], "373")
        self.assertEqual(merged["value"], "1270040")
        self.assertEqual(merged["currency"], "EUR")
        self.assertEqual(merged["contractors"], "IBYKUS AG für Informationstechnologie")
        self.assertEqual(merged["subject"], "Mobile Anwendungssoftware (App) zur Antragstellerkommunikation (ASK)")
        self.assertEqual(merged["url"], "https://ted.europa.eu/en/notice/-/detail/589619-2024")
        estimated = rows["253613-2025"]
        self.assertEqual((estimated["end"], estimated["end_is_estimate"], estimated["start_is_estimate"]),
                         ("2029-03-31", "true", "true"))
        self.assertEqual((estimated["value"], estimated["currency"]), ("", ""))
        lots = rows["888995-2026"]
        self.assertEqual(lots["end_dates"], "2027-09-19; 2028-04-26")
        self.assertEqual(lots["place_of_performance"], "DEZZZ; DEC04; DEB22")
        self.assertEqual((lots["framework_agreement"], lots["lots"]), ("true", "2"))

    def test_text_cannot_become_a_spreadsheet_formula(self):
        data = result()
        data.contracts[0]["subject"] = '=HYPERLINK("http://example.invalid";"Click")'
        data.contracts[1]["buyer"] = "+49 Example"
        data.contracts[2]["contractors"] = ["@Example GmbH", "Beta AG"]
        rows = list(csv.DictReader(io.StringIO(to_csv(data))))
        self.assertEqual(rows[0]["subject"], '\'=HYPERLINK("http://example.invalid";"Click")')
        self.assertEqual(rows[1]["buyer"], "'+49 Example")
        self.assertEqual(rows[2]["contractors"], "'@Example GmbH; Beta AG")

    def test_limit_and_empty_list(self):
        self.assertEqual(len(to_csv(result(), limit=2).splitlines()), 3)
        self.assertEqual(to_csv(result(months=1)).splitlines(), [",".join(COLUMNS)])


class Json(unittest.TestCase):
    def test_envelope_and_contracts(self):
        data = result()
        loaded = json.loads(to_json(data))
        self.assertEqual(list(loaded), ["source", "generated", "until", "query", "notices_matching", "notices_read",
                                        "notices_with_end", "complete", "count", "contracts"])
        self.assertEqual(loaded["source"], "TED (Tenders Electronic Daily, https://ted.europa.eu), © European Union")
        self.assertEqual((loaded["generated"], loaded["until"], loaded["count"], loaded["complete"]),
                         ("2026-12-23", "2029-04-23", 6, True))
        self.assertEqual(loaded["contracts"], data.contracts)
        self.assertEqual(list(loaded["contracts"][0]), COLUMNS)

    def test_types_and_plain_characters(self):
        text = to_json(result())
        self.assertIn("Universität des Saarlandes", text)   # not escaped
        first = json.loads(text)["contracts"][0]
        self.assertIs(first["end_is_estimate"], False)
        self.assertIsNone(first["value"])
        self.assertEqual(first["contractors"], ["PASS System Management AG"])
        self.assertEqual(first["renewals"], 2)

    def test_limit(self):
        loaded = json.loads(to_json(result(), limit=1))
        self.assertEqual((loaded["count"], len(loaded["contracts"])), (1, 1))


class Table(unittest.TestCase):
    def test_table(self):
        lines = to_table(result()).splitlines()
        self.assertEqual(lines[0].split(), ["Ends", "Buyer", "Subject", "Contractor", "Value", "Notice"])
        self.assertTrue(lines[2].startswith("2027-06-30   Das Saarland, vertr. d.d.…"))
        self.assertTrue(lines[2].endswith("796747-2025"))
        self.assertIn("IBYKUS AG für Information…   1,270,040 EUR  589619-2024", lines[6])
        self.assertTrue(lines[7].startswith("~2029-03-31  Entsorgungsverband Saar"))
        self.assertEqual(lines[8], "")
        self.assertEqual(lines[9], "6 contracts end between 2026-12-23 and 2029-04-23.")
        self.assertEqual(lines[10], "Read: 11 of 11 matching award notices; 9 of them state an end date or a duration.")
        self.assertEqual(lines[11], "~ = end date estimated from the stated duration.")
        self.assertEqual(lines[12], "Source: TED (Tenders Electronic Daily, https://ted.europa.eu), © European Union.")
        self.assertTrue(all(len(line) <= 138 for line in lines))

    def test_empty_and_limited(self):
        self.assertEqual(to_table(result(months=1)).splitlines()[0], "0 contracts end between 2026-12-23 and 2029-04-23.")
        limited = to_table(result(), limit=1)
        self.assertIn("6 contracts end between 2026-12-23 and 2029-04-23 (first 1 shown).", limited)
        self.assertNotIn("estimated", limited)   # no estimate among the lines shown


class CommandLine(unittest.TestCase):
    def run_cli(self, arguments, answers):
        client, opener, _ = offline_client(answers)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(arguments, client=client)
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue(), opener

    def test_table_is_the_default(self):
        code, out, err, opener = self.run_cli(["--country", "DEU", "--region", "DEC", "--cpv", "72,48", "--months", "60"],
                                              [load_answer()])
        self.assertEqual(code, 0)
        self.assertIn("Ends ", out)
        self.assertIn("Source: TED", out)
        self.assertIn("TED: page 1, 11 of 11 notices read.", err)
        self.assertIn("classification-cpv IN (72* 48*)", opener.requests[0]["body"]["query"])

    def test_csv_and_json(self):
        code, out, err, _ = self.run_cli(["--country", "DEU", "--format", "csv", "--months", "60", "--quiet"], [load_answer()])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[0], ",".join(COLUMNS))
        code, out, err, _ = self.run_cli(["--country", "DEU", "--format", "json", "--months", "60", "--limit", "2",
                                          "--services-and-supplies-only", "--quiet"], [load_answer()])
        self.assertEqual((code, err), (0, ""))
        loaded = json.loads(out)
        self.assertEqual(loaded["count"], 2)
        self.assertTrue(all(row["contract_type"] != "works" for row in loaded["contracts"]))

    def test_options_reach_the_search(self):
        code, out, _, opener = self.run_cli(["--country", "deu", "--since", "2025-01-01", "--include-short", "--months", "12",
                                             "--format", "json", "--quiet"], [load_answer()])
        self.assertEqual(code, 0)
        self.assertIn("publication-date >= 20250101", opener.requests[0]["body"]["query"])
        self.assertIn("831739-2026", [row["publication_number"] for row in json.loads(out)["contracts"]])

    def test_a_wrong_value_exits_with_1(self):
        for arguments, words in ((["--country", "DE"], 'Did you mean "DEU"?'),
                                 (["--country", "DEU", "--region", "Saarland"], "not a NUTS region code"),
                                 (["--country", "DEU", "--cpv", "IT"], "not a CPV code prefix"),
                                 (["--country", "DEU", "--since", "last year"], "not a date"),
                                 (["--country", "DEU", "--months", "0"], "must be between 1 and 120"),
                                 (["--country", "DEU", "--max-pages", "many"], "not a whole number"),
                                 (["--country", "DEU", "--format", "xml"], "invalid choice"),
                                 (["--region", "DEC"], "--country"),
                                 (["--country", "DEU", "--nonsense"], "unrecognized arguments")):
            code, out, err, opener = self.run_cli(arguments, [])
            self.assertEqual(code, 1, arguments)
            self.assertEqual(out, "")
            self.assertIn("error:", err)
            self.assertIn(words, err, arguments)
            self.assertEqual(opener.requests, [])

    def test_a_failing_api_exits_with_1(self):
        body = b'{"message":"Value \'XXX\' is not supported for search field \'place-of-performance\' in expert search"}'
        code, out, err, _ = self.run_cli(["--country", "XXX"], [http_error(400, body)])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("contracts-ending: error: TED rejected the query: Value 'XXX' is not supported", err)
        code, out, err, _ = self.run_cli(["--country", "DEU", "--quiet"], [http_error(403)])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("HTTP 403", err)

    def test_an_incomplete_list_is_announced(self):
        answers = pages(notices(), 250)
        answers[0]["totalNoticeCount"] = 180124
        code, out, err, _ = self.run_cli(["--country", "DEU", "--max-pages", "1", "--quiet"], answers)
        self.assertEqual(code, 0)
        self.assertIn("Warning: the list is incomplete. Only the newest 11 of 180,124 matching award notices were read "
                      "(back to 2024-04-09).", err)
        self.assertIn("Read: 11 of 180,124 matching award notices", out)

    def test_help_explains_every_option(self):
        code, out, _, _ = self.run_cli(["--help"], [])
        self.assertEqual(code, 0)
        for option in ("--country", "--region", "--cpv", "--months", "--format", "--max-pages",
                       "--services-and-supplies-only", "--include-short", "--since", "--limit", "--quiet", "--version"):
            self.assertIn(option, out)
        self.assertIn("exit status", out)

    def test_ted_error_is_an_exception(self):
        self.assertTrue(issubclass(TedError, Exception))


if __name__ == "__main__":
    unittest.main()
