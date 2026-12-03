"""The T02 family envelope of `measure_token_budget.py`: findings and payload.

Pure shaping of a budget reading into the dispatch-table check's output. The
caller owns the check id (the sentinel triangle reads `CHECK_ID` as a literal
in the registered script) and the frozen listing ceiling (a read of the
baseline file), and passes both in.

Stdlib-only, like `measure_token_budget`; imports nothing from it.
"""

from __future__ import annotations

_T02_BOUND = (
    "T02 clean means the always-loaded governed surface is within its token "
    "budget and the listing surface has not regressed past its frozen "
    "ratchet ceiling, on a tokenizer-measured reading. A ratio (bytes/divisor) "
    "reading -- taken when ANTHROPIC_API_KEY is absent -- never FAILs on "
    "either count; it annotates with a warn finding instead, since an "
    "estimate is not proof of a breach."
)


def _t02_findings(
    report: dict, listing: dict, basis: str, listing_ceiling: int | None, check_id: str
) -> list[dict[str, str]]:
    """T02 findings for one `measure()` + listing reading.

    Severity tracks basis, not just the breach: a `tokenizer` reading FAILs on
    a real breach, but a `ratio` reading (no API key) only ever WARNs -- the
    high-impact risk this family guards against is a dispatch-table sweep
    reading an unmeasured estimate as a governed FAIL.
    """
    severity = "fail" if basis == "tokenizer" else "warn"
    findings: list[dict[str, str]] = []

    if report["over_by"] > 0:
        findings.append(
            {
                "check": check_id,
                "severity": severity,
                "entity": "always-loaded budget",
                "message": (
                    f"{report['tokens']:,} tokens over the {report['budget']:,} "
                    f"budget by {report['over_by']:,} (basis: {basis})"
                ),
            }
        )
    if listing_ceiling is not None and listing["tokens"] > listing_ceiling:
        findings.append(
            {
                "check": check_id,
                "severity": severity,
                "entity": "listing surface",
                "message": (
                    f"listing {listing['tokens']:,} tokens exceeds the frozen "
                    f"no-regression ceiling of {listing_ceiling:,} (basis: {basis})"
                ),
            }
        )
    return findings


def _t02_envelope(report: dict, listing_ceiling: int | None, check_id: str) -> dict:
    """The T02 family envelope -- additive keys beside `report`'s existing
    tokens/bytes/budget/basis payload, never replacing them."""
    listing = report["listing"]
    basis = "tokenizer" if report["measured"] else "ratio"
    return {
        "check": check_id,
        "skipped": None,
        "examined": {
            "basis": basis,
            "measured": report["measured"],
            "tokens": report["tokens"],
            "budget": report["budget"],
            "over_by": report["over_by"],
            "listing_tokens": listing["tokens"],
            "listing_ceiling": listing_ceiling,
        },
        "findings": _t02_findings(report, listing, basis, listing_ceiling, check_id),
        "info": {},
        "withheld": [],
        "bound": _T02_BOUND,
    }
