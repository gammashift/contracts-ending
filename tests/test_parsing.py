"""Reading one notice: dates, durations, values, texts."""
import unittest

from contracts_ending import notice_url, parse_notice
from contracts_ending.ted import _day

from .support import notice, notices


def synthetic(**fields):
    """A made-up notice with only the fields a test needs."""
    base = {"publication-number": "1-2026", "publication-date": "2026-03-10+01:00"}
    base.update(fields)
    return base


class Dates(unittest.TestCase):
    def test_day_drops_the_time_zone(self):
        self.assertEqual(_day("2026-11-25+01:00"), "2026-11-25")
        self.assertEqual(_day("2024-06-21Z"), "2024-06-21")
        self.assertEqual(_day("2027-06-30"), "2027-06-30")

    def test_day_rejects_what_is_not_a_date(self):
        for value in (None, "", "2026-11", "not a date!", "2026-13-45+01:00", 20261125, ["2026-11-25"]):
            self.assertIsNone(_day(value), value)

    def test_stated_end_date(self):
        row = parse_notice(notice("796747-2025"))
        self.assertEqual(row["start"], "2025-08-01")
        self.assertFalse(row["start_is_estimate"])
        self.assertEqual(row["end"], "2027-06-30")
        self.assertEqual(row["end_dates"], ["2027-06-30"])
        self.assertFalse(row["end_is_estimate"])

    def test_lots_with_different_end_dates(self):
        row = parse_notice(notice("888995-2026"))
        self.assertEqual(row["lots"], 2)
        self.assertEqual(row["end_dates"], ["2027-09-19", "2028-04-26"])   # soonest first, whatever the order in the notice
        self.assertEqual(row["end"], "2027-09-19")
        self.assertFalse(row["end_is_estimate"])

    def test_neither_end_date_nor_duration(self):
        row = parse_notice(notice("880801-2026"))
        self.assertIsNone(row["end"])
        self.assertEqual(row["end_dates"], [])
        self.assertFalse(row["end_is_estimate"])

    def test_a_stated_end_date_wins_over_a_duration(self):
        row = parse_notice(synthetic(**{
            "contract-duration-start-date-lot": ["2026-04-01+02:00"],
            "contract-duration-end-date-lot": ["2028-03-31+02:00"],
            "contract-duration-period-lot": [{"value": "12", "unit": "MONTH"}]}))
        self.assertEqual(row["end_dates"], ["2028-03-31"])
        self.assertFalse(row["end_is_estimate"])

    def test_impossible_dates_are_dropped(self):
        row = parse_notice(synthetic(**{"contract-duration-end-date-lot": ["1900-01-01+01:00", "2150-12-31+01:00",
                                                                           "2027-12-31+01:00"]}))
        self.assertEqual(row["end_dates"], ["2027-12-31"])


class Durations(unittest.TestCase):
    def estimate(self, **fields):
        fields.setdefault("contract-duration-start-date-lot", ["2026-01-01+01:00"])
        return parse_notice(synthetic(**fields))

    def test_duration_counted_from_the_day_of_conclusion(self):
        # 253613-2025 states no start date: 48 months (48 x 30.44 = 1461 days) from 2025-03-31, when it was concluded
        row = parse_notice(notice("253613-2025"))
        self.assertEqual(row["start"], "2025-03-31")
        self.assertTrue(row["start_is_estimate"])
        self.assertEqual(row["end"], "2029-03-31")
        self.assertTrue(row["end_is_estimate"])

    def test_duration_counted_from_the_stated_start(self):
        # 208753-2024: 15 "MONTHS" (457 days) from 2024-06-03; the unit is only in the combined field
        raw = notice("208753-2024")
        self.assertNotIn("duration-period-unit-lot", raw)
        row = parse_notice(raw)
        self.assertEqual(row["start"], "2024-06-03")
        self.assertFalse(row["start_is_estimate"])
        self.assertEqual(row["end"], "2025-09-03")
        self.assertTrue(row["end_is_estimate"])

    def test_units(self):
        cases = {("10", "DAY"): "2026-01-11", ("6", "WEEK"): "2026-02-12", ("12", "MONTH"): "2027-01-01",
                 ("2", "YEAR"): "2028-01-01", ("3", "YEARS"): "2029-01-01", (18, "month"): "2027-07-03",
                 ("1.5", "YEAR"): "2027-07-03"}
        for (value, unit), end in cases.items():
            row = self.estimate(**{"contract-duration-period-lot": [{"value": value, "unit": unit}]})
            self.assertEqual(row["end_dates"], [end], (value, unit))
            self.assertTrue(row["end_is_estimate"])

    def test_value_and_unit_as_two_lists(self):
        row = self.estimate(**{"duration-period-value-lot": ["24", "36"], "duration-period-unit-lot": ["MONTH", "MONTH"]})
        self.assertEqual(row["end_dates"], ["2028-01-02", "2029-01-01"])   # 24 x 30.44 = 731 days, 36 x 30.44 = 1096 days
        self.assertTrue(row["end_is_estimate"])

    def test_a_value_without_a_unit_gives_no_date(self):
        row = self.estimate(**{"duration-period-value-lot": ["48"]})
        self.assertEqual(row["end_dates"], [])
        self.assertFalse(row["end_is_estimate"])

    def test_durations_that_make_no_sense_are_ignored(self):
        for period in ({"value": "12", "unit": "UNKNOWN"}, {"value": "0", "unit": "MONTH"},
                       {"value": "-3", "unit": "YEAR"}, {"value": "soon", "unit": "MONTH"},
                       {"value": None, "unit": "MONTH"}, {"value": "99999999", "unit": "YEAR"}, "12 MONTH"):
            row = self.estimate(**{"contract-duration-period-lot": [period]})
            self.assertEqual(row["end_dates"], [], period)
            self.assertFalse(row["end_is_estimate"])

    def test_without_start_or_conclusion_the_publication_date_is_used(self):
        row = parse_notice(synthetic(**{"contract-duration-period-lot": [{"value": "1", "unit": "YEAR"}]}))
        self.assertEqual(row["start"], "2026-03-10")
        self.assertTrue(row["start_is_estimate"])
        self.assertEqual(row["end"], "2027-03-10")


