"""The privacy rule: a contractor name is shown only when it is clearly an organisation.

No real person's name and no real firm is needed to test it: "Firstname Lastname" stands for a person, and the
other names (Mustermann, Beispiel, Exemple, Voorbeeld) are the usual placeholders.
"""
import datetime
import unittest

from contracts_ending import ending_soon, is_organisation, parse_notice
from contracts_ending.output import to_csv, to_json, to_table
from contracts_ending.ted import ORG_NOT, ORG_NOT_UPPER, Result

from .support import TODAY, notice

PERSON = "Firstname Lastname"


def result_of(raw_notices):
    rows = ending_soon([parse_notice(raw) for raw in raw_notices], months=24, today=TODAY)
    return Result(contracts=rows, query="", today=TODAY.isoformat(), until="2028-12-23", notices_matching=len(raw_notices),
                  notices_read=len(raw_notices), notices_with_end=len(rows), complete=True)


class OrganisationRule(unittest.TestCase):
    def test_names_with_a_company_form_are_organisations(self):
        for name in ("Example GmbH", "Example gGmbH", "Example Systems AG", "Example GmbH & Co. KG", "Example mbH",
                     "EXAMPLE SA", "Exemple S.A.", "Exemple SAS", "Exemple SARL", "Exemple S.à r.l.", "Exemple Sàrl",
                     "Voorbeeld B.V.", "Voorbeeld BV", "Voorbeeld NV", "Example Ltd", "Example Limited", "Example Inc",
                     "Example SE", "Example UG (haftungsbeschränkt)", "Beispiel e.V.", "Exemple ASBL",
                     "Voorbeeld VZW", "Beispiel OHG", "Esempio S.r.l.", "Example SRL", "Example PLC", "Example LLC"):
            self.assertTrue(is_organisation(name), name)

    def test_names_of_institutions_are_organisations(self):
        for name in ("Stadtwerke Beispielstadt", "Universität Beispielstadt", "Université de l'Exemple",
                     "Institut für Beispiele", "Hochschule Beispielstadt", "Beispiel Stiftung", "Stichting Voorbeeld",
                     "Verband der Beispiele", "Beispiel Genossenschaft", "Société d'Exemple", "Association Exemple",
                     "Groupe Exemple", "Example Group", "Example Holding", "Banque de l'Exemple", "Example Deutschland",
                     "Example International", "Example Luxembourg"):
            self.assertTrue(is_organisation(name), name)

    def test_names_without_a_company_form_are_not(self):
        for name in (PERSON, "Dr. Firstname Lastname", "Lastname, Firstname", "FIRSTNAME LASTNAME",
                     "Firstname Lastname Malerbetrieb", "Architekturbüro Firstname Lastname",
                     "Firstname Lastname e.K.", "Lastname Elektro", "Ingenieurbüro Lastname", ""):
            self.assertFalse(is_organisation(name), name)

    def test_short_company_forms_must_be_whole_upper_case_words(self):
        self.assertTrue(is_organisation("Example AG"))
        self.assertFalse(is_organisation("Example Ag"))        # not upper case
        self.assertFalse(is_organisation("AGNES Example"))     # AG is part of a longer word
        self.assertFalse(is_organisation("Firstname Sagas"))   # sa and as inside a word
        self.assertTrue(is_organisation("Example-SA"))
        self.assertTrue(is_organisation("SA Exemple"))


class SoleTradersAndPartnerships(unittest.TestCase):
    """The deny list: these legal forms mean the name is, or contains, the name of a natural person."""
    DROPPED = ("Erika Mustermann & Max Mustermann GbR (institut für beispiele)", "Blumenhaus Beispiel e.K. Deutschland",
               "Beispiel International Inh. Erika Mustermann", "EI Jean Exemple France", "Exemple Jean EIRL Luxembourg",
               "Musterbau e. Kfm. Europe", "Institut Beispiel, Inhaberin Erika Mustermann", "Maatschap Voorbeeld Belgium",
               "Voorbeeld eenmanszaak International", "Beispiel eGbR Holding", "Blumenhaus Beispiel e.U. Wien")
    KEPT = ("Beispiel Bau GmbH & Co. KG", "Exemple Services Belgium", "Beispielwerke Deutschland",
            "Stadtwerke Beispielstadt", "Exemple E.U.R.L. France", "GEIE Exemple Europe", "Inhouse Beispiel GmbH",
            # the short forms inside a dotted acronym or a department code are not legal forms
            "Beispielwerke AG, Abteilung I.EI-W 4", "B.E.U.S. Beispiel GmbH", "B.E.K. Beispiel GmbH",
            "E.K.A. Exemple SARL")

    def test_a_sole_trader_or_a_partnership_is_never_an_organisation(self):
        for name in self.DROPPED:
            self.assertFalse(is_organisation(name), name)

    def test_the_deny_list_is_what_drops_them(self):
        # nearly every one of these names also carries a word that would otherwise keep it (Deutschland, institut ...)
        for name in self.DROPPED:
            self.assertTrue(ORG_NOT.search(name) or ORG_NOT_UPPER.search(name), name)

    def test_similar_looking_organisations_are_kept(self):
        for name in self.KEPT:
            self.assertTrue(is_organisation(name), name)
            self.assertFalse(ORG_NOT.search(name) or ORG_NOT_UPPER.search(name), name)

    def test_more_forms(self):
        for name in ("Beispiel GbR", "Beispiel gbr Holding", "Beispiel e.Kfr. GmbH", "Beispiel e. K. Deutschland",
                     "Beispiel e.U. International", "Beispiel Einzelunternehmen Deutschland", "Einzelfirma Beispiel AG",
                     "Exemple Entreprise Individuelle France", "Entrepreneur individuel Exemple SARL",
                     "Esempio ditta individuale S.r.l.", "Impresa Individuale Esempio International",
                     "Inhaber Beispiel GmbH"):
            self.assertFalse(is_organisation(name), name)
        # EI inside a longer word or not in upper case, and E.U.R.L. (a company form): the deny list leaves them alone
        for name in ("EIFFEL Exemple SA", "Exemple MEI SARL", "Beispiel Egbrecht GmbH", "Exemple E.U.R.L. Holding",
                     "Ei Beispiel GmbH"):
            self.assertTrue(is_organisation(name), name)

    def test_a_dropped_name_is_counted_but_not_shown(self):
        raw = notice("796747-2025")
        raw["winner-name"] = {"deu": ["Example GmbH"] + list(self.DROPPED)}
        raw.pop("winner-person", None)
        row = parse_notice(raw)
        self.assertEqual(row["contractors"], ["Example GmbH"])
        self.assertEqual(row["contractors_not_named"], len(self.DROPPED))
        for word in ("Mustermann", "Jean", "Voorbeeld", "Blumenhaus", "Wien"):
            self.assertNotIn(word, repr(row))

    def test_no_output_format_shows_a_dropped_name(self):
        raw = notice("796747-2025")
        raw["winner-name"] = {"deu": list(self.DROPPED)}
        raw.pop("winner-person", None)
        result = result_of([raw])
        self.assertEqual(result.contracts[0]["contractors"], [])
        self.assertEqual(result.contracts[0]["contractors_not_named"], len(self.DROPPED))
        for text in (to_table(result), to_csv(result), to_json(result)):
            for word in ("Mustermann", "Exemple", "Voorbeeld", "Blumenhaus", "Musterbau"):
                self.assertNotIn(word, text)
        self.assertIn("not named", to_table(result))


