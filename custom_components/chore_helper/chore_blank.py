"""Entity for a manually-scheduled chore."""

from __future__ import annotations

from datetime import date

from .chore import Chore


class BlankChore(Chore):
    """No automatic due dates - only the dates added with the add_date action."""

    def _find_candidate_date(self, day1: date) -> date | None:
        """Do not return any date for blank frequency."""
        return None
