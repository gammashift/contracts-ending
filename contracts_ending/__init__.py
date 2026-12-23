"""contracts-ending: public contracts in the EU that are about to end, from the award notices in TED."""
from .ted import (Result, TedClient, TedError, build_query, ending_soon, find_contracts, is_organisation,
                  notice_url, parse_notice)

__version__ = "0.1.0"
__all__ = ["Result", "TedClient", "TedError", "build_query", "ending_soon", "find_contracts", "is_organisation",
           "notice_url", "parse_notice", "__version__"]
