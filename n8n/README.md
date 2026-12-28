# Public contracts ending soon: n8n workflow

`contracts-ending-weekly.json` is a workflow for [n8n](https://n8n.io). Once a week it asks TED, the EU's official journal for public procurement, for the contract award notices of one country or region, works out when each contract ends, and keeps the service and supply contracts that end within the coming months. A contract that ends may be put out to tender again, so the list shows where a new call for tenders may be coming.

You get two things from each run:

- a list with one item per contract, soonest first;
- one summary as an HTML message, ready to send.

Sending is left to you: the workflow ends in two placeholder nodes that do nothing, and this page explains how to attach your email node. The file contains no credentials, and TED's search API needs no account, key or login.

You do not need to write code. The three code nodes are already filled in.

## Import

1. In n8n, create a new workflow.
2. Open the workflow menu (the three dots at the top right of the canvas) and choose **Import JSON**. Select `contracts-ending-weekly.json`. In older versions of n8n the entry is called **Import from File…**.
3. Save the workflow.

On a self-hosted n8n you can also import from the command line: `n8n import:workflow --input=contracts-ending-weekly.json`.

The canvas carries numbered notes that explain each step.

## Settings

Open the node **Settings** and change the values. Nothing else has to change.

| Setting | Default | What to enter |
| --- | --- | --- |
| `country` | `DEU` | The three-letter country code TED uses: `DEU`, `FRA`, `BEL`, `LUX`, `NLD` and so on. A contract is found when the work is done in that country, or when the buyer is from that country and the notice names no place. |
| `nuts_region` | `DEC` | A region of that country as a [NUTS code](https://ec.europa.eu/eurostat/web/nuts): `DEC` is Saarland, `FRF3` Lorraine, `BE3` Wallonia. A code includes everything below it. Several codes: separate them with spaces. Leave it empty for the whole country. With a region, a notice that names no place is not found. |
| `cpv_prefixes` | empty | The first 2 to 8 digits of the [CPV codes](https://ted.europa.eu/en/simap/cpv) you are interested in: `72` is IT services, `90` is cleaning and waste, `7221` is a narrower group. Several: separate them with spaces. A notice is kept when any of its CPV codes starts with one of them. Leave it empty for all sectors. |
| `months_ahead` | `12` | How far to look ahead, in whole months. `12` lists contracts that end within a year. |
| `max_pages` | `3` | How many pages of 250 notices to read, newest first. See below. |

The list covers services and supplies only. Works contracts (construction) are never listed, whatever the settings.

About `max_pages`: the default of 3 is enough for a first test, but it reads only the 750 most recent notices, so older contracts that are about to end are missing. The summary says so when the list is incomplete. Raise the number until that sentence disappears: Saarland needs 8 pages. TED serves at most 60 pages (15,000 notices) per search. A large country has far more award notices than that, so narrow the search with `nuts_region` or `cpv_prefixes`.

## Test run

Click **Execute workflow**. With the default settings the run takes about ten seconds. On 24 December 2026 it read 750 of 1,956 matching notices and returned 86 contracts. With a higher `max_pages` it read all 1,956 notices (8 pages) and returned 179 contracts.

Open **Contract list ends here** to see the list and **Send the summary** to see the message.

## Add the sending step

The node **Write the HTML summary** produces one item with these fields:

| Field | Content |
| --- | --- |
| `subject` | A subject line, for example "85 public contracts ending within 12 months: DEC (DEU) (2026-12-23)" |
| `html` | The message as HTML: a short introduction, a table of up to 80 contracts and the source line |
| `text` | The same as plain text |
| `count` | The number of contracts found |

To send it by email:

1. Click the **+** on the right of the placeholder **Send the summary (replace me with your email node)** and add a **Send Email** node. The placeholder passes the item on unchanged; you can also delete it and connect **Write the HTML summary** to your node directly.
2. In the Send Email node, choose or create your SMTP credential. It is stored in n8n, not in the workflow file.
3. Fill in the fields:
   - **From Email** and **To Email**: your addresses
   - **Subject**: `{{ $json.subject }}`
   - **Email Format**: HTML
   - **HTML**: `{{ $json.html }}`
4. Execute the workflow once to check that the message arrives.

The Gmail and Microsoft Outlook nodes work the same way: put `{{ $json.subject }}` in **Subject** and `{{ $json.html }}` in **Message**, and set **Email Type** (Gmail) or **Message Type** (Outlook) to HTML. For Slack or another chat tool, use `{{ $json.text }}`, because chat tools do not show HTML.

To keep the list in a sheet or a database, attach a Google Sheets, Excel or database node to **Contract list ends here (add a sheet or database node)**. Each contract arrives as one item. Use an operation that updates existing rows and match on the column `notice`; otherwise every weekly run adds the same contracts again. The texts come from the notices as they are: in a Google Sheets node, set the option **Cell Format** to **Let n8n format**, so that no text is read as a formula.

## Turn on the weekly run

The node **Every Monday at 07:00** starts the workflow once it is published: click **Publish** (in older versions, switch the workflow to **Active**). Open the node to choose another day or hour. The hour follows the time zone of the workflow, which you can set in the workflow settings.

## What each item in the list contains

| Field | Meaning |
| --- | --- |
| `end_date` | The day the contract ends (year-month-day). If the lots of a contract end on different days, the next of these days that is not in the past. |
| `end_is_estimate` | `true` when the notice states a duration but no end date. See the next section. |
| `days_left` | Days from the day of the run to `end_date`. |
| `buyer`, `buyer_city` | The public body that awarded the contract, and its town. |
| `title` | The subject of the contract in the language of the notice. The summary shows the first 150 characters. |
| `title_language` | The language of the title (`de`, `fr`, `nl`, `en`, `it`), empty for other languages. |
| `nature` | `services` or `supplies`. |
| `cpv` | The main CPV code of the contract. |
| `contractors` | The current contractors, organisations only, separated by `; `. Empty when no name can be given out: see "Privacy". The summary shows the first three. |
| `contractors_not_shown` | How many more names the notice gives that are not in `contractors`: see "Privacy". Each name counts once, however many lots it won. |
| `value`, `currency` | The total value stated in the notice, if it is at least 1,000, and its currency (`EUR`, `SEK`, `PLN` and so on). |
| `can_be_extended` | `true` when the notice allows renewals. The contract may then run longer than shown. |
| `framework_agreement` | `true` for framework agreements. |
| `place_nuts` | The place of performance as NUTS region codes, separated by spaces. A notice that names no place has `00`, `ANYW` or `ANYW-EEA` here. A three-letter country code (for example `USA`) appears when part of the work is done outside the EU, the EFTA countries and the United Kingdom. |
| `notice`, `notice_url` | The publication number of the notice and its address on ted.europa.eu. |
| `source` | "TED (Tenders Electronic Daily), © European Union" |

## How the end date is worked out

- If the notice states an end date, that date is used. If the lots of a contract end on different days, the next of these days that is not in the past is used.
- If it states only a duration (days, weeks, months or years), the workflow adds the duration to the start of the contract and sets `end_is_estimate` to `true`. The start is the start date in the notice; if there is none, the day the contract was concluded; if that is missing too, the day the notice was published. A month counts as 30.44 days and a year as 365.25 days.
- An estimate can be off by a few days, and by more when the start had to be taken from the publication date. The summary shows estimated ends as "about" a month. Check the notice before you rely on the date.
- If a notice states neither an end date nor a duration, the contract is left out, because its end cannot be known.

Which contracts are listed:

- service and supply contracts only. Works contracts (construction) are left out, and there is no setting to add them;
- contracts that are still running and end within `months_ahead`, counted in calendar months: a run on 23 December with `months_ahead` set to 12 lists the contracts that end on or before 23 December of the next year;
- contracts that run for at least 180 days, or are framework agreements. Most shorter contracts are one-off jobs;
- notices about the same contract (one per lot, or a corrected notice) are merged into one line that links to the most recent notice.

The workflow reads award notices published since 1 January 2024, because older notices rarely state a duration in a usable form. Contracts below the EU value thresholds are usually not published in TED at all. Not every contract that ends is tendered again: see "What an end date tells you" in the main README.

The command-line tool `contracts-ending`, which is part of the same download (see the README in the main folder), applies the same rules. Run with its option `--services-and-supplies-only`, it gives the same list: on 24 December 2026 both returned the same 179 contracts for Saarland, with the same end dates, contractor names and values.

## Privacy

Award notices can name natural persons, for example a self-employed winner. The workflow gives out a contractor's name only when it is clearly an organisation: when the name carries a company form (GmbH, AG, SA, SARL, Ltd, BV and so on) or is plainly an institution (a university, an association, a foundation, a bank).

Three rules are stronger than that:

- A name that carries the legal form of a sole trader (e.K., Inh., EI, EIRL, eenmanszaak and the like) or of a partnership named after its members (GbR, maatschap) is never given out, whatever else it contains.
- A name field that lists several parties, such as a consortium written as `Example SARL / Firstname Lastname`, is left out whole when one of the parties has no company form and reads like a person's name (two or three capitalised words, none of them a word that belongs to a business). The field is never cut down to the parties that could be named. This rule is new in version 0.1.1 of the project; its limits are listed in the "Privacy" section of the README in the main folder.
- When a notice says that a winner is a natural person, no contractor name from that notice is given out at all.

`contractors_not_shown` says how many names were left out, and the link leads to the official notice.

The rule is a pattern match on the name, not a look-up in a company register, and a pattern can be wrong. It leaves out many small firms that trade under their owner's name; that is intended. If you find a name in the output that should not be there, write to hello@gammashift.lu.

Please keep this rule if you change the code node **Find contracts ending soon**.

## Being a considerate user of TED

The workflow reads one page at a time, waits 3 seconds between pages and stops at `max_pages`. It names itself in every request: `contracts-ending-n8n/0.1 (+https://gammashift.lu/tools/)`. Please keep the pause and run the workflow no more often than you need: the API is free and shared by everyone.

If TED does not answer, the request node tries once more after 5 seconds and then stops with an error. If a setting cannot be used, the node **Build the search** stops with a message that says which one.

## Tested

Tested on n8n 3.7.5 (the official Docker image `n8nio/n8n`) on 24 December 2026: the file was imported and executed from the command line against the live TED API, once with the default settings and once with `max_pages` set to 60. It has not been tested on other versions.

## Source and terms

The data comes from [TED (Tenders Electronic Daily)](https://ted.europa.eu), © European Union. According to TED's [legal notice](https://ted.europa.eu/en/legal-notice), procurement notices may be reused, for commercial or non-commercial purposes; name the source when you do. Every item and the summary carry the source line, and every item links to its notice.

This is an independent project. It is not affiliated with or endorsed by the European Union or by n8n. The selection and the calculations are made by this workflow, not by TED, and may contain errors: the official notice is what counts.

The workflow file itself is published under the licence of this project: see the `LICENSE` file in the main folder.

A ready-made daily list for the Greater Region is at https://gammashift.lu/data/public-contracts-ending/ and Gamma Shift builds workflows like this on request (hello@gammashift.lu).
