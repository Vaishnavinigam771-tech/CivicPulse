
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "civicpulse_dashboard.duckdb"

st.set_page_config(
    page_title="CivicPulse | Service Analytics",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
.stApp {
    background-color: #F1F5F9;
}
.block-container {
    padding-top: 2rem;
    padding-bottom: 2rem;
}
[data-testid="stSidebar"] {
    background-color: #142D4E !important;
}
[data-testid="stSidebar"],
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3 {
    color: #FFFFFF !important;
}
[data-testid="stSidebar"] [data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
}
[data-testid="stSidebar"] [data-baseweb="select"] span {
    color: #142D4E !important;
}
[data-testid="stSidebar"] input {
    background-color: #FFFFFF !important;
    color: #142D4E !important;
}
[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3 {
    color: #142D4E !important;
    font-weight: 800 !important;
}
[data-testid="stMain"] p,
[data-testid="stMain"] label {
    color: #475569 !important;
}
[data-testid="stMetric"] {
    background-color: #FFFFFF;
    border: 1px solid #DCE5EF;
    padding: 20px;
    border-radius: 12px;
    box-shadow: 0 2px 8px rgba(20, 45, 78, 0.05);
}
[data-testid="stMetricLabel"] {
    color: #64748B !important;
}
[data-testid="stMetricValue"] {
    color: #087F8C !important;
    font-weight: 800 !important;
}
div[data-testid="stDataFrame"] {
    border: 1px solid #DCE5EF;
    border-radius: 10px;
}
[data-testid="stMain"] .stSelectbox label,
[data-testid="stMain"] .stMultiSelect label,
[data-testid="stMain"] .stDateInput label {
    color: #142D4E !important;
    font-weight: 700 !important;
}
[data-testid="stMain"] [data-baseweb="select"] > div {
    background-color: #FFFFFF;
    border-color: #CBD5E1;
    border-radius: 8px;
}
.stButton button {
    background-color: #087F8C;
    color: #FFFFFF !important;
    border: none;
    border-radius: 8px;
    font-weight: 600;
}
.stButton button:hover {
    background-color: #066873;
    color: #FFFFFF !important;
}
hr {
    border-color: #DCE5EF;
}
[data-testid="stExpander"] {
    background-color: #FFFFFF;
    border: 1px solid #DCE5EF;
    border-radius: 10px;
}
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=60)
def load_database():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    con = duckdb.connect(str(DB_PATH), read_only=True)

    try:
        tables = con.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'main'
        """).df()["table_name"].tolist()

        if "fact_tickets" not in tables:
            raise ValueError("fact_tickets table is missing.")

        tickets = con.execute(
            "SELECT * FROM fact_tickets"
        ).df()

        audit = {}

        audit_names = [
            "ticket_source_rows",
            "ingestion_run_log",
            "rejected_rows",
            "data_quality_flags",
            "fact_daily_ticket_metrics",
            "dim_area",
            "dim_category",
            "dim_calendar"
        ]

        for table in audit_names:
            if table in tables:
                audit[table] = con.execute(
                    f'SELECT * FROM "{table}"'
                ).df()

        return tickets, audit

    finally:
        con.close()


def find_column(data, candidates):
    lookup = {
        str(column).upper(): column
        for column in data.columns
    }

    for candidate in candidates:
        if candidate.upper() in lookup:
            return lookup[candidate.upper()]

    return None


def get_numeric(data, candidates):
    column = find_column(data, candidates)

    if column is None:
        return pd.Series(float("nan"), index=data.index)

    return pd.to_numeric(
        data[column],
        errors="coerce"
    )


def get_dates(data, candidates):
    column = find_column(data, candidates)

    if column is None:
        return pd.Series(
            pd.NaT,
            index=data.index,
            dtype="datetime64[ns]"
        )

    return pd.to_datetime(
        data[column],
        errors="coerce"
    )


def get_text(data, candidates, default="Unknown"):
    column = find_column(data, candidates)

    if column is None:
        return pd.Series(
            default,
            index=data.index,
            dtype="object"
        )

    return (
        data[column]
        .fillna(default)
        .astype(str)
        .str.strip()
        .replace("", default)
    )


def get_boolean(data, candidates):
    column = find_column(data, candidates)

    if column is None:
        return pd.Series(
            pd.NA,
            index=data.index,
            dtype="boolean"
        )

    values = data[column]

    if pd.api.types.is_bool_dtype(values):
        return values.astype("boolean")

    mapped = (
        values.astype("string")
        .str.strip()
        .str.upper()
        .map({
            "TRUE": True,
            "FALSE": False,
            "1": True,
            "0": False,
            "YES": True,
            "NO": False,
            "Y": True,
            "N": False
        })
    )

    return mapped.astype("boolean")


def calculate_repeat_flags(data):
    saved_flag = find_column(data, ["REPEAT_FLAG"])

    if saved_flag:
        return get_boolean(data, ["REPEAT_FLAG"])

    result = pd.Series(
        pd.NA,
        index=data.index,
        dtype="boolean"
    )

    customer_col = find_column(data, ["CUST_ID"])
    group_col = find_column(data, ["ISSUE_GROUP"])
    date_col = find_column(data, ["CREATED_DATE"])
    eligible_col = find_column(data, ["IS_REPEAT_ELIGIBLE"])

    if not all([
        customer_col,
        group_col,
        date_col,
        eligible_col
    ]):
        return result

    eligible = (
        get_boolean(data, [eligible_col])
        .fillna(False)
        .astype(bool)
    )

    customers = (
        data[customer_col]
        .astype("string")
        .str.strip()
    )

    groups = (
        data[group_col]
        .astype("string")
        .str.strip()
    )

    dates = pd.to_datetime(
        data[date_col],
        errors="coerce"
    )

    valid = (
        eligible
        & customers.notna()
        & customers.ne("").fillna(False)
        & groups.notna()
        & groups.ne("").fillna(False)
        & dates.notna()
    )

    result.loc[eligible] = False

    repeat_data = pd.DataFrame({
        "_customer": customers,
        "_group": groups,
        "_date": dates
    }, index=data.index)

    repeat_data = repeat_data.loc[valid].sort_values(
        ["_customer", "_group", "_date"],
        kind="stable"
    )

    previous_dates = repeat_data.groupby(
        ["_customer", "_group"],
        dropna=True
    )["_date"].shift(1)

    day_gap = (
        repeat_data["_date"] - previous_dates
    ).dt.total_seconds() / 86400

    repeat_values = (
        previous_dates.notna()
        & day_gap.ge(0)
        & day_gap.le(7)
    )

    result.loc[repeat_data.index] = (
        repeat_values.to_numpy(dtype=bool)
    )

    return result


def metric_card(label, value, help_text=None):
    st.metric(
        label,
        value,
        help=help_text
    )


def section_title(title, description=None):
    st.subheader(title)

    if description:
        st.caption(description)


def show_bar(data, x, y, horizontal=False):
    if data.empty:
        st.info("No data available for this selection.")
        return

    chart_data = data[[x, y]].copy()
    chart_data = chart_data.set_index(x)

    st.bar_chart(
        chart_data,
        horizontal=horizontal
    )


def show_monthly_trend(data, metric, title):
    section_title(title)

    if data.empty:
        st.info("No trend data available.")
        return

    monthly = (
        data.groupby("REPORT_MONTH", as_index=False)[metric]
        .sum()
        .sort_values("REPORT_MONTH")
    )

    if not monthly.empty:
        st.line_chart(
            monthly.set_index("REPORT_MONTH")[metric]
        )
    else:
        st.info("No trend data available.")


def latest_monthly_runs(runs):
    if runs.empty:
        return runs

    month_col = find_column(
        runs,
        ["REPORTING_MONTH"]
    )

    completed_col = find_column(
        runs,
        ["RUN_COMPLETED_AT"]
    )

    status_col = find_column(
        runs,
        ["RUN_STATUS"]
    )

    if month_col is None:
        return runs

    result = runs.copy()

    if status_col:
        successful = result[
            result[status_col]
            .astype(str)
            .str.upper()
            .isin(["SUCCESS", "COMPLETED"])
        ]

        if not successful.empty:
            result = successful

    if completed_col:
        result[completed_col] = pd.to_datetime(
            result[completed_col],
            errors="coerce"
        )

        result = result.sort_values(
            completed_col
        )

    return result.drop_duplicates(
        month_col,
        keep="last"
    )


def aggregate_audit_counts(data, group_candidates, count_candidates, output_name):
    group_col = find_column(data, group_candidates)
    count_col = find_column(data, count_candidates)

    if data.empty or group_col is None:
        return pd.DataFrame(columns=[output_name, "Rows"])

    if count_col:
        result = (
            data.groupby(group_col, dropna=False)[count_col]
            .sum()
            .reset_index()
        )

        result.columns = [output_name, "Rows"]

    else:
        result = (
            data.groupby(group_col, dropna=False)
            .size()
            .reset_index(name="Rows")
        )

        result = result.rename(
            columns={group_col: output_name}
        )

    return result.sort_values(
        "Rows",
        ascending=False
    )


try:
    tickets, audit = load_database()

except Exception as error:
    st.error(f"Database loading failed: {error}")
    st.stop()


if tickets.empty:
    st.warning("No canonical ticket records found.")
    st.stop()


df = tickets.copy()

df["REPORT_DATE"] = get_dates(
    df,
    [
        "CREATED_DATE",
        "CREATED_TS",
        "CREATED_AT",
        "CREATED"
    ]
).dt.normalize()

df = df[
    df["REPORT_DATE"].notna()
].copy()

if df.empty:
    st.error("No valid ticket creation dates are available.")
    st.stop()


df["REPORT_MONTH"] = (
    df["REPORT_DATE"]
    .dt.to_period("M")
    .astype(str)
)

df["AREA_REPORT"] = get_text(
    df,
    [
        "AREA_STANDARDIZED",
        "AREA_NORMALIZED",
        "NORMALIZED_AREA",
        "AREA"
    ]
)

df["CATEGORY_REPORT"] = get_text(
    df,
    [
        "ISSUE_GROUP",
        "REPEAT_GROUP",
        "REPEAT_CATEGORY",
        "STANDARDIZED_ISSUE",
        "ISSUE_NORMALIZED",
        "ISSUE"
    ]
)

df["STATUS_REPORT"] = get_text(
    df,
    [
        "STATE_NORMALIZED",
        "STATE_STANDARDIZED",
        "NORMALIZED_STATE",
        "STATE"
    ]
)

df["CHANNEL_REPORT"] = get_text(
    df,
    [
        "VIA_NORMALIZED",
        "VIA_STANDARDIZED",
        "NORMALIZED_VIA",
        "VIA"
    ]
)

df["PLAN_REPORT"] = get_text(
    df,
    [
        "PLAN_STANDARDIZED",
        "PLAN_NORMALIZED",
        "NORMALIZED_PLAN",
        "PLAN"
    ]
)

df["IS_RESOLVED_REPORT"] = get_boolean(
    df,
    ["IS_RESOLVED"]
).fillna(False)

df["RESOLUTION_HOURS_REPORT"] = get_numeric(
    df,
    ["RESOLUTION_HOURS"]
)

df["RESOLVED_DATE_REPORT"] = get_dates(
    df,
    ["RESOLVED_DATE"]
)

df["RESOLUTION_MEASURABLE"] = (
    df["IS_RESOLVED_REPORT"]
    & df["RESOLVED_DATE_REPORT"].notna()
    & df["RESOLUTION_HOURS_REPORT"].notna()
    & df["RESOLUTION_HOURS_REPORT"].ge(0)
)

df["REPEAT_ELIGIBLE_REPORT"] = get_boolean(
    df,
    ["IS_REPEAT_ELIGIBLE"]
).fillna(False)

df["REPEAT_FLAG_REPORT"] = calculate_repeat_flags(df)

df["TICKET_COUNT"] = 1


st.sidebar.title("📡 CivicPulse")
st.sidebar.caption(
    "Tarang Broadband | Service Analytics"
)
st.sidebar.divider()

page = st.sidebar.radio(
    "NAVIGATION",
    [
        "Executive Overview",
        "Ticket Performance",
        "Area Performance",
        "Repeat Complaints",
        "Data Quality & Audit"
    ]
)

st.sidebar.divider()
st.sidebar.caption("DATA FILTERS")

min_date = df["REPORT_DATE"].min().date()
max_date = df["REPORT_DATE"].max().date()

date_range = st.sidebar.date_input(
    "Reporting period",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

if isinstance(date_range, (tuple, list)):
    if len(date_range) == 2:
        start_date, end_date = date_range
    elif len(date_range) == 1:
        start_date = end_date = date_range[0]
    else:
        start_date, end_date = min_date, max_date
else:
    start_date = end_date = date_range

areas = sorted(
    df["AREA_REPORT"].dropna().unique().tolist()
)

categories = sorted(
    df["CATEGORY_REPORT"].dropna().unique().tolist()
)

statuses = sorted(
    df["STATUS_REPORT"].dropna().unique().tolist()
)

selected_areas = st.sidebar.multiselect(
    "Area",
    areas,
    default=areas
)

selected_categories = st.sidebar.multiselect(
    "Issue category",
    categories,
    default=categories
)

selected_statuses = st.sidebar.multiselect(
    "Ticket status",
    statuses,
    default=statuses
)

filtered = df[
    (df["REPORT_DATE"].dt.date >= start_date)
    & (df["REPORT_DATE"].dt.date <= end_date)
    & (df["AREA_REPORT"].isin(selected_areas))
    & (df["CATEGORY_REPORT"].isin(selected_categories))
    & (df["STATUS_REPORT"].isin(selected_statuses))
].copy()


st.title("📡 CivicPulse Service Analytics")
st.caption(
    "Operational intelligence for broadband support services"
)
st.caption(
    f"Reporting period: {start_date} to {end_date}"
)
st.divider()


if page == "Executive Overview":

    section_title(
        "Executive Overview",
        "High-level indicators for customer support operations."
    )

    total = len(filtered)

    resolved_status_count = int(
        filtered["IS_RESOLVED_REPORT"].sum()
    )

    measurable_resolution = filtered.loc[
        filtered["RESOLUTION_MEASURABLE"],
        "RESOLUTION_HOURS_REPORT"
    ]

    without_resolution_time = int(
        (
            filtered["IS_RESOLVED_REPORT"]
            & filtered["RESOLUTION_HOURS_REPORT"].isna()
        ).sum()
    )

    median_resolution = measurable_resolution.median()
    p90_resolution = measurable_resolution.quantile(0.90)

    c1, c2, c3 = st.columns(3)

    with c1:
        metric_card(
            "Total Tickets",
            f"{total:,}"
        )

    with c2:
        metric_card(
            "Resolved Status Records",
            f"{resolved_status_count:,}"
        )

    with c3:
        metric_card(
            "Without Resolution Time",
            f"{without_resolution_time:,}",
            "Resolved-status records without a recorded resolution duration. This is not open backlog."
        )

    c1, c2 = st.columns(2)

    with c1:
        metric_card(
            "Median Resolution",
            f"{median_resolution:.2f} hrs"
            if pd.notna(median_resolution)
            else "N/A"
        )

    with c2:
        metric_card(
            "P90 Resolution",
            f"{p90_resolution:.2f} hrs"
            if pd.notna(p90_resolution)
            else "N/A"
        )

    st.caption(
        "Resolution metrics are calculated only for resolved tickets "
        "with valid resolution dates and non-negative resolution durations."
    )

    st.caption(
        "Open backlog is not displayed because reliable historical backlog "
        "cannot be derived from the available ticket fields."
    )

    st.divider()

    left, right = st.columns(2)

    with left:
        show_monthly_trend(
            filtered,
            "TICKET_COUNT",
            "Monthly Ticket Volume"
        )

    with right:
        section_title("Category Distribution")

        category_data = (
            filtered.groupby("CATEGORY_REPORT")
            .size()
            .reset_index(name="Tickets")
            .sort_values("Tickets", ascending=False)
        )

        show_bar(
            category_data,
            "CATEGORY_REPORT",
            "Tickets",
            horizontal=True
        )

    left, right = st.columns(2)

    with left:
        section_title("Ticket Status Distribution")

        status_data = (
            filtered.groupby("STATUS_REPORT")
            .size()
            .reset_index(name="Tickets")
        )

        show_bar(
            status_data,
            "STATUS_REPORT",
            "Tickets"
        )

    with right:
        section_title("Area-wise Ticket Distribution")

        area_data = (
            filtered.groupby("AREA_REPORT")
            .size()
            .reset_index(name="Tickets")
            .sort_values("Tickets", ascending=False)
        )

        show_bar(
            area_data,
            "AREA_REPORT",
            "Tickets",
            horizontal=True
        )


elif page == "Ticket Performance":

    section_title(
        "Ticket Performance",
        "Volume, complaint types, channels and operational trends."
    )

    total = len(filtered)

    active_days = max(
        filtered["REPORT_DATE"].nunique(),
        1
    )

    average_daily = total / active_days

    c1, c2, c3 = st.columns(3)

    with c1:
        metric_card(
            "Total Tickets",
            f"{total:,}"
        )

    with c2:
        metric_card(
            "Average Tickets per Active Day",
            f"{average_daily:.1f}"
        )

    with c3:
        metric_card(
            "Unique Complaint Categories",
            f"{filtered['CATEGORY_REPORT'].nunique():,}"
        )

    st.divider()

    show_monthly_trend(
        filtered,
        "TICKET_COUNT",
        "Monthly Ticket Trend"
    )

    daily = (
        filtered.groupby("REPORT_DATE")
        .size()
        .reset_index(name="Tickets")
        .sort_values("REPORT_DATE")
    )

    section_title("Daily Ticket Trend")

    if not daily.empty:

        daily_chart = alt.Chart(daily).mark_line(
            point=False
        ).encode(
            x=alt.X(
                "REPORT_DATE:T",
                title="Date",
                axis=alt.Axis(
                    format="%b %Y",
                    tickCount=12,
                    labelAngle=-45
                )
            ),
            y=alt.Y(
                "Tickets:Q",
                title="Daily Tickets"
            ),
            tooltip=[
                alt.Tooltip(
                    "REPORT_DATE:T",
                    title="Date",
                    format="%d %b %Y"
                ),
                alt.Tooltip(
                    "Tickets:Q",
                    title="Tickets"
                )
            ]
        ).properties(
            height=350
        )

        st.altair_chart(
            daily_chart,
            use_container_width=True
        )

    else:
        st.info("No daily ticket data available.")

    left, right = st.columns(2)

    with left:
        section_title("Top Complaint Categories")

        issue_data = (
            filtered.groupby("CATEGORY_REPORT")
            .size()
            .reset_index(name="Tickets")
            .sort_values("Tickets", ascending=False)
        )

        show_bar(
            issue_data.head(10),
            "CATEGORY_REPORT",
            "Tickets",
            horizontal=True
        )

    with right:
        section_title("Channel-wise Distribution")

        channel_data = (
            filtered.groupby("CHANNEL_REPORT")
            .size()
            .reset_index(name="Tickets")
        )

        show_bar(
            channel_data,
            "CHANNEL_REPORT",
            "Tickets"
        )

    section_title("Category Performance Table")

    st.dataframe(
        issue_data,
        use_container_width=True,
        hide_index=True
    )


elif page == "Area Performance":

    section_title(
        "Area Performance",
        "Compare ticket volumes and resolution performance across service areas."
    )

    area_performance = (
        filtered.groupby("AREA_REPORT")
        .agg(
            Total_Tickets=("TICKET_COUNT", "sum"),
            Measurable_Resolutions=(
                "RESOLUTION_MEASURABLE",
                "sum"
            )
        )
        .reset_index()
    )

    resolution_by_area = (
        filtered[
            filtered["RESOLUTION_MEASURABLE"]
        ]
        .groupby("AREA_REPORT")[
            "RESOLUTION_HOURS_REPORT"
        ]
        .agg(
            Median_Resolution="median",
            Average_Resolution="mean"
        )
        .reset_index()
    )

    area_performance = (
        area_performance
        .merge(
            resolution_by_area,
            on="AREA_REPORT",
            how="left"
        )
        .sort_values(
            "Total_Tickets",
            ascending=False
        )
    )

    top_area = (
        area_performance.iloc[0]["AREA_REPORT"]
        if not area_performance.empty
        else "N/A"
    )

    c1, c2, c3 = st.columns(3)

    with c1:
        metric_card(
            "Areas Covered",
            f"{len(area_performance):,}"
        )

    with c2:
        metric_card(
            "Highest Volume Area",
            top_area
        )

    with c3:
        metric_card(
            "Total Tickets",
            f"{len(filtered):,}"
        )

    st.divider()

    left, right = st.columns(2)

    with left:
        section_title("Area-wise Ticket Volume")

        show_bar(
            area_performance,
            "AREA_REPORT",
            "Total_Tickets",
            horizontal=True
        )

    with right:
        section_title("Median Resolution by Area")

        resolution_data = (
            area_performance
            .dropna(subset=["Median_Resolution"])
            .sort_values(
                "Median_Resolution",
                ascending=False
            )
        )

        show_bar(
            resolution_data,
            "AREA_REPORT",
            "Median_Resolution",
            horizontal=True
        )

    section_title("Area Performance Ranking")

    display_area = area_performance.copy()

    display_area["Median_Resolution"] = (
        display_area["Median_Resolution"].round(2)
    )

    display_area["Average_Resolution"] = (
        display_area["Average_Resolution"].round(2)
    )

    st.dataframe(
        display_area,
        use_container_width=True,
        hide_index=True
    )

    left, right = st.columns(2)

    with left:
        section_title("Complaint Categories by Area")

        area_category = (
            filtered.groupby([
                "AREA_REPORT",
                "CATEGORY_REPORT"
            ])
            .size()
            .reset_index(name="Tickets")
            .sort_values(
                "Tickets",
                ascending=False
            )
        )

        st.dataframe(
            area_category.head(20),
            use_container_width=True,
            hide_index=True
        )

    with right:
        section_title("Area and Category Comparison")

        pivot = pd.pivot_table(
            filtered,
            index="AREA_REPORT",
            columns="CATEGORY_REPORT",
            values="TICKET_COUNT",
            aggfunc="sum",
            fill_value=0
        )

        st.dataframe(
            pivot,
            use_container_width=True
        )


elif page == "Repeat Complaints":

    section_title(
        "Repeat Complaint Analysis",
        "Repeat means the same customer reports the same issue group again within an inclusive 7-day window."
    )

    repeat_eligible = (
        filtered["REPEAT_ELIGIBLE_REPORT"]
        .fillna(False)
    )

    repeat_rows = filtered[
        repeat_eligible
        & filtered["REPEAT_FLAG_REPORT"].eq(True)
    ]

    eligible_count = int(
        repeat_eligible.sum()
    )

    repeat_count = len(repeat_rows)

    repeat_rate = (
        repeat_count / eligible_count * 100
        if eligible_count
        else None
    )

    c1, c2, c3 = st.columns(3)

    with c1:
        metric_card(
            "Repeat Complaints",
            f"{repeat_count:,}"
        )

    with c2:
        metric_card(
            "Repeat Eligible Tickets",
            f"{eligible_count:,}"
        )

    with c3:
        metric_card(
            "Repeat Rate",
            f"{repeat_rate:.2f}%"
            if repeat_rate is not None
            else "N/A"
        )

    st.caption(
        "Repeat flags are calculated across the complete dataset before "
        "the dashboard filters are applied. Records without customer IDs "
        "are excluded from repeat eligibility."
    )

    st.divider()

    if eligible_count == 0:

        st.warning(
            "No repeat-eligible tickets are available for this selection."
        )

    else:

        left, right = st.columns(2)

        with left:
            section_title("Repeat Complaints by Area")

            area_repeat = (
                repeat_rows.groupby("AREA_REPORT")
                .size()
                .reset_index(name="Repeat_Tickets")
                .sort_values(
                    "Repeat_Tickets",
                    ascending=False
                )
            )

            show_bar(
                area_repeat,
                "AREA_REPORT",
                "Repeat_Tickets",
                horizontal=True
            )

        with right:
            section_title("Repeat Complaints by Category")

            category_repeat = (
                repeat_rows.groupby("CATEGORY_REPORT")
                .size()
                .reset_index(name="Repeat_Tickets")
                .sort_values(
                    "Repeat_Tickets",
                    ascending=False
                )
            )

            show_bar(
                category_repeat.head(10),
                "CATEGORY_REPORT",
                "Repeat_Tickets",
                horizontal=True
            )

        section_title("Monthly Repeat Complaint Trend")

        repeat_monthly = (
            repeat_rows.groupby("REPORT_MONTH")
            .size()
            .reset_index(name="Repeat_Tickets")
            .sort_values("REPORT_MONTH")
        )

        if not repeat_monthly.empty:

            st.line_chart(
                repeat_monthly.set_index(
                    "REPORT_MONTH"
                )["Repeat_Tickets"]
            )

        else:
            st.info(
                "No repeat complaints found for this selection."
            )

        section_title("Repeat Complaint Summary")

        st.dataframe(
            area_repeat,
            use_container_width=True,
            hide_index=True
        )


elif page == "Data Quality & Audit":

    section_title(
        "Data Quality & Audit",
        "Aggregated ingestion, row reconciliation, rejected records and quality flags."
    )

    source = audit.get(
        "ticket_source_rows",
        pd.DataFrame()
    ).copy()

    rejected = audit.get(
        "rejected_rows",
        pd.DataFrame()
    ).copy()

    runs = audit.get(
        "ingestion_run_log",
        pd.DataFrame()
    ).copy()

    flags = audit.get(
        "data_quality_flags",
        pd.DataFrame()
    ).copy()

    monthly_runs = latest_monthly_runs(runs)

    disposition_col = find_column(
        source,
        ["DISPOSITION"]
    )

    source_count_col = find_column(
        source,
        ["RECORD_COUNT"]
    )

    if (
        not source.empty
        and disposition_col
        and source_count_col
    ):
        source[disposition_col] = (
            source[disposition_col]
            .fillna("UNKNOWN")
            .astype(str)
            .str.upper()
            .str.strip()
        )

        dispositions = (
            source.groupby(disposition_col)[source_count_col]
            .sum()
        )

        rows_read = int(dispositions.sum())

        canonical = int(
            dispositions.get("CANONICAL_LOADED", 0)
        )

        duplicates = int(
            dispositions.get("DUPLICATE_SUPPRESSED", 0)
        )

        quarantined = int(
            dispositions.get("QUARANTINED", 0)
        )

        excluded = int(
            dispositions.get("BUSINESS_EXCLUDED", 0)
        )

    else:
        rows_read_col = find_column(
            monthly_runs,
            ["ROWS_READ"]
        )

        loaded_col = find_column(
            monthly_runs,
            ["ROWS_CANONICAL_LOADED"]
        )

        duplicate_col = find_column(
            monthly_runs,
            ["ROWS_DUPLICATE_SUPPRESSED"]
        )

        quarantine_col = find_column(
            monthly_runs,
            ["ROWS_QUARANTINED"]
        )

        excluded_col = find_column(
            monthly_runs,
            ["ROWS_BUSINESS_EXCLUDED"]
        )

        rows_read = (
            int(monthly_runs[rows_read_col].fillna(0).sum())
            if rows_read_col else 0
        )

        canonical = (
            int(monthly_runs[loaded_col].fillna(0).sum())
            if loaded_col else 0
        )

        duplicates = (
            int(monthly_runs[duplicate_col].fillna(0).sum())
            if duplicate_col else 0
        )

        quarantined = (
            int(monthly_runs[quarantine_col].fillna(0).sum())
            if quarantine_col else 0
        )

        excluded = (
            int(monthly_runs[excluded_col].fillna(0).sum())
            if excluded_col else 0
        )

        dispositions = pd.Series({
            "CANONICAL_LOADED": canonical,
            "DUPLICATE_SUPPRESSED": duplicates,
            "QUARANTINED": quarantined,
            "BUSINESS_EXCLUDED": excluded
        })

    flag_count_col = find_column(
        flags,
        ["AFFECTED_ROWS"]
    )

    if flag_count_col:
        total_flags = int(
            pd.to_numeric(
                flags[flag_count_col],
                errors="coerce"
            ).fillna(0).sum()
        )
    else:
        total_flags = len(flags)

    c1, c2, c3 = st.columns(3)

    with c1:
        metric_card(
            "Source Rows",
            f"{rows_read:,}"
        )

    with c2:
        metric_card(
            "Canonical Loaded",
            f"{canonical:,}"
        )

    with c3:
        metric_card(
            "Quarantined",
            f"{quarantined:,}"
        )

    c1, c2, c3 = st.columns(3)

    with c1:
        metric_card(
            "Duplicates Suppressed",
            f"{duplicates:,}"
        )

    with c2:
        metric_card(
            "Business Excluded",
            f"{excluded:,}"
        )

    with c3:
        metric_card(
            "Data Quality Flag Occurrences",
            f"{total_flags:,}"
        )

    st.divider()

    left, right = st.columns(2)

    with left:
        section_title("Source Row Disposition")

        if not dispositions.empty:

            disposition_df = (
                dispositions.rename_axis("Disposition")
                .reset_index(name="Rows")
            )

            show_bar(
                disposition_df,
                "Disposition",
                "Rows"
            )

        else:
            st.info(
                "Source disposition information unavailable."
            )

    with right:
        section_title("Row Reconciliation")

        reconciliation = pd.DataFrame({
            "Metric": [
                "Source Rows Read",
                "Canonical Loaded",
                "Duplicate Suppressed",
                "Quarantined",
                "Business Excluded"
            ],
            "Rows": [
                rows_read,
                canonical,
                duplicates,
                quarantined,
                excluded
            ]
        })

        st.dataframe(
            reconciliation,
            use_container_width=True,
            hide_index=True
        )

        accounted = (
            canonical
            + duplicates
            + quarantined
            + excluded
        )

        if rows_read > 0 and rows_read == accounted:

            st.success(
                "Source row reconciliation passed."
            )

        elif rows_read > 0:

            st.warning(
                f"Reconciliation difference: {rows_read - accounted} rows."
            )

        else:

            st.info(
                "Reconciliation cannot be verified from the available audit data."
            )

    st.divider()

    section_title("Monthly Ingestion Summary")

    if not monthly_runs.empty:

        display_runs = monthly_runs.copy()

        internal_columns = [
            "INGESTION_RUN_ID",
            "SOURCE_FILE",
            "SOURCE_TIMEZONE",
            "TIMESTAMP_ADJUSTMENT_MINUTES",
            "RUN_STARTED_AT",
            "RUN_COMPLETED_AT"
        ]

        display_runs = display_runs.drop(
            columns=[
                column
                for column in display_runs.columns
                if str(column).upper() in internal_columns
            ],
            errors="ignore"
        )

        st.dataframe(
            display_runs,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info(
            "No successful monthly ingestion runs found."
        )

    section_title("Data Quality Flag Summary")

    flag_col = find_column(
        flags,
        ["FLAG_CODE"]
    )

    if flag_col and not flags.empty:

        if flag_count_col:
            flag_summary = (
                flags.groupby(flag_col)[flag_count_col]
                .sum()
                .reset_index(name="Occurrences")
                .sort_values(
                    "Occurrences",
                    ascending=False
                )
            )
        else:
            flag_summary = (
                flags.groupby(flag_col)
                .size()
                .reset_index(name="Occurrences")
                .sort_values(
                    "Occurrences",
                    ascending=False
                )
            )

        show_bar(
            flag_summary,
            flag_col,
            "Occurrences",
            horizontal=True
        )

        st.dataframe(
            flag_summary,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info(
            "No data quality flags found."
        )

    section_title("Rejected Rows Summary")

    reason_col = find_column(
        rejected,
        [
            "REASON_CODE",
            "REASON",
            "REASON_DETAIL",
            "DISPOSITION"
        ]
    )

    rejected_count_col = find_column(
        rejected,
        ["RECORD_COUNT"]
    )

    if reason_col and not rejected.empty:

        if rejected_count_col:
            rejected_summary = (
                rejected.groupby(reason_col)[rejected_count_col]
                .sum()
                .reset_index(name="Rows")
                .sort_values(
                    "Rows",
                    ascending=False
                )
            )
        else:
            rejected_summary = (
                rejected.groupby(reason_col)
                .size()
                .reset_index(name="Rows")
                .sort_values(
                    "Rows",
                    ascending=False
                )
            )

        st.dataframe(
            rejected_summary,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info(
            "No rejected records found."
        )


st.divider()

st.caption(
    "CivicPulse | Tarang Broadband Private Limited | Service Analytics Platform"
)
