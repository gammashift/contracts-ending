"""Which contracts end soon: the months filter, short jobs, duplicates, the order."""
import datetime
import unittest

from contracts_ending import ending_soon, parse_notice
from contracts_ending.ted import COLUMNS, add_months

from .support import TODAY, notice, notices


def parsed():
    return [parse_notice(item) for item in notices()]


def numbers(rows):
    return [row["publication_number"] for row in rows]


def contract(number="1-2026", end="2027-06-30", **changes):
    """A made-up parsed notice."""
    row = {"publication_number": number, "publication_date": "2026-01-05", "url": None, "buyer": "Stadt Beispiel",
           "buyer_country": "DEU", "buyer_city": "Beispiel", "subject": "Reinigung der Schulen", "subject_language": "deu",
           "contract_type": "services", "cpv": "90911200", "place_of_performance": ["DEC01"], "contractors": [],
           "contractors_not_named": 0, "value": None, "currency": None, "start": "2025-07-01", "start_is_estimate": False,
           "end": end, "end_dates": [end], "end_is_estimate": False, "renewals": 0, "framework_agreement": False, "lots": 1}
    row.update(changes)
    return row


class MonthsFilter(unittest.TestCase):
    def test_twelve_months_from_the_saved_answer(self):
        rows = ending_soon(parsed(), months=12, today=TODAY)
        self.assertEqual(numbers(rows), ["796747-2025", "867362-2026", "888995-2026", "290689-2026"])
        self.assertEqual([row["end"] for row in rows], ["2027-06-30", "2027-09-13", "2027-09-19", "2027-09-30"])
        self.assertEqual([row["days_left"] for row in rows], [189, 264, 270, 281])
        self.assertEqual(list(rows[0]), COLUMNS)

    def test_fewer_and_more_months(self):
        self.assertEqual(numbers(ending_soon(parsed(), months=3, today=TODAY)), [])
        self.assertEqual(numbers(ending_soon(parsed(), months=7, today=TODAY)), ["796747-2025"])
        self.assertEqual(numbers(ending_soon(parsed(), months=9, today=TODAY)), ["796747-2025", "867362-2026", "888995-2026"])
        self.assertEqual(numbers(ending_soon(parsed(), months=28, today=TODAY)),
                         ["796747-2025", "867362-2026", "888995-2026", "290689-2026", "589619-2024", "253613-2025"])

    def test_the_first_and_the_last_day_count(self):
        rows = [contract("1-2026", "2026-12-22"), contract("2-2026", "2026-12-23"), contract("3-2026", "2027-03-23"),
                contract("4-2026", "2027-03-24")]
        self.assertEqual(numbers(ending_soon(rows, months=3, today=TODAY)), ["2-2026", "3-2026"])

    def test_months_are_calendar_months(self):
        self.assertEqual(add_months(datetime.date(2026, 12, 23), 12), datetime.date(2027, 12, 23))
        self.assertEqual(add_months(datetime.date(2026, 12, 23), 1), datetime.date(2027, 1, 23))
        self.assertEqual(add_months(datetime.date(2027, 1, 31), 1), datetime.date(2027, 2, 28))
        self.assertEqual(add_months(datetime.date(2027, 11, 30), 3), datetime.date(2028, 2, 29))
        self.assertEqual(add_months(datetime.date(2028, 2, 29), 12), datetime.date(2029, 2, 28))

    def test_months_must_be_positive(self):
        with self.assertRaises(ValueError):
            ending_soon(parsed(), months=0, today=TODAY)

    def test_contracts_without_an_end_or_already_over_are_not_listed(self):
        everything = numbers(ending_soon(parsed(), months=600, today=TODAY, include_short=True))
        self.assertNotIn("880801-2026", everything)   # neither end date nor duration
        self.assertNotIn("4659-2025", everything)
        self.assertNotIn("208753-2024", everything)   # ended in 2025
        self.assertEqual(len(everything), 7)

    def test_the_next_lot_to_end_decides(self):
        lots = contract(end_dates=["2026-06-30", "2027-03-31", "2028-12-31"])
        rows = ending_soon([lots], months=12, today=TODAY)
        self.assertEqual(rows[0]["end"], "2027-03-31")
        self.assertEqual(rows[0]["end_dates"], ["2026-06-30", "2027-03-31", "2028-12-31"])
        self.assertEqual(ending_soon([contract(end_dates=["2026-06-30", "2028-12-31"])], months=12, today=TODAY), [])


