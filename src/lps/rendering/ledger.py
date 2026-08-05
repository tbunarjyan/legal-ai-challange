"""Adding up the itemised amounts while the document is written.

Only used for slot lines the template marked as computed. The arithmetic here is
not trusted afterwards: `money_subtotals` reads the finished text back and checks
the sums independently, so a bug in this ledger surfaces as a validation blocker
rather than as a wrong figure in a filing.
"""

from __future__ import annotations

from lps.validation import SUBTOTAL, TOTAL, format_money, parse_money


class Ledger:
    def __init__(self) -> None:
        self.items: list[float] = []
        self.subtotals: list[float] = []

    def reset(self) -> None:
        """Called at every section boundary.

        Amounts stated in the factual background are not damages items, so a
        subtotal only ever adds up the lines of its own section.
        """
        self.items = []
        self.subtotals = []

    def observe(self, lines: list[str]) -> None:
        """Record the amounts on itemised lines, ignoring the summary lines."""
        for line in lines:
            stripped = line.strip()
            if not stripped.startswith("-") or SUBTOTAL.search(stripped) or TOTAL.search(stripped):
                continue
            amount = parse_money(stripped)
            if amount is not None:
                self.items.append(amount)

    def take_subtotal(self) -> str:
        """Close the current group and return its subtotal, formatted."""
        value = sum(self.items)
        self.items = []
        self.subtotals.append(value)
        return format_money(value)

    def take_total(self) -> str:
        """The total over the closed groups, plus any items not in a group.

        A section that itemises and then states only a total, with no subtotals in
        between, still has to add up to the items it listed.
        """
        return format_money(sum(self.subtotals) + sum(self.items))

    def value_for(self, role: str) -> str:
        return self.take_subtotal() if role == "subtotal" else self.take_total()
