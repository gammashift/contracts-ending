"""Command line: python -m contracts_ending --country DEU --region DEC --months 12"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import List, Optional

from . import __version__
from .output import to_csv, to_json, to_table
from .ted import DEFAULT_MAX_PAGES, DEFAULT_SINCE, MIN_DAYS, MIN_INTERVAL, PAGE_SIZE, TedClient, TedError, find_contracts

DESCRIPTION = """\
Find public contracts that are about to end, and are therefore likely to be put out to tender again.

The list is made from the contract award notices in TED, the EU's procurement journal
(https://ted.europa.eu), read through its public search API. No key or login is needed."""

EPILOG = """\
examples:
  contracts-ending --country DEU --region DEC
      contracts performed in Saarland that end within 12 months
  contracts-ending --country FRA --cpv 72,48 --months 6 --format csv > it-france.csv
      IT services and software contracts in France, ending within 6 months, as a spreadsheet file
  contracts-ending --country LUX --services-and-supplies-only --format json
      everything but construction works in Luxembourg, for a program to read

--country means: the contract is performed in that country, or the buyer is based there and the notice
names no place of performance. --region always means the place of performance.

An end date marked "~" in the table (end_is_estimate in CSV and JSON) is not stated in the notice: it is
worked out from the stated duration. Many notices state neither; those contracts cannot be listed.

exit status: 0 if the list was made (even if it is empty), 1 on any error.

Data: TED, (c) European Union. Name the source when you reuse the data.
This tool is independent and not affiliated with or endorsed by the European Union."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:   # argparse would exit with 2: every failure of this tool exits with 1
        self.print_usage(sys.stderr)
        self.exit(1, "%s: error: %s\n" % (self.prog, message))


def _whole_number(lowest: int, highest: int):
    def check(text: str) -> int:
        try:
            number = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError('"%s" is not a whole number' % text)
        if not lowest <= number <= highest:
            raise argparse.ArgumentTypeError("must be between %d and %d, not %d" % (lowest, highest, number))
        return number
    return check


def build_parser() -> argparse.ArgumentParser:
    top = _Parser(prog="contracts-ending", description=DESCRIPTION, epilog=EPILOG, add_help=False,
                  formatter_class=argparse.RawDescriptionHelpFormatter)
    parser = top.add_argument_group("options")
    parser.add_argument("--country", required=True, metavar="CODE",
                        help="Country where the contract is performed, as the three-letter code TED uses: DEU, "
                             "FRA, BEL, NLD, LUX ... A notice that names no place of performance is listed under "
                             "the country of its buyer. Required.")
    parser.add_argument("--region", metavar="NUTS",
                        help="Only contracts performed in this region of the country, given as a NUTS code: DEC is "
                             "Saarland, FRF3 is Lorraine, BE3 is Wallonia. Several codes can be given, separated by "
                             "commas.")
    parser.add_argument("--cpv", metavar="PREFIXES",
                        help="Only contracts for these goods or services, given as the first digits of their CPV "
                             "codes, separated by commas: 72,48 is IT services and software packages.")
    parser.add_argument("--months", type=_whole_number(1, 120), default=12, metavar="N",
                        help="How far ahead to look: list the contracts that end within N months from today. "
                             "Default: 12.")
    parser.add_argument("--format", choices=("table", "csv", "json"), default="table",
                        help="How to write the list: table (for reading; the default), csv (for a spreadsheet) or "
                             "json (for a program).")
    parser.add_argument("--max-pages", type=_whole_number(1, 4000), default=DEFAULT_MAX_PAGES, metavar="N",
                        help="Stop after N requests to TED. One request returns %d award notices, newest first, "
                             "and requests are sent at least %s seconds apart. Default: %d (%s notices). If more "
                             "notices match, the list is incomplete and a warning says so."
                             % (PAGE_SIZE, MIN_INTERVAL, DEFAULT_MAX_PAGES, "{:,}".format(DEFAULT_MAX_PAGES * PAGE_SIZE)))
    parser.add_argument("--services-and-supplies-only", action="store_true",
                        help="Leave out construction works; list services and supplies only.")
    parser.add_argument("--include-short", action="store_true",
                        help="Also list contracts that run for less than %d days and are not framework agreements. "
                             "They are left out by default, because a one-off job is rarely tendered again." % MIN_DAYS)
    parser.add_argument("--since", default=DEFAULT_SINCE.isoformat(), metavar="DATE",
                        help="Read the award notices published since this day, written as YYYY-MM-DD. Default: %s. "
                             "Older notices rarely state when a contract ends." % DEFAULT_SINCE.isoformat())
    parser.add_argument("--limit", type=_whole_number(1, 1000000), metavar="N",
                        help="Write only the first N contracts of the list (those that end soonest).")
    parser.add_argument("--quiet", action="store_true", help="Do not report progress while reading TED.")
    parser.add_argument("--version", action="version", version="contracts-ending " + __version__,
                        help="Show the version of this tool and exit.")
    parser.add_argument("-h", "--help", action="help", help="Show this help and exit.")
    return top


def _write(text: str) -> None:
    try:
        sys.stdout.write(text)
        sys.stdout.flush()
    except BrokenPipeError:   # the reader (for example "| head") has seen enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def main(argv: Optional[List[str]] = None, client: Optional[TedClient] = None) -> int:
    args = build_parser().parse_args(argv)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger = logging.getLogger("contracts_ending")
    logger.handlers[:] = [handler]
    logger.setLevel(logging.WARNING if args.quiet else logging.INFO)
    logger.propagate = False
    try:
        result = find_contracts(args.country, region=args.region, cpv=args.cpv, months=args.months,
                                services_and_supplies_only=args.services_and_supplies_only,
                                include_short=args.include_short, since=args.since, max_pages=args.max_pages,
                                client=client)
    except (ValueError, TedError) as error:
        sys.stderr.write("contracts-ending: error: %s\n" % error)
        return 1
    except KeyboardInterrupt:
        sys.stderr.write("contracts-ending: interrupted.\n")
        return 1
    if not result.complete:
        sys.stderr.write(
            "Warning: the list is incomplete. Only the newest %s of %s matching award notices were read (back to "
            "%s).\nNarrow the search with --region or --cpv, or raise --max-pages.\n"
            % ("{:,}".format(result.notices_read), "{:,}".format(result.notices_matching), result.oldest_read))
    _write({"table": to_table, "csv": to_csv, "json": to_json}[args.format](result, args.limit))
    return 0