class TypeAndLength(unittest.TestCase):
    def test_services_and_supplies_only(self):
        rows = ending_soon(parsed(), months=12, today=TODAY, services_and_supplies_only=True)
        self.assertEqual(numbers(rows), ["796747-2025", "888995-2026", "290689-2026"])
        self.assertEqual({row["contract_type"] for row in rows}, {"services", "supplies"})

    def test_a_short_one_off_job_is_left_out(self):
        short = parse_notice(notice("831739-2026"))   # works from 2027-05-10 to 2027-10-20: 163 days
        self.assertEqual((short["start"], short["end"], short["framework_agreement"]), ("2027-05-10", "2027-10-20", False))
        self.assertNotIn("831739-2026", numbers(ending_soon(parsed(), months=12, today=TODAY)))
        self.assertEqual(numbers(ending_soon(parsed(), months=12, today=TODAY, include_short=True)),
                         ["796747-2025", "867362-2026", "888995-2026", "290689-2026", "831739-2026"])

    def test_180_days_is_the_limit(self):
        just_short = contract("1-2026", "2027-06-28", start="2026-12-31")   # 179 days
        long_enough = contract("2-2026", "2027-06-29", start="2026-12-31")  # 180 days
        self.assertEqual(numbers(ending_soon([just_short, long_enough], months=12, today=TODAY)), ["2-2026"])

    def test_a_short_framework_agreement_stays(self):
        framework = contract(end="2027-02-28", start="2026-12-01", framework_agreement=True)
        self.assertEqual(len(ending_soon([framework], months=12, today=TODAY)), 1)

    def test_length_is_measured_to_the_last_lot(self):
        lots = contract(start="2026-12-01", end_dates=["2027-02-28", "2027-11-30"])
        rows = ending_soon([lots], months=12, today=TODAY)
        self.assertEqual([row["end"] for row in rows], ["2027-02-28"])


class Duplicates(unittest.TestCase):
    def test_two_notices_of_the_saved_answer_for_one_contract(self):
        older, newer = parse_notice(notice("368252-2024")), parse_notice(notice("589619-2024"))
        self.assertEqual((older["buyer"], older["subject"], older["end"]), (newer["buyer"], newer["subject"], newer["end"]))
        self.assertEqual((older["contractors"], older["value"]), ([], None))
        for order in ([older, newer], [newer, older]):
            rows = ending_soon(order, months=24, today=TODAY)
            self.assertEqual(numbers(rows), ["589619-2024"])   # one line: the later notice
            self.assertEqual(rows[0]["publication_date"], "2024-10-01")
            self.assertEqual(rows[0]["contractors"], ["IBYKUS AG für Informationstechnologie"])
            self.assertEqual((rows[0]["value"], rows[0]["currency"]), (1270040.0, "EUR"))

    def test_contractors_of_all_notices_are_kept(self):
        first = contract("10-2026", contractors=["Alpha GmbH", "Beta AG"], contractors_not_named=0, value=250000.0, currency="EUR")
        second = contract("20-2026", contractors=["Gamma GmbH", "Alpha GmbH"], contractors_not_named=2)
        rows = ending_soon([first, second], months=12, today=TODAY)
        self.assertEqual(numbers(rows), ["20-2026"])
        self.assertEqual(rows[0]["contractors"], ["Gamma GmbH", "Alpha GmbH", "Beta AG"])   # the later notice first
        self.assertEqual(rows[0]["contractors_not_named"], 2)
        self.assertEqual((rows[0]["value"], rows[0]["currency"]), (250000.0, "EUR"))   # taken from the earlier notice

    def test_the_later_notice_keeps_its_own_value(self):
        first = contract("10-2026", value=250000.0, currency="EUR")
        second = contract("20-2026", value=300000.0, currency="EUR")
        self.assertEqual(ending_soon([first, second], months=12, today=TODAY)[0]["value"], 300000.0)

    def test_a_later_year_beats_a_higher_number(self):
        rows = ending_soon([contract("900000-2025"), contract("12-2026")], months=12, today=TODAY)
        self.assertEqual(numbers(rows), ["12-2026"])

    def test_merging_does_not_change_the_parsed_notices(self):
        first, second = contract("10-2026", contractors=["Alpha GmbH"]), contract("20-2026", contractors=["Gamma GmbH"])
        ending_soon([first, second], months=12, today=TODAY)
        self.assertEqual((first["contractors"], second["contractors"]), (["Alpha GmbH"], ["Gamma GmbH"]))

    def test_what_differs_is_not_merged(self):
        base = contract("10-2026")
        self.assertEqual(len(ending_soon([base, contract("20-2026", end="2027-07-31")], months=12, today=TODAY)), 2)
        self.assertEqual(len(ending_soon([base, contract("20-2026", buyer="Stadt Muster")], months=12, today=TODAY)), 2)
        self.assertEqual(len(ending_soon([base, contract("20-2026", subject="Winterdienst")], months=12, today=TODAY)), 2)

    def test_notices_without_a_subject_are_never_merged(self):
        rows = ending_soon([contract("10-2026", subject=""), contract("20-2026", subject="")], months=12, today=TODAY)
        self.assertEqual(len(rows), 2)

    def test_long_subjects_are_compared_by_their_beginning(self):
        start = "Rahmenvereinbarung " + "Lieferung von Material " * 8
        rows = ending_soon([contract("10-2026", subject=start + "Los 1"), contract("20-2026", subject=start + "Los 2")],
                           months=12, today=TODAY)
        self.assertEqual(numbers(rows), ["20-2026"])
        self.assertTrue(rows[0]["subject"].endswith("Los 2"))   # the subject itself is not shortened


class Order(unittest.TestCase):
    def test_soonest_first_then_by_notice(self):
        rows = [contract("30-2026", "2027-05-31", subject="C"), contract("7-2026", "2027-01-31", subject="A"),
                contract("20-2025", "2027-05-31", subject="B"), contract("5-2026", "2027-05-31", subject="D")]
        self.assertEqual(numbers(ending_soon(rows, months=12, today=TODAY)), ["7-2026", "20-2025", "5-2026", "30-2026"])


if __name__ == "__main__":
    unittest.main()