class NaturalPersons(unittest.TestCase):
    def test_a_company_keeps_its_name(self):
        row = parse_notice(notice("796747-2025"))
        self.assertEqual(row["contractors"], ["PASS System Management AG"])
        self.assertEqual(row["contractors_not_named"], 0)

    def test_the_flag_not_a_natural_person_keeps_the_name(self):
        raw = notice("4659-2025")
        self.assertEqual(raw["winner-person"], [False])
        self.assertEqual(parse_notice(raw)["contractors"], ["Sdui GmbH"])

    def test_a_winner_marked_as_natural_person_is_never_named(self):
        for flag in ([True], ["true"], [False, True]):
            raw = notice("796747-2025")
            raw["winner-name"] = {"deu": [PERSON]}
            raw["winner-person"] = flag
            row = parse_notice(raw)
            self.assertEqual(row["contractors"], [], flag)
            self.assertEqual(row["contractors_not_named"], 1)
            self.assertNotIn("Lastname", repr(row))

    def test_the_flag_hides_every_name_of_the_notice(self):
        # the notice does not say which of its winners is the natural person, so none of them is named,
        # not even one that looks like a company
        raw = notice("796747-2025")
        raw["winner-name"] = {"deu": ["Example GmbH", PERSON, "Example GmbH"]}
        raw["winner-person"] = [True]
        row = parse_notice(raw)
        self.assertEqual(row["contractors"], [])
        self.assertEqual(row["contractors_not_named"], 2)

    def test_without_the_flag_only_organisation_names_are_kept(self):
        raw = notice("796747-2025")
        raw["winner-name"] = {"deu": ["Example GmbH", PERSON, "Dr. Firstname Lastname", "  Example   GmbH "]}
        raw.pop("winner-person", None)
        row = parse_notice(raw)
        self.assertEqual(row["contractors"], ["Example GmbH"])
        self.assertEqual(row["contractors_not_named"], 2)
        self.assertNotIn("Lastname", repr(row))

    def test_the_same_contractor_in_several_lots_is_named_once(self):
        raw = notice("888995-2026")
        self.assertEqual(len(raw["winner-name"]["deu"]), 2)
        row = parse_notice(raw)
        self.assertEqual(row["contractors"], ["momentum. IBOI GmbH u. Co. KG"])
        self.assertEqual(row["contractors_not_named"], 0)

    def test_no_output_format_shows_a_person(self):
        flagged = notice("796747-2025")
        flagged["winner-name"] = {"deu": [PERSON]}
        flagged["winner-person"] = [True]
        unflagged = notice("290689-2026")
        unflagged["winner-name"] = {"deu": [PERSON, "Example GmbH"]}
        duplicate = notice("290689-2026")   # an older notice for the same contract: merged with the one above
        duplicate["publication-number"] = "100-2026"
        duplicate["winner-name"] = {"deu": ["Lastname Elektro"]}
        result = result_of([flagged, unflagged, duplicate])
        self.assertEqual(len(result.contracts), 2)
        self.assertEqual([row["contractors"] for row in result.contracts], [[], ["Example GmbH"]])
        for text in (to_table(result), to_csv(result), to_json(result)):
            self.assertNotIn("Lastname", text)
            self.assertNotIn("Firstname", text)
        self.assertIn("not named", to_table(result))

    def test_today_is_a_fixed_day_in_these_tests(self):
        self.assertEqual(TODAY, datetime.date(2026, 12, 23))


if __name__ == "__main__":
    unittest.main()
