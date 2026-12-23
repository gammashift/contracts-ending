# Test fixture

`ted_search_response.json` is one real answer of the TED search API
(`POST https://api.ted.europa.eu/v3/notices/search`), saved on 2026-12-23. The request was the one this
package sends (same fields, same paging mode), with this query for eleven contract award notices:

```
publication-number IN (796747-2025 589619-2024 368252-2024 253613-2025 888995-2026 867362-2026 831739-2026
880801-2026 4659-2025 290689-2026 208753-2024) SORT BY publication-number DESC
```

Two things were taken out before saving, and nothing else was changed:

- the `links` block of each notice (about a hundred web addresses per notice, which the package does not read);
- the paging token (`iterationNextToken`, set to `null`).

The notices were chosen so that the tests see the cases that matter:

| Notice | What it shows |
| --- | --- |
| 796747-2025 | stated end date, framework agreement, renewals, a filler value (0.01) |
| 589619-2024, 368252-2024 | the same contract in two notices (they are merged) |
| 253613-2025 | no end date and no start date: a duration of 48 months, counted from the day of conclusion |
| 208753-2024 | a duration given as `MONTHS`; the contract has already ended |
| 888995-2026 | two lots that end on different dates, the same contractor in both |
| 867362-2026 | construction works |
| 831739-2026 | a short one-off job (163 days) |
| 880801-2026 | neither end date nor duration |
| 4659-2025 | the notice says the winner is not a natural person |
| 290689-2026 | supplies, framework agreement |

Every contract in the file was won by a company. The file contains no name of a natural person; keep it that way
when adding notices. Cases with a natural person are built inside the tests from placeholder text.

Source: TED (https://ted.europa.eu), © European Union.
