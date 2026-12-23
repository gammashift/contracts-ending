"""Talking to the API: the query, the pace, the pages, the retries. Nothing here touches the network."""
import logging
import unittest
import urllib.error

from contracts_ending import TedClient, TedError, build_query, find_contracts
from contracts_ending.ted import API_URL, FIELDS, MIN_INTERVAL, PAGE_SIZE

from .support import TODAY, http_error, load_answer, notices, offline_client, pages

logging.getLogger("contracts_ending").addHandler(logging.NullHandler())
logging.getLogger("contracts_ending").propagate = False


COUNTRY_DEU = "(place-of-performance IN (DEU) OR (buyer-country = DEU AND place-of-performance IN (00 anyw anyw-eea)))"


class Query(unittest.TestCase):
    def test_country_only(self):
        self.assertEqual(build_query("DEU"),
                         "form-type = result AND (place-of-performance IN (DEU) OR (buyer-country = DEU AND "
                         "place-of-performance IN (00 anyw anyw-eea))) AND publication-date >= 20240101 "
                         "SORT BY publication-number DESC")

    def test_what_country_means(self):
        # performed in the country, or bought by a buyer of that country in a notice that names no place
        self.assertIn("(place-of-performance IN (LUX) OR (buyer-country = LUX AND place-of-performance IN "
                      "(00 anyw anyw-eea))) AND publication-date", build_query("lux"))
        for query in (build_query("FRA"), build_query("FRA", "FRF3", "72")):
            self.assertEqual(query.count("buyer-country = FRA"), 1)
            self.assertNotIn("buyer-country = FRA AND place-of-performance IN (FRF3", query)

    def test_region_and_cpv(self):
        self.assertEqual(build_query("deu", "dec", "72, 48", "2025-06-01"),
                         "form-type = result AND %s AND place-of-performance IN (DEC) AND "
                         "classification-cpv IN (72* 48*) AND publication-date >= 20250601 SORT BY publication-number DESC"
                         % COUNTRY_DEU)
        # the country and the regions are two conditions, and a notice must meet both
        self.assertIn("anyw-eea))) AND place-of-performance IN (DEC DEB) AND publication-date", build_query("DEU", "DEC,DEB"))
        self.assertIn("anyw-eea))) AND place-of-performance IN (FRF3 BE3) AND publication-date",
                      build_query("FRA", ["frf3", "BE3"]))
        self.assertIn("classification-cpv IN (9091* 72000000 48*)", build_query("DEU", cpv=["9091", "72000000-5", "48"]))

    def test_two_letter_country_codes_get_a_hint(self):
        with self.assertRaises(ValueError) as caught:
            build_query("DE")
        self.assertIn('Did you mean "DEU"?', str(caught.exception))

    def test_nothing_else_gets_into_the_query(self):
        for country in ("", "D", "GERMANY", "DEU OR FRA", "DEU FRA", "DEU) OR (buyer-country = FRA", "DEU)", "D*U", None):
            with self.assertRaises(ValueError):
                build_query(country)
        for region in ("D", "DEC) OR (place-of-performance = FR", "DEC DEB", "DE-C", "DEC*"):
            with self.assertRaises(ValueError):
                build_query("DEU", region)
        for cpv in ("7", "IT", "72*", "72 OR 1=1", "123456789", "72;48"):
            with self.assertRaises(ValueError):
                build_query("DEU", cpv=cpv)
        for since in ("yesterday", "2024", "01.01.2024", "2024-13-01"):
            with self.assertRaises(ValueError):
                build_query("DEU", since=since)


