from datetime import date

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Northstar analytics",
    page_icon=":material/monitoring:",
    layout="wide",
)


@st.cache_data

def demo_data() -> pd.DataFrame:
    end = date.today()
    dates = pd.date_range(end=end, periods=30, freq="D")
    return pd.DataFrame(
        {
            "Date": dates,
            "Visitors": [4200, 4380, 4510, 4460, 4720, 4890, 5010, 4980, 5260, 5390,
                         5310, 5580, 5710, 5840, 5790, 6020, 6150, 6280, 6210, 6470,
                         6600, 6720, 6650, 6910, 7040, 7180, 7110, 7350, 7490, 7620],
            "Conversions": [248, 265, 272, 268, 281, 292, 305, 301, 318, 326,
                             321, 338, 347, 356, 351, 365, 372, 381, 376, 392,
                             399, 407, 402, 419, 426, 435, 431, 446, 454, 463],
        }
    )


with st.sidebar:
    st.title("Northstar")
    st.caption("Demo workspace")
    st.button("Overview", icon=":material/dashboard:", type="primary", width="stretch")
    st.button("Customers", icon=":material/group:", width="stretch")
    st.button("Campaigns", icon=":material/campaign:", width="stretch")
    st.space("small")
    st.caption("Workspace")
    st.write("**Acme, Inc.**")


st.title("Performance overview", icon=":material/monitoring:")
st.caption("A concise view of growth across your key business signals")

period = st.segmented_control(
    "Time period",
    ["7 days", "30 days", "Quarter"],
    default="30 days",
    selection_mode="single",
)

full_data = demo_data()
period_days = {"7 days": 7, "30 days": 30, "Quarter": 30}[period]
trend = full_data.tail(period_days)

with st.container(horizontal=True):
    st.metric(
        "Visitors",
        "7.62K",
        "+8.4%",
        delta_description="vs previous period",
        border=True,
        chart_data=trend["Visitors"].tolist(),
        chart_type="area",
    )
    st.metric(
        "Conversions",
        "463",
        "+6.1%",
        delta_description="vs previous period",
        border=True,
        chart_data=trend["Conversions"].tolist(),
        chart_type="line",
    )
    st.metric(
        "Conversion rate",
        "6.08%",
        "+0.4%",
        delta_description="vs previous period",
        border=True,
        chart_data=[5.6, 5.7, 5.8, 5.9, 5.8, 6.0, 6.08],
        chart_type="bar",
    )
    st.metric(
        "Avg. order value",
        "$84.20",
        "+3.2%",
        delta_description="vs previous period",
        border=True,
        chart_data=[79, 80, 81, 80, 82, 83, 84.2],
        chart_type="line",
    )

st.space("medium")

left, right = st.columns([2, 1])

with left:
    with st.container(border=True):
        st.subheader("Visitor trend", icon=":material/show_chart:")
        st.caption("Daily unique visitors")
        st.line_chart(
            trend,
            x="Date",
            y="Visitors",
            alt="Visitor trend over the selected period, ending at 7,620 daily visitors",
            height=300,
        )

with right:
    with st.container(border=True):
        st.subheader("Traffic sources", icon=":material/pie_chart:")
        st.caption("Share of total visits")
        sources = pd.DataFrame(
            {"Channel": ["Organic", "Direct", "Social", "Referral", "Email"],
             "Visitors": [42, 24, 16, 11, 7]}
        )
        st.bar_chart(
            sources,
            x="Channel",
            y="Visitors",
            horizontal=True,
            alt="Traffic source share: organic 42%, direct 24%, social 16%, referral 11%, and email 7%",
            height=300,
        )

st.space("medium")

with st.container(border=True):
    st.subheader("Recent activity", icon=":material/history:")
    activity = pd.DataFrame(
        {
            "Campaign": ["Spring launch", "Newsletter #48", "Retargeting", "Brand awareness", "Partner feature"],
            "Channel": ["Paid search", "Email", "Display", "Social", "Referral"],
            "Spend": ["$12,480", "$3,260", "$8,940", "$5,720", "$2,180"],
            "Conversions": [186, 142, 118, 96, 74],
            "Status": ["Active", "Complete", "Active", "Complete", "Scheduled"],
        }
    )
    st.dataframe(activity, hide_index=True, width="stretch", alt="Recent campaign activity")