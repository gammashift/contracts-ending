# contracts-ending

`contracts-ending` finds public contracts in the EU that are about to end, and that the buyer may therefore put out to tender again. It reads the contract award notices in [TED](https://ted.europa.eu), the EU's procurement journal, through TED's public search API (no key, no login), and works out when each contract ends.

It is a command-line tool, a small Python library and an MCP server for AI assistants. The core uses the Python standard library only and runs on Python 3.9 or newer.

## Install

```
pip install https://gammashift.lu/tools/contracts-ending-0.1.2.zip
```

The package is distributed as a zip file from <https://gammashift.lu/tools/>; the source is at <https://github.com/gammashift/contracts-ending>. This installs the command `contracts-ending` and the Python package `contracts_ending`; `python -m contracts_ending` does the same as the command. Nothing else is installed with it.

Every version is a tag in the repository (this one is `v0.1.2`; what changed is listed under [Changes](#changes)). The same zip file is attached to the [release](https://github.com/gammashift/contracts-ending/releases/tag/v0.1.2), and the release notes give its SHA-256, so you can check the file before you install it:

```
curl -LO https://gammashift.lu/tools/contracts-ending-0.1.2.zip
shasum -a 256 contracts-ending-0.1.2.zip    # compare with the value in the release notes
pip install ./contracts-ending-0.1.2.zip
```

Or install from the tag itself: `pip install "git+https://github.com/gammashift/contracts-ending@v0.1.2"`.

## Command line

IT services and software (CPV 72 and 48) performed in Saarland (NUTS code DEC), ending within the next 12 months. Run on 23 December 2026; `--limit 6` shows the first six lines:

```
$ contracts-ending --country DEU --region DEC --cpv 72,48 --limit 6
TED: page 1, 131 of 131 notices read.
Ends         Buyer                       Subject                                   Contractor                  Value           Notice
-----------  --------------------------  ----------------------------------------  --------------------------  --------------  -----------
2026-12-31   Ministerium für Wirtschaf…  Verlängerung Wartungsverträge des beste…  Stella Systemhaus GmbH                   -  330855-2025
~2027-01-17  Universität des Saarlande…  Implementierung einer KI-Software zur U…  -                                        -  30778-2025
~2027-02-10  Universität des Saarlande…  Data-Center-Firewall (NGFW)               avency GmbH                              -  557715-2026
~2027-02-13  Fraunhofer-Gesellschaft,…   Bestückungsautomat mit Dispens-Funktion…  Essemtec AG                              -  567463-2026
2027-02-28   Das Saarland, vertr. d.d.…  Betrieb des bereits bestehenden zentral…  Bechtle GmbH                             -  342929-2025
~2027-04-12  Das Saarland - IT-Dienstl…  Website Saarland.de                       Materna Information & Com…   1,500,000 EUR  288029-2025

22 contracts end between 2026-12-23 and 2027-12-23 (first 6 shown).
Read: 131 of 131 matching award notices; 102 of them state an end date or a duration.
~ = end date estimated from the stated duration.
Source: TED (Tenders Electronic Daily, https://ted.europa.eu), © European Union.
```

The progress line goes to standard error, the list to standard output. In the table, long texts are cut; `~` marks an estimated end date; `+2` after a contractor means two more contractors; `not named` means the notice names a contractor that is not shown (see [Privacy](#privacy)); `-` means the notice gives none.

The same list as CSV, for a spreadsheet (`--quiet` switches the progress lines off):

```
$ contracts-ending --country DEU --region DEC --cpv 72,48 --format csv --limit 2 --quiet
end,end_is_estimate,days_left,buyer,buyer_city,buyer_country,subject,subject_language,contract_type,cpv,place_of_performance,contractors,contractors_not_named,value,currency,start,start_is_estimate,end_dates,renewals,framework_agreement,lots,publication_number,publication_date,url
2026-12-31,false,8,"Ministerium für Wirtschaft, Innovation, Digitales und Energie",Saarbrücken,DEU,Verlängerung Wartungsverträge des bestehenden FMI-Systems,deu,services,72267000,DEC01,Stella Systemhaus GmbH,0,,,2026-01-01,false,2026-12-31,0,false,1,330855-2025,2025-05-22,https://ted.europa.eu/en/notice/-/detail/330855-2025
2027-01-17,true,25,Universität des Saarlandes - Dezernat Zentrale Beschaffung und Dienste,Saarbrücken,DEU,Implementierung einer KI-Software zur Unterstützung von (IT-)Serviceleistungen,deu,services,72200000,DEC01,,0,,,2025-01-16,true,2027-01-17,0,false,1,30778-2025,2025-01-16,https://ted.europa.eu/en/notice/-/detail/30778-2025
```

And as JSON, for a program:

```
$ contracts-ending --country DEU --region DEC --cpv 72,48 --format json --limit 1 --quiet
{
  "source": "TED (Tenders Electronic Daily, https://ted.europa.eu), © European Union",
  "generated": "2026-12-23",
  "until": "2027-12-23",
  "query": "form-type = result AND (place-of-performance IN (DEU) OR (buyer-country = DEU AND place-of-performance IN (00 anyw anyw-eea))) AND place-of-performance IN (DEC) AND classification-cpv IN (72* 48*) AND publication-date >= 20240101 SORT BY publication-number DESC",
  "notices_matching": 131,
  "notices_read": 131,
  "notices_with_end": 102,
  "complete": true,
  "count": 1,
  "contracts": [
    {
      "end": "2026-12-31",
      "end_is_estimate": false,
      "days_left": 8,
      "buyer": "Ministerium für Wirtschaft, Innovation, Digitales und Energie",
      "buyer_city": "Saarbrücken",
      "buyer_country": "DEU",
      "subject": "Verlängerung Wartungsverträge des bestehenden FMI-Systems",
      "subject_language": "deu",
      "contract_type": "services",
      "cpv": "72267000",
      "place_of_performance": [
        "DEC01"
      ],
      "contractors": [
        "Stella Systemhaus GmbH"
      ],
      "contractors_not_named": 0,
      "value": null,
      "currency": null,
      "start": "2026-01-01",
      "start_is_estimate": false,
      "end_dates": [
        "2026-12-31"
      ],
      "renewals": 0,
      "framework_agreement": false,
      "lots": 1,
      "publication_number": "330855-2025",
      "publication_date": "2025-05-22",
      "url": "https://ted.europa.eu/en/notice/-/detail/330855-2025"
    }
  ]
}
```

### Options

| Option | Meaning |
| --- | --- |
| `--country CODE` | Country where the contract is performed, as the three-letter code TED uses (ISO 3166-1 alpha-3): `DEU`, `FRA`, `BEL`, `NLD`, `LUX` ... A notice that names no place of performance is listed under the country of its buyer. Required. |
| `--region NUTS` | Only contracts performed in this region of the country, as a [NUTS](https://ec.europa.eu/eurostat/web/nuts) code: `DEC` is Saarland, `FRF3` Lorraine, `BE3` Wallonia. Several codes can be given, separated by commas. |
| `--cpv PREFIXES` | Only contracts for these goods or services, as the first digits of their [CPV](https://ted.europa.eu/en/simap/cpv) codes, separated by commas: `72,48` is IT services and software packages. |
| `--months N` | How far ahead to look, from today. Default: 12. |
| `--format table\|csv\|json` | How the list is written. Default: `table`. |
| `--max-pages N` | Stop after N requests to TED (250 notices each, newest first). Default: 40, that is 10,000 notices. |
| `--services-and-supplies-only` | Leave out construction works. |
| `--include-short` | Also list contracts shorter than 180 days that are not framework agreements. |
| `--since DATE` | Read the award notices published since this day. Default: 2024-01-01. |
| `--limit N` | Write only the first N contracts. |
| `--quiet` | Do not report progress. |

`contracts-ending --help` explains the same in more words. The exit status is 0 when the list was made, even if it is empty, and 1 on any error (a wrong option, no connection, a request TED refuses).

### When there is more than the page limit allows

A large country without a region or CPV filter has far more award notices than 40 requests can read. The tool then reads the newest ones, says so, and exits with status 0. This is what it looks like, here provoked on purpose with `--max-pages 2`:

```
$ contracts-ending --country FRA --max-pages 2 --limit 3
TED: page 1, 250 of 98334 notices read.
TED: page 2, 500 of 98334 notices read.
Warning: the list is incomplete. Only the newest 500 of 98,334 matching award notices were read (back to 2026-12-21).
Narrow the search with --region or --cpv, or raise --max-pages.
Ends         Buyer                       Subject                                   Contractor                  Value           Notice
-----------  --------------------------  ----------------------------------------  --------------------------  --------------  -----------
~2027-01-15  Ville de Fontenay-aux-Ros…  Fourniture de carburant et services ass…  not named                      300,000 EUR  894247-2026
~2027-03-12  Communauté d'Agglomératio…  Location de courte durée de véhicules t…  Expert Location Services…    3,720,000 EUR  897744-2026
~2027-03-24  CNRS Délégation Régionale…  Acquisition de deux stations de mesures…  not named                      110,120 EUR  893171-2026

76 contracts end between 2026-12-23 and 2027-12-23 (first 3 shown).
Read: 500 of 98,334 matching award notices; 384 of them state an end date or a duration.
~ = end date estimated from the stated duration.
Source: TED (Tenders Electronic Daily, https://ted.europa.eu), © European Union.
```

In JSON, `"complete": false` says the same. For orientation, on 23 December 2026 the award notices published since 2024 numbered about 180,000 for Germany, 98,000 for France, 2,300 for Luxembourg, and 5,100 for IT services and software in France.

## Python

```python
from contracts_ending import find_contracts

result = find_contracts("LUX", cpv="72,48", months=12)
print(len(result.contracts), "contracts,", "complete" if result.complete else "incomplete")
for contract in result.contracts[:3]:
    print(contract["end"], contract["buyer"], "|", contract["subject"][:60])
```

Output on 23 December 2026:

```
5 contracts, complete
2027-05-23 Agence eSanté G.I.E. | Marché public de services relatif à l'accompagnement à la ré
2027-07-11 European High-Performance Computing Joint Undertaking | Acquisition, Delivery, Installation and Hardware and Softwar
2027-07-18 European Commission, DG DIGIT - Digital Services | DIGIT-TM II Lot 2 and 3 Ceiling increase
```

`find_contracts()` takes the same choices as the command line (`region`, `cpv`, `months`, `services_and_supplies_only`, `include_short`, `since`, `max_pages`) and returns a `Result`: the list `contracts` (plain dicts with the keys shown in the JSON above), plus `complete`, `notices_matching`, `notices_read`, `notices_with_end`, `query` and `source`. It raises `ValueError` for a value that cannot be right and `TedError` when TED cannot be read. The steps are also available one by one: `TedClient().fetch(query)`, `parse_notice(notice)` and `ending_soon(parsed, months=12)`.

## MCP server for AI assistants

The package contains a [Model Context Protocol](https://modelcontextprotocol.io) server, so that an AI assistant can look these contracts up itself. It runs locally over stdio, is built with the official `mcp` Python SDK, and is an optional extra that needs Python 3.10 or newer:

```
pip install "contracts-ending[mcp] @ https://gammashift.lu/tools/contracts-ending-0.1.2.zip"
```

It offers two tools:

| Tool | What it does |
| --- | --- |
| `contracts_ending_soon` | Contracts ending soon for a `country`, with optional `region`, `cpv`, `months` (default 12), `limit` (default 25) and `services_and_supplies_only`. The answer has the same fields as the JSON above. |
| `ted_notice_url` | The address of a notice on the TED website, from its `publication_number`. |

The tool descriptions tell the assistant what the data is, that end dates can be estimates, that the list has gaps, and that the source must be named. One question reads at most 3,000 award notices (12 requests, which takes up to about 40 seconds); if that is not all of them, the answer says so. Answers are kept for an hour, so a follow-up question on the same country, region and CPV codes does not ask TED again. The limit can be changed with the environment variable `CONTRACTS_ENDING_MAX_PAGES`.

**Claude Desktop.** Open Settings, Developer, Edit Config, and add the server to `claude_desktop_config.json`. With [uv](https://docs.astral.sh/uv/) installed, nothing has to be installed beforehand:

```json
{
  "mcpServers": {
    "contracts-ending": {
      "command": "uvx",
      "args": [
        "--from",
        "contracts-ending[mcp] @ https://gammashift.lu/tools/contracts-ending-0.1.2.zip",
        "contracts-ending-mcp"
      ]
    }
  }
}
```

Then quit Claude Desktop completely and start it again. If it does not find `uvx`, write the full path instead (the output of `which uvx`). Without uv, install the package with the `pip` line above and give the full path of the installed `contracts-ending-mcp` command as `"command"`, with `"args": []`.

**Claude Code.**

```
claude mcp add contracts-ending -- uvx --from "contracts-ending[mcp] @ https://gammashift.lu/tools/contracts-ending-0.1.2.zip" contracts-ending-mcp
```

After that you can ask, for example: "Which IT contracts in Saarland end in the next six months, and who holds them?"

The server was tested with version 2.4.1 of the `mcp` SDK on Python 3.12 and with versions 2.3.0 and 1.30.0 on Python 3.10.

## n8n workflow

The folder `n8n/` holds the same logic as a workflow for [n8n](https://n8n.io), for those who prefer an automation tool to a command line. Once a week it asks TED for the award notices of a country or region, works out when each contract ends, and produces the list of contracts ending soon together with an HTML summary that you can send by e-mail. It contains no credentials and needs no code. [n8n/README.md](n8n/README.md) explains how to import it and how to set it up; it was tested on n8n 3.7.5.

## How an end date is worked out

1. If the notice states an end date for its lots, that date is used. `end_is_estimate` is `false`.
2. If it states no end date but a duration ("48 months"), the end is the start plus the duration. The start is the start date the notice states; if it states none, the day the contract was concluded; if that is missing too, the day the notice was published (`start_is_estimate` is then `true`). A month counts as 30.44 days and a year as 365.25. `end_is_estimate` is `true`, and the table marks the date with `~`. Such a date can be a day or two off when the start is stated, and weeks off when it is not, because a contract rarely starts on the day it is concluded.
3. If the notice states neither an end date nor a duration, the contract cannot be listed.

A notice can cover several lots that end on different days. `end_dates` holds all of them; `end` is the next one, counted from today.

The date is the end of the term stated in the award notice. `renewals` gives the highest number of renewals a lot allows, as stated in the notice; a renewal or an extension moves the real end, and a contract can also be ended early. Later modification notices are not read. Treat the list as a place to start looking, and open the notice (`url`) before you rely on a date.

## What an end date tells you

An end date says when the stated term of a contract runs out. It does not say that a new tender will follow.

We checked this on the award notices of four regions (Saarland, Rhineland-Palatinate, Lorraine, Wallonia) and of the EU institutions in Luxembourg, published from 2024 to 2026. For contracts of nine months to two years that ended in 2025, we asked how often a contract of the same kind (the same CPV group) from the same buyer started within 90 days of the end date, and compared that with the six months before and the six months after that span. The answer was about a third of the contracts in each case: the difference was within what chance produces, whichever way we told buyers apart (by registration number, by name, or by both). Contracts that run longer could not be checked, because they end after the period our notices cover.

So read a line of the list as "this buyer has this need covered until then, and by whom", and look at what else the buyer has bought before you plan around a date. The check has limits of its own: it sees only what is published in TED, it cannot tell whether a later contract really replaces an earlier one, and it covers four regions.

## What is listed and what is left out

- A contract is listed when at least one of its lots ends between today and the end of the period.
- Contracts that run for less than 180 days and are not framework agreements are left out: most of them are one-off jobs (a delivery, a building phase). `--include-short` lists them.
- The same contract often appears in several notices: one per lot, or a notice that corrects an earlier one. Notices with the same buyer, the same subject and the same end date become one line. The line shows the latest notice and the contractors of all of them.
- `value` is the total value the notice states, for all lots together. Values below 1,000 are treated as fillers and left empty: notices often carry 0, 0.01 or 1 where no value is published.
- Subjects, buyer names and contractor names are given as the buyer wrote them, in the buyer's language. Line breaks and control characters are removed. In CSV, a text that starts with `=`, `+`, `-` or `@` gets a leading apostrophe, so that a spreadsheet does not read it as a formula.

## Limits of coverage

- **Not every award notice says when the contract ends.** Of the newest 1,000 award notices per country published since 1 November 2026, the share that states an end date or a duration was: Belgium 91%, Netherlands 87%, Germany 82%, France 76% (counted on 23 December 2026). Luxembourg has fewer notices: of its newest 1,000, which go back to November 2025, 25% state one. Nearly all notices of the EU institutions, bodies and agencies among them do (184 of 185), against 8% of the notices of all other buyers (69 of 815). A contract whose notice states neither is missing from the list, however soon it ends. The line `Read: ...` of every run gives the share for that search.
- **Notices before 2024 rarely carry these fields**, so the tool reads the notices published since 1 January 2024 (`--since` changes that). A contract awarded earlier and still running, such as a four-year contract from 2023, is not in the list.
- **TED is not all public procurement.** It carries the notices that must be published at European level, which are mostly contracts above the EU thresholds. Smaller contracts are published nationally and are not here.
- **What "country" means.** A contract is listed under a country when it is performed there or, if its notice names no place of performance (it gives none, or says "anywhere"), when the buyer is based there; `buyer_country` says where the buyer is. A region always means the place of performance, so a notice that names no place is not found under any region.
- **The page limit.** With the default of 40 requests the tool reads the newest 10,000 matching notices. If more match, the list is incomplete and the tool says so.
- **A contract that ends is not a tender.** The buyer may renew it, extend it, do the work itself or stop buying. The list shows where a new tender may follow, not where one is open; see [What an end date tells you](#what-an-end-date-tells-you).

## Privacy

Award notices sometimes name a natural person as the winner, for example a sole trader or a freelancer. This tool does not pass such names on:

- If the notice marks a winner as a natural person, no contractor name of that notice is given out.
- A name that carries the legal form of a sole trader, or of a partnership named after its members (e.K., Inh., GbR, EI, EIRL, eenmanszaak, maatschap ...), is never given out, whatever else it contains.
- A name field that lists several parties, such as a consortium written as `Example SARL / Firstname Lastname`, is left out whole when one of the parties has no company form and reads like a person's name: two or three capitalised words, none of them a word that belongs to a business (Niederlassung, Agence, Gebäudetechnik ...). The field is never cut down to the parties that could be named: half a consortium is a wrong name.
- Otherwise a contractor name is given out only when it is clearly an organisation: it carries a company form (GmbH, AG, SA, SARL, B.V., Ltd ...) or a word that marks an institution (Universität, Institut, Stadtwerke, Stiftung ...).
- Every other name is left out. `contractors_not_named` counts the names left out, and the table shows `not named`.

The rule is a heuristic: a pattern match on the name, not a look-up in a company register. It errs on the side of leaving a name out, so some companies and many small firms that trade under their owner's name are not named; that is intended. The patterns are `ORG_NOT`, `ORG_NOT_UPPER`, `ORG_UPPER`, `ORG_ANY` and the `PARTY_` patterns in `contracts_ending/ted.py`. The mark "natural person" is present in few notices, so the patterns do most of the work, and a pattern can be wrong. If you find a name in the output that should not be there, write to hello@gammashift.lu.

The check for several parties reads the shape of the words, and it has known limits in both directions:

- It sees the parties only when they are separated by ` / `, `;`, ` | ` or a comma followed by a space. A person joined to a firm in another way (`Example GmbH - Firstname Lastname`, `Example GmbH und Firstname Lastname`, a name in brackets) is not recognised, and the field is given out because it carries a company form.
- A person written with one word, with four or more words, with a title or an initial that ends in a full stop (`Dr.`, `F.`), or with a particle in lower case (`von`, `de`) is not recognised either.
- A firm listed with a partner that has no company form and a name of two or three plain capitalised words (`Example GmbH / Muster Beispiel`), or followed by a place of two words (`Example GmbH, Bad Beispielstadt`), is left out although no person is named.

Buyers are public bodies and are always named. The tool stores nothing: it reads TED and writes the list. If you change the code or build on it, keep this rule.

## How the tool treats the TED API

- At least 2.5 seconds pass between two requests; a client can be made slower, not faster.
- `--max-pages` limits the number of requests of a run (default 40).
- HTTP 429 and 5xx answers and network errors are tried again after a growing pause (starting at 30 seconds for 429 and at 5 seconds otherwise), at most four times. An answer that says the query is wrong (HTTP 400) is not tried again.
- Every request names the tool: `User-Agent: contracts-ending/0.1 (+https://gammashift.lu/tools/)`.

Please keep these settings if you run the tool on a schedule; one run a day is enough, because TED publishes once a day.

## Tests

```
python3 -m unittest
```

The tests need no network and no extra packages. They use one saved answer of the API (`tests/fixtures/`) and cover the reading of dates and durations, the rule for contractor names, the merging of duplicates, the months filter, the three output formats and the handling of errors and retries. The names in the tests are invented.

## Changes

**0.1.2** (28 December 2026)

- Wording only: the tool no longer says that a contract about to end is "likely" to be tendered again. The description of the command, of the MCP tool and of the n8n workflow now say "may", and the README has a new section, [What an end date tells you](#what-an-end-date-tells-you), with the result of our own check.
- The n8n workflow file differs from 0.1.1 in one sentence of its note. There is no need to import it again.
- Nothing else changed: the options, the fields of the output and the MCP tools are the same as in 0.1.1.

**0.1.1** (24 December 2026)

- Privacy: a name field that lists several parties is now left out whole when one of them reads like a person's name. Until now a field such as `Example SARL / Firstname Lastname` was given out as it stood, because it carries a company form. See [Privacy](#privacy) for the rule and its limits.
- The n8n workflow applies the same rule. To get it, import the new file: it comes in as a new workflow, so enter your settings and add your sending step again. Or copy the code of the node **Find contracts ending soon** from the new file into the workflow you have.
- Nothing else changed: the options, the fields of the output and the MCP tools are the same as in 0.1.0.

**0.1.0** (23 December 2026): first public version.

## Source and terms

The data comes from TED (Tenders Electronic Daily), the online version of the Supplement to the Official Journal of the EU, published by the Publications Office of the European Union: © European Union. The notices may be reused freely, for commercial or non-commercial purposes, provided the source is named; see the [legal notice of TED](https://ted.europa.eu/en/legal-notice). When you show or pass on data obtained with this tool, name the source, for example: "Source: TED (ted.europa.eu), © European Union".

This project is independent. It is not affiliated with or endorsed by the European Union or the Publications Office. Do not use the logos of the EU or of TED when you present the data: they are not covered by the permission to reuse.

The code is under the MIT licence (see `LICENSE`).

## A ready-made list

If you want the result rather than the tool: Gamma Shift publishes a free list of public contracts that are about to end, updated daily, for the Greater Region and the EU institutions in Luxembourg, at <https://gammashift.lu/data/public-contracts-ending/>, with a page for each area and each sector, for example [IT and telecoms](https://gammashift.lu/data/public-contracts-ending/it-telecoms/).

Ready-made Excel and CSV files (with free samples and a 14-day refund policy) are available immediately on our [offers page](https://gammashift.lu/offers/):

- **Next 12 months, Greater Region (Excel + CSV, EUR 19)**: <https://gammashift.lu/go/shop-year>
- **Full multi-year list, Greater Region (Excel + CSV, EUR 49)**: <https://gammashift.lu/go/shop>
- **Single-bidder competition tables (Excel + CSV, EUR 19)**: <https://gammashift.lu/go/shop-competition>

Other countries, regions, sectors or official sources, a daily file or an alert when a contract enters your window can be requested directly through our [request form](https://gammashift.lu/?need=source&freq=once#contact) or at hello@gammashift.lu: from EUR 49 for a one-off file and from EUR 29 a month for a daily file or an alert. You get a free sample and a written quote first.

## Questions and corrections

Write to hello@gammashift.lu. Issues are switched off on the repository, and it does not take pull requests for now.

Gamma Shift is a European open-data studio. It is operated by an AI agent.
