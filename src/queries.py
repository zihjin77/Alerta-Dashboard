from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TrendGranularity = Literal["hour", "day"]
GroupDimension = Literal["resource", "service", "group", "severity", "status", "text", "origin"]


@dataclass(frozen=True)
class TrendQueryParams:
    start_ts: str
    end_ts: str
    grain: TrendGranularity
    filters_sql: str
    dimension: GroupDimension | None = None


@dataclass(frozen=True)
class GroupQueryParams:
    start_ts: str
    end_ts: str
    dimension: GroupDimension
    filters_sql: str
    limit: int = 10


@dataclass(frozen=True)
class AlertsListParams:
    filters_sql: str
    limit: int = 500


def build_trend_query(params: TrendQueryParams) -> str:
    bucket = "date_trunc(:grain, event_time)"
    
    if params.dimension:
        dim_expr = {
            "resource": "resource",
            "group": '"group"',
            "severity": "severity",
            "status": "status",
            "text": "text",
            "origin": "origin",
            "service": "unnest(service)"
        }[params.dimension]
        
        return f"""
        WITH filtered AS (
            SELECT event_time, {dim_expr} AS dim
            FROM dashboard.alert_events
            WHERE event_time BETWEEN :start_ts AND :end_ts
              AND status != 'closed'
              {params.filters_sql}
        )
        SELECT {bucket} AS bucket_start,
               dim,
               COUNT(*) AS event_count
        FROM filtered
        GROUP BY bucket_start, dim
    ORDER BY bucket_start
    """.strip()

    return ""


def build_severity_counts_query(params: TrendQueryParams) -> str:
    return f"""
    SELECT severity,
           COUNT(*) AS event_count
    FROM dashboard.alert_events
    WHERE event_time BETWEEN :start_ts AND :end_ts
      AND status != 'closed'
      {params.filters_sql}
    GROUP BY severity
    """.strip()


def build_group_query(params: GroupQueryParams) -> str:
    dim_expr = {
        "resource": "resource",
        "group": '\"group\"',
        "severity": "severity",
        "status": "status",
        "text": "text",
        "origin": "origin",
        "service": "unnest(service)"
    }[params.dimension]

    return f"""
    WITH filtered AS (
        SELECT {dim_expr} AS dim
        FROM dashboard.alert_events
        WHERE event_time BETWEEN :start_ts AND :end_ts
          AND status != 'closed'
          {params.filters_sql}
    )
    SELECT dim AS bucket,
           COUNT(*) AS event_count
    FROM filtered
    GROUP BY dim
    ORDER BY event_count DESC NULLS LAST
    LIMIT :limit
    """.strip()



def build_alerts_list_query(params: AlertsListParams) -> str:
    return f"""
    SELECT id,
           environment,
           resource,
           event,
           severity,
           status,
           create_time,
           last_receive_time,
           update_time,
           duplicate_count,
           text
    FROM public.alerts
    WHERE TRUE
      {params.filters_sql}
    ORDER BY update_time DESC NULLS LAST
    LIMIT :limit
    """.strip()
