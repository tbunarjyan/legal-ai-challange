"""The rules the offline provider answers from.

They stand in for the judgement the real agents apply. Keeping them in their own
module makes it obvious how crude they are, and that no other part of the system
depends on them.
"""

from __future__ import annotations

import re

MONEY = re.compile(r"€\s?[\d][\d.,]*")
DATE = re.compile(r"[A-Z][a-z]+ \d{1,2}, \d{4}")

TARGET_MARKER = "<<HERE>>"
POSITIONAL = re.compile(r"(?:date|money)_\d+$")

ROLE_KEYWORDS = [
    ("plaintiff", "plaintiff_identification"),
    ("defendant", "defendant_identification"),
    ("statement of claim", "claim_container"),
    ("factual background", "factual_background"),
    ("legal grounds", "legal_grounds"),
    ("damages claimed", "damages_itemisation"),
    ("relief sought", "relief_sought"),
    ("documents attached", "evidence_documents"),
    ("supporting evidence", "evidence_documents"),
    ("witness", "witnesses"),
    ("conclusion", "conclusion"),
]

# Rules read the text immediately around the value being named. Ordered, most
# specific first. This stands in for the naming judgement the real synthesiser
# applies; it is not a claim that keyword rules are sufficient in general.
#
# (type_hint, all of these in the text before, any of these in the text after, name)
NAME_RULES: list[tuple[str, tuple[str, ...], tuple[str, ...], str]] = [
    ("date", ("dismissal on",), (), "termination_date"),
    ("date", ("dismissal of",), (), "termination_date"),
    ("date", ("termination date of",), (), "termination_date"),
    ("date", ("effective",), (), "termination_date"),
    ("date", ("until",), (), "termination_date"),
    ("date", ("employed", "from"), (), "hire_date"),
    ("date", ("served as", "from"), (), "hire_date"),
    ("date", (), ("until reinstatement",), "salary_continuation_start"),
    ("date", (), ("dismissal notice", "written dismissal"), "notice_date"),
    ("date", ("notice",), (), "notice_date"),
    ("date", ("filed",), (), "filing_date"),
    ("date", ("contract dated",), (), "contract_date"),
    ("date", ("agreement dated",), (), "contract_date"),
    ("date", ("executed",), (), "contract_date"),
    ("date", (), ("entered into",), "contract_date"),
    ("date", ("interest from",), (), "interest_start_date"),
    ("date", ("deadline",), (), "deadline_date"),
    ("money", ("severance", "compensation of"), (), "severance_amount"),
    ("money", ("salary",), (), "monthly_salary"),
    ("money", ("contract value",), (), "contract_value"),
    ("money", ("contract worth",), (), "lost_contract_value"),
    ("money", ("total damages",), (), "total_damages"),
    ("money", ("subtotal",), (), "subtotal_amount"),
    ("money", ("damages of",), (), "total_damages"),
    ("money", ("in the amount of",), (), "total_damages"),
]

# An itemised line names its own value: "- Legal and expert fees: €20,000".
ITEM_LABEL = re.compile(r"^-\s*\*{0,2}(?P<label>[^:*]+?)\*{0,2}:\s*" + re.escape(TARGET_MARKER))

INSTRUCTIONS = {
    "factual_background": "Write the numbered factual background items in the firm's style, using only the supplied case facts.",
    "legal_grounds": "Write the legal grounds bullets, arguing from the supplied case facts under the cited statutes.",
    "damages_itemisation": "Itemise the damages from the supplied figures, with per-group subtotals and a total.",
    "relief_sought": "Write the relief requested, following the firm's primary/alternative/additional structure.",
    "evidence_documents": "List the attached supporting documents as lettered items.",
    "witnesses": "List the witnesses with their role and what each can testify to.",
    "conclusion": "Write the closing paragraph: name the party, the violation claimed and the remedy sought.",
}


def section_role(title: str, key: str) -> str:
    lowered = title.lower()
    for keyword, mapped in ROLE_KEYWORDS:
        if keyword in lowered or keyword in key:
            return mapped
    return "other"


def resolve_name(context: str, hint: str) -> str | None:
    """Name a positional value from the words around it."""
    lowered = context.lower()
    before, _, after = lowered.partition(TARGET_MARKER.lower())
    for type_hint, before_words, after_words, name in NAME_RULES:
        if hint != type_hint:
            continue
        if before_words and not all(word in before for word in before_words):
            continue
        if after_words and not any(word in after for word in after_words):
            continue
        return name
    return _label_name(context, hint)


def _label_name(context: str, hint: str) -> str | None:
    """Fall back to the label the line itself puts in front of the value."""
    if hint != "money":
        return None
    match = ITEM_LABEL.match(context.strip())
    if not match:
        return None
    label = re.sub(r"[^a-z0-9]+", "_", match.group("label").strip().lower()).strip("_")
    return f"{label}_amount" if label else None


def section_of(induced: str) -> str:
    """'legal_grounds_04__date_1' -> 'legal_grounds'."""
    prefix = induced.split("__")[0]
    return prefix.rsplit("_", 1)[0]


def numbered(name: str, used: set[str]) -> str:
    index = 2
    while f"{name}_{index}" in used:
        index += 1
    return f"{name}_{index}"


def label(name: str) -> str:
    return name.replace("_", " ").capitalize()


def normalise(text: str) -> str:
    return re.sub(r"[\s,.]", "", text)
