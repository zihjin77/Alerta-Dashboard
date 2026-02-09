from typing import List, cast

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from src import db
from src.filters import DashboardFilters, TimeRange, build_filters_sql, filters_params
from src.queries import (
    GroupDimension,
    GroupQueryParams,
    TrendGranularity,
    TrendQueryParams,
    build_group_query,
    build_severity_counts_query,
    build_trend_query,
)

# Keep charts consistent with dark-only UI
COLOR_SEQUENCE = [
    "#4E89FF",  # primary
    "#22C55E",  # success
    "#F59E0B",  # warning
    "#EF4444",  # danger
    "#A78BFA",  # purple
    "#06B6D4",  # cyan
]


@st.cache_data(ttl=300)
def load_filter_options() -> tuple[List[str], List[str], List[str], str | None]:
    """Load filter options from DB."""
    try:
        # Use public.alerts as the source for filter options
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
        srv_rows = db.fetch_all(
            """
            SELECT DISTINCT unnest(service) as service
            FROM public.alerts
            ORDER BY service
            """
        )
        environments = [row["environment"] for row in env_rows]
        severities = [row["severity"] for row in sev_rows]
        services = [row["service"] for row in srv_rows if row["service"]]
        return environments, severities, services, None
    except Exception as e:
        return [], [], [], str(e)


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

        /* Hide Streamlit Toolbar and Decoration */
        div[data-testid="stToolbar"] {
            visibility: hidden !important;
            display: none !important;
        }
        div[data-testid="stDecoration"] {
            visibility: hidden !important;
            display: none !important;
        }
        div[data-testid="stStatusWidget"] {
            visibility: hidden !important;
            display: none !important;
        }
        #MainMenu {
            visibility: hidden !important;
            display: none !important;
        }
        /* Make header transparent but keep it visible so toggle button works */
        header[data-testid="stHeader"] {
            background: transparent !important;
            visibility: visible !important;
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


def metric_card_html(label: str, value: int, color: str, bg_color: str) -> str:
    return f"""
    <div style="
        background-color: {bg_color};
        border: 1px solid {color}30;
        border-left: 4px solid {color};
        border-radius: 6px;
        padding: 12px 16px;
        display: flex;
        flex-direction: column;
        gap: 4px;
        transition: transform 0.2s;
    ">
        <span style="
            color: rgba(255,255,255,0.6);
            font-size: 0.8rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        ">{label}</span>
        <span style="
            color: {color};
            font-size: 1.8rem;
            font-weight: 700;
            line-height: 1.1;
            font-family: 'Inter', sans-serif;
        ">{value:,}</span>
    </div>
    """


def render_overview_page():
    st.title("Overview - 告警概況")

    # Keep charts consistent with dark-only UI
    pio.templates.default = "plotly_dark"

    inject_filter_css()

    # Load filter options
    env_options, sev_options, srv_options, filter_opts_error = load_filter_options()

    if filter_opts_error:
        st.error(
            "無法讀取告警篩選選項（public.alerts）。\n\n"
            "請確認 DATABASE_URL 設定正確，且資料庫帳號具備 SELECT 權限。"
        )
        with st.expander("Details"):
            st.code(filter_opts_error)

    with st.expander("篩選 Filters", expanded=True):
        col_time, col_grain = st.columns(2)
        with col_time:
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
            ]
            selected_time_label = st.selectbox("時間範圍", time_options, index=8)
        with col_grain:
            grain = st.selectbox("時間粒度", options=["hour", "day"], index=1)

        col1, col2, col3 = st.columns(3)
        with col1:
            selected_envs = st.multiselect("Environment", env_options)
        with col2:
            selected_sevs = st.multiselect("Severity", sev_options)
        with col3:
            selected_excluded_services = st.multiselect("Exclude Service", srv_options)

        group_dim = st.selectbox("分組欄位", options=["resource", "service", "group", "severity", "status", "origin"], index=0)

    filters = DashboardFilters(
        time_range=TimeRange.from_label(selected_time_label),
        environments=selected_envs,
        severities=selected_sevs,
        excluded_services=selected_excluded_services,
    )

    filters_sql = build_filters_sql(filters.to_sql_conditions())
    params = filters_params(filters)
    params = {
        **params,
        "grain": str(grain),
        "limit": "10",
    }

    # --- Metric Cards Section ---
    severity_query = build_severity_counts_query(
        TrendQueryParams(
            start_ts=params["start_ts"],
            end_ts=params["end_ts"],
            grain=cast(TrendGranularity, grain),  # Required by dataclass but unused in this specific query
            filters_sql=filters_sql,
        )
    )
    severity_rows = db.fetch_all(severity_query, params)

    sev_counts = {row["severity"]: row["event_count"] for row in severity_rows}

    # Logic to map DB severities to requested High/Major/Average labels
    # Handling case-insensitivity just in case, though Alerta is usually lowercase
    sev_counts_lower = {k.lower(): v for k, v in sev_counts.items() if k}

    count_high = sev_counts_lower.get("critical", 0) + sev_counts_lower.get("high", 0)
    count_major = sev_counts_lower.get("major", 0)
    # Mapping minor/warning to "Average" as per requirements implies a mid-tier
    count_average = (
        sev_counts_lower.get("minor", 0) 
        + sev_counts_lower.get("warning", 0) 
        + sev_counts_lower.get("average", 0)
    )

    # Layout for cards
    m_col1, m_col2, m_col3 = st.columns(3)

    with m_col1:
        st.markdown(
            metric_card_html("High", count_high, "#EF4444", "rgba(239, 68, 68, 0.08)"), 
            unsafe_allow_html=True
        )
    with m_col2:
        st.markdown(
            metric_card_html("Major", count_major, "#F59E0B", "rgba(245, 158, 11, 0.08)"), 
            unsafe_allow_html=True
        )
    with m_col3:
        st.markdown(
            metric_card_html("Average", count_average, "#3B82F6", "rgba(59, 130, 246, 0.08)"), 
            unsafe_allow_html=True
        )

    st.markdown("<div style='margin-bottom: 1.5rem'></div>", unsafe_allow_html=True)
    # ----------------------------

    trend_query = build_trend_query(
        TrendQueryParams(
            start_ts=params["start_ts"],
            end_ts=params["end_ts"],
            grain=cast(TrendGranularity, grain),
            filters_sql=filters_sql,
            dimension=cast(GroupDimension, group_dim),
        )
    )
    trend_rows = db.fetch_all(trend_query, params)
    trend_df = pd.DataFrame(trend_rows)

    if not trend_df.empty:
        trend_df["bucket_start"] = pd.to_datetime(trend_df["bucket_start"])
        
        # Calculate Total per bucket for the Line Chart
        total_df = trend_df.groupby("bucket_start")["event_count"].sum().reset_index()
        
        fig = go.Figure()
        
        # 1. Stacked Bar Chart (Breakdown by Dimension)
        dims = sorted(trend_df["dim"].astype(str).unique())
        
        for i, dim_val in enumerate(dims):
            subset = trend_df[trend_df["dim"].astype(str) == dim_val]
            # Cycle through colors
            color = COLOR_SEQUENCE[i % len(COLOR_SEQUENCE)]
            
            fig.add_trace(go.Bar(
                x=subset["bucket_start"],
                y=subset["event_count"],
                name=dim_val,
                marker_color=color,
                opacity=0.8
            ))
            
        # 2. Line Chart (Total Count)
        fig.add_trace(go.Scatter(
            x=total_df["bucket_start"],
            y=total_df["event_count"],
            mode='lines+markers',
            name='Total',
            line=dict(color='white', width=3),
            marker=dict(size=6, color='white', symbol='circle')
        ))
        
        fig.update_layout(
            title="事件趨勢 (Total & Breakdown)",
            barmode='stack',
            xaxis_title="Time",
            yaxis_title="Event Count",
            hovermode="x unified",
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="right",
                x=1
            ),
            margin=dict(l=20, r=20, t=60, b=20),
        )
        
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("尚無事件資料")

    col1, col2 = st.columns(2)

    group_query = build_group_query(
        GroupQueryParams(
            start_ts=params["start_ts"],
            end_ts=params["end_ts"],
            dimension=cast(GroupDimension, group_dim),
            filters_sql=filters_sql,
            limit=10,
        )
    )
    group_rows = db.fetch_all(group_query, params)
    group_df = pd.DataFrame(group_rows)

    # Pie Chart Query (Fixed to "text" as per requirement)
    pie_query = build_group_query(
        GroupQueryParams(
            start_ts=params["start_ts"],
            end_ts=params["end_ts"],
            dimension="text",
            filters_sql=filters_sql,
            limit=10,
        )
    )
    pie_rows = db.fetch_all(pie_query, params)
    pie_df = pd.DataFrame(pie_rows)

    with col1:
        if not group_df.empty:
            bar_chart = px.bar(
                group_df,
                x="bucket",
                y="event_count",
                title=f"Top {group_dim}",
                color="bucket",
                color_discrete_sequence=COLOR_SEQUENCE,
            )
            st.plotly_chart(bar_chart, use_container_width=True)
        else:
            st.info("尚無分組資料")

    with col2:
        if not pie_df.empty:
            pie_chart = px.pie(
                pie_df,
                names="bucket",
                values="event_count",
                title="Event Distribution",
                color_discrete_sequence=COLOR_SEQUENCE,
            )
            pie_chart.update_traces(textposition='inside', textinfo='percent')
            st.plotly_chart(pie_chart, use_container_width=True)
        else:
            st.info("尚無分佈資料")
