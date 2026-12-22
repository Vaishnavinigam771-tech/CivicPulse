"""CivicPulse dashboard (Streamlit). Run: streamlit run app.py
Reads dashboard_data/ticket_summary.csv (made by: python -m src.export_dashboard_data). Login required."""
import pandas as pd
import streamlit as st

from src.auth import check

st.set_page_config(page_title="CivicPulse", layout="wide")
st.markdown("<style>html,body,[class*='css']{font-size:20px}</style>", unsafe_allow_html=True)

if "user" not in st.session_state:
    st.title("CivicPulse: sign in")
    name = st.text_input("User")
    pw = st.text_input("Password", type="password")
    if st.button("Sign in"):
        found = check(name, pw)
        if found:
            st.session_state["user"] = found
            st.rerun()
        else:
            st.error("Wrong user or password")
    st.stop()
user = st.session_state["user"]


@st.cache_data
def load():
    return pd.read_csv("dashboard_data/ticket_summary.csv", parse_dates=["date"])


try:
    data = load()
except FileNotFoundError:
    st.error("Run: python -m src.export_dashboard_data")
    st.stop()

if "outage" not in data.columns:
    data["outage"] = 0
has_outage_log = bool(data.outage.sum())
if user["area"] != "ALL":
    data = data[data.area == user["area"]]
side = st.sidebar
side.write(f"Signed in: {user['name']} ({'all areas' if user['area'] == 'ALL' else user['area']})")
if side.button("Sign out"):
    del st.session_state["user"]
    st.rerun()
side.header("Filters")
lo, hi = data[data.opened > 0].date.min().date(), data.date.max().date()
dates = side.date_input("Dates", (lo, hi), min_value=lo, max_value=hi)
groups = side.multiselect("Category (issue group)", sorted(data.issue_group.unique()))
issues = side.multiselect("Issue type", sorted(data.issue.unique()))
areas = side.multiselect("Area", sorted(data.area.unique()))
mode = side.radio("Outage tickets", ["With all tickets", "Without outage tickets", "Only outage tickets"])
start, end = (dates if len(dates) == 2 else (lo, hi))

base = data
if groups: base = base[base.issue_group.isin(groups)]
if issues: base = base[base.issue.isin(issues)]
if areas: base = base[base.area.isin(areas)]
pool = base                                   # all tickets after the other filters, used for the with/without table
if mode == "Without outage tickets": base = base[base.outage == 0]
if mode == "Only outage tickets": base = base[base.outage == 1]
inrange = base[(base.date.dt.date >= start) & (base.date.dt.date <= end)]

st.title("Tarang Broadband: ticket volumes, backlog and service level")
total = int(inrange.opened.sum())
met, elig = int(inrange.sla_met.sum()), int(inrange.sla_eligible.sum())
backlog = int(base[base.date.dt.date <= end].opened.sum() - base[base.date.dt.date <= end].done.sum())
c = st.columns(3)
c[0].metric("Tickets opened", f"{total:,}")
c[1].metric("Met time allowed", f"{100 * met / elig:.1f}%" if elig else "n/a")
c[2].metric("Open at end of range", f"{backlog:,}")
st.caption("Time allowed is measured on tickets in RESOLVED status only (the clock stops at RESOLVED). "
           "Open = opened minus closed or resolved. Figures with an old open backlog are unconfirmed.")

st.subheader("With and without outage tickets")
if not has_outage_log:
    st.info("NOC outage log not loaded yet: no ticket is flagged as an outage ticket.")


def measures(df):
    up = df[df.date.dt.date <= end]
    ir = df[(df.date.dt.date >= start) & (df.date.dt.date <= end)]
    el = ir.sla_eligible.sum()
    return {"Tickets opened": int(ir.opened.sum()), "Open at end of range": int(up.opened.sum() - up.done.sum()),
            "Met time allowed %": round(100 * ir.sla_met.sum() / el, 1) if el else None}


wo, ot = measures(pool[pool.outage == 0]), measures(pool[pool.outage == 1])
wi = measures(pool)
st.table(pd.DataFrame({"With all tickets": wi, "Without outage tickets": wo, "Outage tickets only": ot}))
st.caption("Check: tickets with = tickets without + outage tickets. An outage ticket is created inside the NOC window "
           "for its area, start to end inclusive.")
st.subheader("Areas ranked by tickets opened")
rank = inrange.groupby("area").agg(tickets=("opened", "sum"), sla_eligible=("sla_eligible", "sum"), sla_met=("sla_met", "sum"))
bl = base[base.date.dt.date <= end].groupby("area").agg(o=("opened", "sum"), d=("done", "sum"))
rank["open_backlog"] = (bl.o - bl.d).reindex(rank.index).fillna(0).astype(int)
rank["share_%"] = (100 * rank.tickets / max(rank.tickets.sum(), 1)).round(1)
rank["met_time_%"] = (100 * rank.sla_met / rank.sla_eligible.where(rank.sla_eligible > 0)).round(1)
rank = rank.sort_values("tickets", ascending=False)
rank.insert(0, "rank", range(1, len(rank) + 1))
st.dataframe(rank[["rank", "tickets", "share_%", "met_time_%", "open_backlog"]], width="stretch")

st.subheader("Trend: tickets opened per day")
st.line_chart(inrange.groupby("date").opened.sum())
st.subheader("Trend: open backlog per day")
daily = base.groupby("date")[["opened", "done"]].sum().sort_index()
daily["backlog"] = (daily.opened - daily.done).cumsum()
st.line_chart(daily[(daily.index.date >= start) & (daily.index.date <= end)].backlog)