class Fields(unittest.TestCase):
    def test_every_field_of_a_real_notice(self):
        row = parse_notice(notice("290689-2026"))
        self.assertEqual(row, {
            "publication_number": "290689-2026",
            "publication_date": "2026-04-28",
            "url": "https://ted.europa.eu/en/notice/-/detail/290689-2026",
            "buyer": "Universität des Saarlandes - Dezernat Zentrale Beschaffung und Dienste",
            "buyer_country": "DEU",
            "buyer_city": "Saarbrücken",
            "subject": "Rahmenvertrag für mechatronische Schließzylinder",
            "subject_language": "deu",
            "contract_type": "supplies",
            "cpv": "42961100",
            "place_of_performance": ["DEC01", "DEC05"],   # the country code DEU is not a region
            "contractors": ["DoS-Com Kommunikationstechnik GmbH"],
            "contractors_not_named": 0,
            "value": None,
            "currency": None,
            "start": "2026-10-01",
            "start_is_estimate": False,
            "end": "2027-09-30",
            "end_dates": ["2027-09-30"],
            "end_is_estimate": False,
            "renewals": 1,
            "framework_agreement": True,
            "lots": 1,
        })

    def test_value_and_currency(self):
        row = parse_notice(notice("589619-2024"))
        self.assertEqual((row["value"], row["currency"]), (1270040.0, "EUR"))

    def test_filler_values_are_left_out(self):
        self.assertEqual(notice("796747-2025")["total-value"], 0.01)
        row = parse_notice(notice("796747-2025"))
        self.assertEqual((row["value"], row["currency"]), (None, None))
        for value in (0, 0.01, 1, -1, 999.99, "250000", None, True):
            row = parse_notice(synthetic(**{"total-value": value, "total-value-cur": ["EUR"]}))
            self.assertEqual((row["value"], row["currency"]), (None, None), value)
        row = parse_notice(synthetic(**{"total-value": 1000, "total-value-cur": ["SEK"]}))
        self.assertEqual((row["value"], row["currency"]), (1000.0, "SEK"))

    def test_renewals_and_framework_agreement(self):
        row = parse_notice(notice("796747-2025"))
        self.assertEqual(row["renewals"], 2)
        self.assertTrue(row["framework_agreement"])
        row = parse_notice(notice("867362-2026"))
        self.assertEqual(row["renewals"], 0)
        self.assertFalse(row["framework_agreement"])
        row = parse_notice(synthetic(**{"renewal-maximum-lot": ["1", "x", "3"], "framework-agreement-lot": ["none", "fa-mix"]}))
        self.assertEqual(row["renewals"], 3)
        self.assertTrue(row["framework_agreement"])

    def test_text_in_several_languages(self):
        row = parse_notice(synthetic(**{"title-proc": {"pol": "Usługi sprzątania", "eng": "Cleaning services"}}))
        self.assertEqual((row["subject"], row["subject_language"]), ("Cleaning services", "eng"))
        row = parse_notice(synthetic(**{"title-proc": {"pol": "Usługi sprzątania"}}))
        self.assertEqual((row["subject"], row["subject_language"]), ("Usługi sprzątania", "pol"))

    def test_text_becomes_one_clean_line(self):
        row = parse_notice(synthetic(**{"title-proc": {"deu": "  Reinigung\r\n der\tSchulen \x1b[31m und \x00 Hallen "},
                                        "buyer-city": {"mul": ["Metz Cedex 1"]}}))
        self.assertEqual(row["subject"], "Reinigung der Schulen [31m und Hallen")
        self.assertEqual(row["buyer_city"], "Metz")

    def test_a_notice_with_almost_nothing_in_it(self):
        row = parse_notice({"publication-number": "5-2024"})
        self.assertEqual(row["publication_number"], "5-2024")
        self.assertEqual((row["buyer"], row["subject"], row["contractors"], row["end_dates"]), ("", "", [], []))
        self.assertIsNone(row["start"])

    def test_every_notice_of_the_saved_answer_parses(self):
        rows = [parse_notice(item) for item in notices()]
        self.assertEqual(len(rows), 11)
        self.assertEqual(sum(1 for row in rows if row["end_dates"]), 9)


class NoticeUrl(unittest.TestCase):
    def test_url(self):
        self.assertEqual(notice_url("796747-2025"), "https://ted.europa.eu/en/notice/-/detail/796747-2025")
        self.assertEqual(notice_url(" 796747-2025 ", "FR"), "https://ted.europa.eu/fr/notice/-/detail/796747-2025")

    def test_wrong_number_or_language(self):
        for number in ("", "796747", "2025-796747-1", "796747/2025", "796747-2025?x=1", None):
            with self.assertRaises(ValueError):
                notice_url(number)
        with self.assertRaises(ValueError):
            notice_url("796747-2025", "xx")


if __name__ == "__main__":
    unittest.main()