class Requests(unittest.TestCase):
    def test_what_is_sent(self):
        client, opener, _ = offline_client([load_answer()])
        answer = client.search("form-type = result")
        self.assertEqual(len(answer["notices"]), 11)
        sent = opener.requests[0]
        self.assertEqual(sent["url"], API_URL)
        self.assertEqual(sent["url"], "https://api.ted.europa.eu/v3/notices/search")
        self.assertEqual(sent["method"], "POST")
        self.assertEqual(sent["headers"]["User-agent"], "contracts-ending/0.1 (+https://gammashift.lu/tools/)")
        self.assertEqual(sent["headers"]["Content-type"], "application/json")
        self.assertEqual(sent["body"], {"query": "form-type = result", "fields": FIELDS, "limit": 250,
                                        "paginationMode": "ITERATION"})
        self.assertLessEqual(len(FIELDS) * PAGE_SIZE, 10000)   # the API's limit of fields per page

    def test_at_least_two_and_a_half_seconds_between_requests(self):
        client, opener, fake_time = offline_client(pages(notices(), 4))
        client.fetch("q", page_size=4)
        self.assertEqual(len(opener.requests), 3)
        self.assertEqual(fake_time.sleeps, [2.5, 2.5])

    def test_time_already_spent_counts(self):
        client, _, fake_time = offline_client([load_answer(), load_answer(), load_answer()])
        client.search("q")
        fake_time.now += 1.0   # the caller was busy for a second
        client.search("q")
        fake_time.now += 60.0
        client.search("q")
        self.assertEqual(fake_time.sleeps, [1.5])

    def test_the_pause_cannot_be_shortened(self):
        self.assertEqual(MIN_INTERVAL, 2.5)
        self.assertEqual(TedClient(min_interval=0).min_interval, 2.5)
        self.assertEqual(TedClient(min_interval=10).min_interval, 10)


class Pages(unittest.TestCase):
    def test_all_pages_are_read(self):
        client, opener, _ = offline_client(pages(notices(), 4))
        found, total, complete = client.fetch("q", page_size=4)
        self.assertEqual([n["publication-number"] for n in found], [n["publication-number"] for n in notices()])
        self.assertEqual((total, complete), (11, True))
        self.assertEqual([r["body"].get("iterationNextToken") for r in opener.requests], [None, "page-2", "page-3"])
        self.assertEqual({r["body"]["limit"] for r in opener.requests}, {4})

    def test_the_page_limit_stops_the_run(self):
        client, opener, _ = offline_client(pages(notices(), 4))
        found, total, complete = client.fetch("q", max_pages=2, page_size=4)
        self.assertEqual((len(found), total, complete), (8, 11, False))
        self.assertEqual(len(opener.requests), 2)

    def test_a_full_last_page_is_not_followed_by_an_empty_request(self):
        client, opener, _ = offline_client(pages(notices()[:8], 4))
        found, total, complete = client.fetch("q", page_size=4)
        self.assertEqual((len(found), total, complete, len(opener.requests)), (8, 8, True, 2))

    def test_no_notice_twice(self):
        answers = pages(notices()[:4] + notices()[:4], 4)   # the second page repeats the first
        answers.append({"notices": [], "totalNoticeCount": 8, "iterationNextToken": None, "timedOut": False})
        client, _, _ = offline_client(answers)
        found, total, complete = client.fetch("q", page_size=4)
        self.assertEqual((len(found), total, complete), (4, 8, False))

    def test_nothing_found(self):
        client, _, _ = offline_client([{"notices": [], "totalNoticeCount": 0, "iterationNextToken": None, "timedOut": False}])
        self.assertEqual(client.fetch("q"), ([], 0, True))


