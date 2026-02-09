from __future__ import annotations

import os
import html
from typing import List

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from src import db
from src.views.overview import render_overview_page
from src.filters import DashboardFilters, TimeRange, build_filters_sql, filters_params

# --- Configuration ---
load_dotenv()
st.set_page_config(
    page_title=os.getenv("PAGE_TITLE", "Alerta Dashboard"),
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- Global Styles ---
st.markdown(
    """
<style>
  /* Remove Streamlit top decoration */
  div[data-testid="stDecoration"] {
    display: none;
  }
  /* Hide top-right Deploy button + app menu */
  #MainMenu {
    visibility: hidden;
  }
  div[data-testid="stToolbar"] {
    visibility: hidden;
    height: 0px;
  }
  div[data-testid="stMainMenu"] {
    visibility: hidden;
  }
  button[title="Deploy"],
  button[title="View app menu"] {
    display: none !important;
  }
  header[data-testid="stHeader"] {
    background: transparent;
    visibility: visible !important;
  }
  .block-container {
    max-width: 1400px;
    padding-top: 2.0rem;
    padding-bottom: 2.5rem;
  }
  /* Subtle borders for common containers */
  div[data-testid="stExpander"] details {
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
  }
  /* Better focus ring */
  :focus-visible {
    outline: 2px solid rgba(78, 137, 255, 0.85);
    outline-offset: 2px;
  }
  /* Buttons */
  .stButton > button {
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.12);
  }
  /* Metric cards */
  div[data-testid="metric-container"] {
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 12px;
    padding: 1rem;
    background: rgba(255, 255, 255, 0.03);
  }
</style>
""",
    unsafe_allow_html=True,
)

# --- App Logic (formerly current_alerts.py) ---

CLOSED_STATUS = "closed"
SEVERITY_COLORS = {
    "high": "#ff4d4f",
    "average": "#fa8c16",
}

def inject_filter_css() -> None:
    """注入 Filters 區塊的樣式（暗色系、緊湊排版）。"""

    st.markdown(
        """
        <style>
        /* 讓 expander 內部更緊湊 */
        div[data-testid="stExpander"] div[data-testid="stVerticalBlock"] {
            gap: 0.75rem;
        }

        /* 輸入元件共通：暗色底、細邊框、圓角 */
        div[data-baseweb="input"],
        div[data-baseweb="select"] > div {
            background-color: rgba(255, 255, 255, 0.05) !important;
            border: 1px solid rgba(255, 255, 255, 0.15) !important;
            border-radius: 10px !important;
            transition: all 120ms ease;
        }

        div[data-baseweb="input"]:hover,
        div[data-baseweb="select"] > div:hover {
            border-color: rgba(255, 255, 255, 0.35) !important;
            background-color: rgba(255, 255, 255, 0.08) !important;
        }

        div[data-baseweb="input"]:focus-within,
        div[data-baseweb="select"] > div:focus-within {
            border-color: var(--primary-color) !important;
            box-shadow: 0 0 0 1px var(--primary-color) !important;
        }

        /* Labels：小一點、降低干擾 */
        .stSlider label,
        .stMultiSelect label,
        .stNumberInput label {
            font-size: 0.85rem !important;
            color: rgba(255, 255, 255, 0.70) !important;
            margin-bottom: 0.15rem !important;
            font-weight: 600 !important;
            letter-spacing: 0.02em;
        }

        /* MultiSelect Tag：更柔和 */
        div[data-baseweb="tag"] {
            background-color: rgba(255, 255, 255, 0.14) !important;
            border-radius: 6px !important;
        }

        /* Hide sidebar toggle completely (including hover area) */
        [data-testid="stSidebarCollapsedControl"],
        section[data-testid="stSidebar"] > div:first-child {
            display: none !important;
            visibility: hidden !important;
            opacity: 0 !important;
            height: 0 !important;
            width: 0 !important;
            pointer-events: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=300)
def load_filter_options() -> tuple[List[str], List[str], str | None]:
    """Load filter options from DB.

    Note: must not call st.* APIs in cached functions.
    """

    try:
        # Use public.alerts as the source of truth for current alerts
        env_rows = db.fetch_all(
            """
            SELECT DISTINCT environment
            FROM public.alerts
            WHERE environment IS NOT NULL
            ORDER BY environment
            """
        )
        sev_rows = db.fetch_all(
            """
            SELECT DISTINCT severity
            FROM public.alerts
            WHERE severity IS NOT NULL
            ORDER BY severity
            """
        )
        environments = [row["environment"] for row in env_rows]
        severities = [row["severity"] for row in sev_rows]
        return environments, severities, None
    except Exception as e:
        return [], [], str(e)


def severity_color(severity: object) -> str:
    """Map alert severity to a pill color.

    Note: pandas may convert NULLs to NaN (float), so we must guard against
    non-string values.
    """

    if not isinstance(severity, str):
        return "#4E89FF"
    severity_norm = severity.strip().lower()
    if not severity_norm:
        return "#4E89FF"
    return SEVERITY_COLORS.get(severity_norm, "#4E89FF")


def format_list(value) -> str:
    if isinstance(value, list):
        return ", ".join(value)
    return value if value else "-"


# --- Tabs Navigation ---
tab1, tab2 = st.tabs(["Current Alerts", "Overview"])

with tab1:
    st.title("Current Alerts - 現況列表")
    st.caption("即時告警監控儀表板")

    inject_filter_css()

    env_options, sev_options, filter_opts_error = load_filter_options()

    if filter_opts_error:
        st.error(
            "無法讀取告警篩選選項（public.alerts）。\n\n"
            "請確認 DATABASE_URL 設定正確，且資料庫帳號具備 SELECT 權限。"
        )
        with st.expander("Details"):
            st.code(filter_opts_error)
        st.stop()

    with st.expander("🛠️ 篩選 Filters", expanded=True):

        top_left, top_right = st.columns([2, 1])
        with top_left:
            time_options = [
                "Last 5 minutes",
                "Last 30 minutes",
                "Last 1 hour",
                "Last 3 hours",
                "Last 6 hours",
                "Last 12 hours",
                "Last 24 hours",
                "Last 2 days",
                "Last 7 days",
                "Last 30 days",
                "Custom Range",
            ]
            selected_time_label = st.selectbox("時間範圍", time_options, index=8)
        with top_right:
            limit = st.number_input("最大筆數", min_value=10, max_value=500, value=20, step=10)

        # Custom Time Range UI
        custom_start_ts = None
        custom_end_ts = None
        if selected_time_label == "Custom Range":
            st.markdown("---")
            c1, c2, c3, c4 = st.columns(4)
            from datetime import datetime, time, timedelta
            from src.filters import DEFAULT_TIMEZONE
            
            # Default to today 00:00 to now
            now = datetime.now(DEFAULT_TIMEZONE)
            default_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            
            with c1:
                d_start = st.date_input("開始日期", value=default_start.date())
            with c2:
                t_start = st.time_input("開始時間", value=default_start.time())
            with c3:
                d_end = st.date_input("結束日期", value=now.date())
            with c4:
                t_end = st.time_input("結束時間", value=now.time())
                
            custom_start_ts = datetime.combine(d_start, t_start).replace(tzinfo=DEFAULT_TIMEZONE)
            custom_end_ts = datetime.combine(d_end, t_end).replace(tzinfo=DEFAULT_TIMEZONE)

        col_env, col_sev, col_stat = st.columns(3)
        with col_env:
            selected_envs = st.multiselect("🌍 Environment", env_options)
        with col_sev:
            selected_sevs = st.multiselect("🚨 Severity", sev_options)
        with col_stat:
            # Status Filter Logic: Open (default) vs Closed
            # Open means != 'closed', Closed means == 'closed'
            status_options = ["Open", "Closed"]
            selected_ui_statuses = st.multiselect("📌 Status", status_options, default=["Open"])

    # Determine TimeRange
    if selected_time_label == "Custom Range" and custom_start_ts and custom_end_ts:
        final_time_range = TimeRange(start=custom_start_ts, end=custom_end_ts)
    else:
        final_time_range = TimeRange.from_label(selected_time_label)

    # Determine Status SQL Logic
    # If both or neither selected -> Show ALL (no filter)
    # If only Open -> status != 'closed'
    # If only Closed -> status == 'closed'
    status_condition_sql = ""
    if "Open" in selected_ui_statuses and "Closed" not in selected_ui_statuses:
        status_condition_sql = "AND status IS DISTINCT FROM :closed_status"
    elif "Closed" in selected_ui_statuses and "Open" not in selected_ui_statuses:
        status_condition_sql = "AND status IS NOT DISTINCT FROM :closed_status"

    filters_env_sev = DashboardFilters(
        time_range=final_time_range,
        environments=selected_envs,
        severities=selected_sevs,
        excluded_services=[], # We handle status manually
    )

    filters_sql = build_filters_sql(filters_env_sev.to_sql_conditions())

    params = {
        **filters_params(filters_env_sev),
        "limit": int(limit),
        "closed_status": CLOSED_STATUS,
    }

    alerts_query = f"""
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
           origin,
           value,
           text,
           customer,
           "group" AS "group",
           service,
           tags
    FROM public.alerts
    WHERE TRUE
      {filters_sql}
      {status_condition_sql}
      AND update_time BETWEEN :start_ts AND :end_ts
    ORDER BY update_time DESC NULLS LAST
    LIMIT :limit
    """.strip()
    try:
        rows = db.fetch_all(alerts_query, params)
    except Exception as e:
        st.error(
            "查詢告警列表失敗（public.alerts）。\n\n"
            "可能原因：資料庫連線問題或帳號缺少 SELECT 權限。"
        )
        with st.expander("Details"):
            st.exception(e)
        st.stop()
    df = pd.DataFrame(rows)

    card_style = """
    <style>
    .alert-card {
        border-radius: 10px;
        padding: 12px 16px;
        margin-bottom: 14px;
        background-color: #1F2937;
        border: 1px solid rgba(255, 255, 255, 0.10);
    }
    .alert-header {
        display: flex;
        flex-direction: column;
        gap: 6px;
    }
    .alert-pill {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 999px;
        color: #fff;
        font-size: 12px;
        margin-right: 6px;
    }
    .alert-summary-line {
        font-size: 14px;
        color: #E5E7EB;
        line-height: 1.45;
    }
    .alert-meta-line {
        font-size: 12px;
        color: #A3A8B8;
    }
    .alert-details {
        margin-top: 10px;
        padding-top: 10px;
        border-top: 1px solid rgba(255, 255, 255, 0.08);
        color: #E5E7EB;
        font-size: 13px;
    }
    .alert-details strong {
        color: #FAFAFA;
    }
    .alert-card strong {
        color: #FAFAFA;
    }
    .alert-details div {
        margin-bottom: 4px;
    }

    /* Improve <details>/<summary> interaction */
    .alert-card summary {
        cursor: pointer;
        list-style: none;
    }
    .alert-card summary::-webkit-details-marker {
        display: none;
    }
    .alert-card details[open] summary {
        margin-bottom: 10px;
    }
    </style>
    """
    st.markdown(card_style, unsafe_allow_html=True)

    if df.empty:
        st.info("沒有符合條件的告警")
    else:
        for _, alert in df.iterrows():
            severity = alert.get("severity")
            sev_color = severity_color(severity)
            pill_html = (
                f"<span class='alert-pill' style='background:{sev_color};'>"
                f"{html.escape(severity if isinstance(severity, str) and severity else '-')}"
                f"</span>"
            )
            
            # Format timestamps nicely (YYYY-MM-DD HH:mm)
            def format_ts(ts):
                if not ts: return "-"
                return str(ts).replace("T", " ")[:16]

            create_ts = format_ts(alert.get("create_time"))
            update_ts = format_ts(alert.get("update_time"))

            summary_parts = [
                (
                    "<div class='alert-summary-line'>"
                    f"{pill_html}"
                    f"<strong>{html.escape(str(alert['resource']))}</strong> · {html.escape(str(alert['event']))}"
                    "</div>"
                ),
                (
                    "<div class='alert-meta-line' style='margin-bottom: 4px;'>"
                    f"🕒 Created: <span style='color:#D1D5DB'>{create_ts}</span> &nbsp; "
                    f"🔄 Updated: <span style='color:#D1D5DB'>{update_ts}</span>"
                    "</div>"
                ),
                f"<div class='alert-meta-line'>Origin: {html.escape(str(alert.get('origin') or '-'))}</div>",
                f"<div class='alert-meta-line'>Value: {html.escape(str(alert.get('value') or '-'))}</div>",
                f"<div class='alert-meta-line'>Text: {html.escape(str(alert.get('text') or '-'))}</div>",
            ]
            summary_html = "".join(summary_parts)

            details_map = {
                "Environment": alert.get("environment") or "-",
                "Group": alert.get("group") or "-",
                "Service": format_list(alert.get("service")),
                "Tags": format_list(alert.get("tags")),
                "Customer": alert.get("customer") or "-",
                "Duplicate Count": alert.get("duplicate_count"),
                "Create Time": alert.get("create_time") or "-",
                "Last Receive Time": alert.get("last_receive_time") or "-",
                "Update Time": alert.get("update_time") or "-",
                "Alert ID": alert.get("id"),
            }
            details_html = "".join(
                f"<div><strong>{html.escape(key)}:</strong> {html.escape(str(value) if value is not None else '-')}</div>"
                for key, value in details_map.items()
            )

            st.markdown(
                f"""
                <div class='alert-card' style='border-left: 5px solid {sev_color};'>
                  <details>
                    <summary>
                      <div class='alert-header'>
                        {summary_html}
                      </div>
                    </summary>
                    <div class='alert-details'>
                      {details_html}
                    </div>
                  </details>
                </div>
                """,
                unsafe_allow_html=True,
            )

with tab2:
    render_overview_page()
