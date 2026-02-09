from __future__ import annotations

import re
from dataclasses import dataclass

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

DEFAULT_TIMEZONE = timezone(timedelta(hours=8))
DEFAULT_RANGE_DAYS = 7


@dataclass
class TimeRange:
    start: datetime
    end: datetime

    @classmethod
    def last_n_days(cls, days: int = DEFAULT_RANGE_DAYS) -> "TimeRange":
        end = datetime.now(tz=DEFAULT_TIMEZONE)
        start = end - timedelta(days=days)
        return cls(start=start, end=end)

    @classmethod
    def from_label(cls, label: str) -> "TimeRange":
        """
        Parse labels like 'Last 5 minutes', 'Last 1 hour', 'Last 7 days', 'Last 3 months'.
        """
        match = re.match(r"Last (\d+) (\w+)", label, re.IGNORECASE)
        if not match:
            return cls.last_n_days()

        value = int(match.group(1))
        unit = match.group(2).lower()

        end = datetime.now(tz=DEFAULT_TIMEZONE)
        if "minute" in unit:
            start = end - timedelta(minutes=value)
        elif "hour" in unit:
            start = end - timedelta(hours=value)
        elif "day" in unit:
            start = end - timedelta(days=value)
        elif "month" in unit:
            # Approx 30 days per month
            start = end - timedelta(days=value * 30)
        else:
            return cls.last_n_days()

        return cls(start=start, end=end)



@dataclass
class DashboardFilters:
    time_range: TimeRange
    environments: List[str]
    severities: List[str]
    excluded_services: List[str]

    def to_sql_conditions(self) -> Dict[str, str]:
        clauses: Dict[str, str] = {}

        if self.environments:
            placeholders = ",".join([f":env_{i}" for i, _ in enumerate(self.environments)])
            clauses["environment"] = f"environment IN ({placeholders})"

        if self.severities:
            placeholders = ",".join([f":sev_{i}" for i, _ in enumerate(self.severities)])
            clauses["severity"] = f"severity IN ({placeholders})"

        if self.excluded_services:
            # Postgres array overlap operator &&
            # We want to exclude rows where the service array overlaps with the selected excluded services
            placeholders = ",".join([f":ex_srv_{i}" for i, _ in enumerate(self.excluded_services)])
            clauses["service"] = f"NOT (service && ARRAY[{placeholders}])"

        return clauses


def build_filters_sql(clauses: Dict[str, str]) -> str:
    if not clauses:
        return ""
    return " AND " + " AND ".join(clauses.values())


def filters_params(filters: DashboardFilters) -> Dict[str, str]:
    params: Dict[str, str] = {
        "start_ts": filters.time_range.start.isoformat(),
        "end_ts": filters.time_range.end.isoformat(),
    }

    for i, env in enumerate(filters.environments):
        params[f"env_{i}"] = env

    for i, sev in enumerate(filters.severities):
        params[f"sev_{i}"] = sev

    for i, srv in enumerate(filters.excluded_services):
        params[f"ex_srv_{i}"] = srv

    return params