class Retries(unittest.TestCase):
    def test_429_is_tried_again_after_a_long_pause(self):
        client, opener, fake_time = offline_client([http_error(429), load_answer()])
        self.assertEqual(len(client.search("q")["notices"]), 11)
        self.assertEqual(len(opener.requests), 2)
        self.assertEqual(fake_time.sleeps, [30.0])

    def test_retry_after_is_respected(self):
        client, _, fake_time = offline_client([http_error(429, headers={"Retry-After": "120"}), load_answer()])
        client.search("q")
        self.assertEqual(fake_time.sleeps, [120.0])

    def test_server_errors_back_off(self):
        client, opener, fake_time = offline_client([http_error(503), http_error(502), http_error(500), load_answer()])
        client.search("q")
        self.assertEqual(len(opener.requests), 4)
        self.assertEqual(fake_time.sleeps, [5.0, 10.0, 20.0])

    def test_network_errors_and_broken_answers_are_tried_again(self):
        client, opener, _ = offline_client([urllib.error.URLError("no route"), TimeoutError("timed out"), b"<html>",
                                            {"notices": [], "timedOut": True}, load_answer()])
        self.assertEqual(len(client.search("q")["notices"]), 11)
        self.assertEqual(len(opener.requests), 5)

    def test_giving_up(self):
        client, opener, fake_time = offline_client([http_error(503)] * 3, max_retries=2)
        with self.assertRaises(TedError) as caught:
            client.search("q")
        self.assertIn("after 3 tries", str(caught.exception))
        self.assertIn("HTTP 503", str(caught.exception))
        self.assertEqual(len(opener.requests), 3)
        self.assertEqual(fake_time.sleeps, [5.0, 10.0])

    def test_a_refused_query_is_not_tried_again(self):
        body = b'{"message":"Value \'XXX\' is not supported for search field \'place-of-performance\' in expert search"}'
        client, opener, fake_time = offline_client([http_error(400, body), load_answer()])
        with self.assertRaises(TedError) as caught:
            client.search("q")
        self.assertEqual(str(caught.exception), "TED rejected the query: Value 'XXX' is not supported for search field "
                                                "'place-of-performance' in expert search")
        self.assertEqual((len(opener.requests), fake_time.sleeps), (1, []))

    def test_other_client_errors_stop_at_once(self):
        client, opener, _ = offline_client([http_error(403), load_answer()])
        with self.assertRaises(TedError) as caught:
            client.search("q")
        self.assertIn("HTTP 403", str(caught.exception))
        self.assertEqual(len(opener.requests), 1)


class FindContracts(unittest.TestCase):
    def test_from_request_to_list(self):
        client, opener, _ = offline_client([load_answer()])
        result = find_contracts("DEU", region="DEC", months=12, today=TODAY, client=client)
        self.assertEqual(opener.requests[0]["body"]["query"],
                         "form-type = result AND %s AND place-of-performance IN (DEC) AND "
                         "publication-date >= 20240101 SORT BY publication-number DESC" % COUNTRY_DEU)
        self.assertEqual(result.query, opener.requests[0]["body"]["query"])
        self.assertEqual([row["publication_number"] for row in result.contracts],
                         ["796747-2025", "867362-2026", "888995-2026", "290689-2026"])
        self.assertEqual((result.today, result.until), ("2026-12-23", "2027-12-23"))
        self.assertEqual((result.notices_matching, result.notices_read, result.notices_with_end), (11, 11, 9))
        self.assertTrue(result.complete)
        self.assertEqual(result.oldest_read, "2024-04-09")
        self.assertIn("European Union", result.source)

    def test_incomplete_when_not_every_notice_was_read(self):
        answers = pages(notices(), 250)
        answers[0]["totalNoticeCount"] = 5000
        client, _, _ = offline_client(answers)
        result = find_contracts("DEU", today=TODAY, client=client, max_pages=1)
        self.assertFalse(result.complete)
        self.assertEqual((result.notices_matching, result.notices_read), (5000, 11))

    def test_wrong_values_never_reach_the_network(self):
        client, opener, _ = offline_client([])
        for arguments in ({"country": "DE"}, {"country": "DEU", "region": "Saarland"}, {"country": "DEU", "cpv": "IT"},
                          {"country": "DEU", "months": 0}, {"country": "DEU", "max_pages": 0}):
            with self.assertRaises(ValueError):
                find_contracts(today=TODAY, client=client, **arguments)
        self.assertEqual(opener.requests, [])


if __name__ == "__main__":
    unittest.main()
