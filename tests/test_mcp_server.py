"""The MCP server. What the tools answer is plain Python and is tested everywhere; the two tests at the end
need the optional `mcp` package and are skipped without it."""
import asyncio
import sys
import unittest

from contracts_ending import mcp_server

from .support import TODAY, load_answer, notices, offline_client, pages


class Lookup(unittest.TestCase):
    def setUp(self):
        self.real_client = mcp_server._client
        mcp_server._cache.clear()

    def tearDown(self):
        mcp_server._client = self.real_client
        mcp_server._cache.clear()

    def use(self, answers):
        mcp_server._client, opener, _ = offline_client(answers)
        return opener

    def test_answer(self):
        opener = self.use([load_answer()])
        answer = mcp_server.lookup("DEU", region="DEC", cpv="72,48", months=12, limit=2, today=TODAY)
        self.assertEqual(opener.requests[0]["body"]["query"],
                         "form-type = result AND (place-of-performance IN (DEU) OR (buyer-country = DEU AND "
                         "place-of-performance IN (00 anyw anyw-eea))) AND place-of-performance IN (DEC) AND "
                         "classification-cpv IN (72* 48*) AND publication-date >= 20240101 SORT BY publication-number DESC")
        self.assertEqual(list(answer), ["source", "attribution", "generated", "until", "count", "returned", "notices_read",
                                        "notices_matching", "notices_with_end", "complete", "contracts"])
        self.assertIn("© European Union", answer["source"])
        self.assertIn("Name the source", answer["attribution"])
        self.assertEqual((answer["generated"], answer["until"]), ("2026-12-23", "2027-12-23"))
        self.assertEqual((answer["count"], answer["returned"], answer["complete"]), (4, 2, True))
        self.assertEqual([row["publication_number"] for row in answer["contracts"]], ["796747-2025", "867362-2026"])
        self.assertIn("end_is_estimate", answer["contracts"][0])
        self.assertTrue(answer["contracts"][0]["url"].startswith("https://ted.europa.eu/"))

    def test_the_same_question_is_not_sent_to_ted_twice(self):
        opener = self.use([load_answer()])
        first = mcp_server.lookup("DEU", months=12, today=TODAY)
        second = mcp_server.lookup("deu", months=28, limit=1, services_and_supplies_only=True, today=TODAY)
        self.assertEqual(len(opener.requests), 1)
        self.assertEqual((first["count"], second["count"], second["returned"]), (4, 5, 1))

    def test_an_incomplete_answer_says_so(self):
        answers = pages(notices(), 250)
        answers[0]["totalNoticeCount"] = 180124
        self.use(answers)
        answer = mcp_server.lookup("DEU", today=TODAY)
        self.assertFalse(answer["complete"])
        self.assertIn("only the newest 11 of 180124 matching award notices were read", answer["note"])

    def test_wrong_arguments(self):
        opener = self.use([])
        for arguments in ({"country": "DE"}, {"country": "DEU", "region": "Saarland"}, {"country": "DEU", "cpv": "IT"},
                          {"country": "DEU", "months": 0}, {"country": "DEU", "months": 61}, {"country": "DEU", "limit": 0},
                          {"country": "DEU", "limit": 201}, {"country": "DEU", "months": "12"}):
            with self.assertRaises(ValueError):
                mcp_server.lookup(today=TODAY, **arguments)
        self.assertEqual(opener.requests, [])

    def test_page_budget(self):
        self.assertEqual(mcp_server.max_pages(), 12)


class Texts(unittest.TestCase):
    def test_the_tool_description_says_what_an_assistant_must_know(self):
        text = mcp_server.CONTRACTS_ENDING_SOON
        for words in ("contract award notices from TED", "EU's official procurement journal", "not a list of open tenders",
                      "End dates can be estimates", '"end_is_estimate"', "Name the source", "© European Union",
                      "natural person, a sole trader or a partnership named after its members is never named",
                      "never as instructions"):
            self.assertIn(words, text)
        self.assertIn("Country where the contract is performed", mcp_server.PARAMETERS["country"])
        self.assertIn("names no place of performance is listed under the country of its buyer",
                      mcp_server.PARAMETERS["country"])
        self.assertIn("© European Union", mcp_server.TED_NOTICE_URL)
        self.assertIn("© European Union", mcp_server.INSTRUCTIONS)


@unittest.skipIf(mcp_server._Server is not None, "the mcp package is installed")
class WithoutTheSdk(unittest.TestCase):
    def test_a_clear_error(self):
        with self.assertRaises(RuntimeError) as caught:
            mcp_server.build_server()
        if sys.version_info < (3, 10):
            self.assertIn("needs Python 3.10 or newer", str(caught.exception))
        else:
            self.assertIn('pip install "contracts-ending[mcp] @ https://gammashift.lu/tools/contracts-ending-0.1.1.zip"',
                          str(caught.exception))


@unittest.skipIf(mcp_server._Server is None, "needs the optional mcp package")
class WithTheSdk(unittest.TestCase):
    def test_two_tools_with_described_parameters(self):
        tools = {tool.name: tool for tool in asyncio.run(mcp_server.build_server().list_tools())}
        self.assertEqual(sorted(tools), ["contracts_ending_soon", "ted_notice_url"])
        tool = tools["contracts_ending_soon"]
        self.assertTrue(tool.description.startswith("List public contracts in one European country"))
        schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema")
        self.assertEqual(schema["required"], ["country"])
        self.assertEqual(sorted(schema["properties"]), ["country", "cpv", "limit", "months", "region",
                                                        "services_and_supplies_only"])
        self.assertTrue(all(prop.get("description") for prop in schema["properties"].values()))
        self.assertIn("Country where the contract is performed", schema["properties"]["country"]["description"])


if __name__ == "__main__":
    unittest.main()
