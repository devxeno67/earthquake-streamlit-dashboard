import streamlit as st
import pandas as pd
import plotly.express as px
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

st.set_page_config(page_title="Earthquake Monitoring", page_icon="🌍", layout="wide")
st.title("🌍 Global Earthquake Monitoring Dashboard")
st.caption("Pipeline: USGS API → PySpark (Google Colab) → Supabase PostgreSQL → Streamlit Cloud")


@st.cache_resource
def get_engine():
    cfg = st.secrets["database"]
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["user"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg["port"]),
        database=cfg["dbname"],
        query={"sslmode": "require"},
    )
    return create_engine(url, pool_pre_ping=True)


@st.cache_data(ttl=60)
def load_data():
    engine = get_engine()
    with engine.connect() as conn:
        df_clean = pd.read_sql(
            text("SELECT * FROM public.earthquakes_clean ORDER BY event_time DESC"),
            conn,
        )
        df_summary = pd.read_sql(
            text("SELECT * FROM public.earthquakes_summary ORDER BY total_events DESC"),
            conn,
        )
        df_depth_summary = pd.read_sql(
            text("SELECT * FROM public.earthquakes_depth_summary ORDER BY total_events DESC"),
            conn,
        )
    return df_clean, df_summary, df_depth_summary


def classify_magnitude(mag):
    if pd.isna(mag):
        return "Unknown"
    if mag < 3.0:
        return "Minor"
    if mag < 4.0:
        return "Light"
    if mag < 5.0:
        return "Moderate"
    return "Strong"


if st.button("🔄 Refresh Data from Supabase"):
    st.cache_data.clear()

df_clean, df_summary, df_depth_summary = load_data()

if "magnitude_category" not in df_clean.columns:
    df_clean["magnitude_category"] = df_clean["magnitude"].apply(classify_magnitude)

# Filter sidebar
st.sidebar.header("Filter Data")
min_mag = st.sidebar.slider("Minimum Magnitude", 0.0, 8.0, 0.0, 0.5)

mag_options = ["Minor", "Light", "Moderate", "Strong"]
selected_mag_cats = st.sidebar.multiselect(
    "Magnitude Category",
    options=mag_options,
    default=mag_options,
)

search_place = st.sidebar.text_input("Search Location (e.g., Alaska, Japan)")

filtered = df_clean[
    (df_clean["magnitude"] >= min_mag)
    & (df_clean["magnitude_category"].isin(selected_mag_cats))
].copy()
if search_place:
    filtered = filtered[filtered["place"].str.contains(search_place, case=False, na=False)]

# Metrik KPI
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Events", len(filtered))
c2.metric("Average Magnitude", f"{filtered['magnitude'].mean():.2f}" if len(filtered) else "0.00")
c3.metric("Max Magnitude", f"{filtered['magnitude'].max():.2f}" if len(filtered) else "0.00")
c4.metric("Tsunami Alerts", int(filtered["tsunami"].fillna(0).sum()) if len(filtered) else 0)

# Grafik & Peta
col_left, col_right = st.columns([1, 1.3])
with col_left:
    st.subheader("Events by Magnitude Category")
    fig_bar = px.bar(
        df_summary,
        x="magnitude_category",
        y="total_events",
        color="magnitude_category",
        text="total_events",
    )
    st.plotly_chart(fig_bar, use_container_width=True)

with col_right:
    st.subheader("Earthquake Epicenter Map")
    if len(filtered) > 0:
        st.map(filtered.rename(columns={"latitude": "lat", "longitude": "lon"}))

# Grafik Distribusi Kedalaman (Langkah 6.2)
st.subheader("Depth Distribution Analysis")
depth_col1, depth_col2 = st.columns(2)
with depth_col1:
    fig_depth_bar = px.bar(
        df_depth_summary,
        x="depth_category",
        y="total_events",
        color="depth_category",
        text="total_events",
        hover_data=["average_magnitude", "average_depth_km"],
        title="Events by Depth Category",
        category_orders={"depth_category": ["Shallow", "Intermediate", "Deep"]},
    )
    st.plotly_chart(fig_depth_bar, use_container_width=True)

with depth_col2:
    if len(filtered) > 0:
        fig_depth_hist = px.histogram(
            filtered,
            x="depth_km",
            nbins=20,
            color="depth_category" if "depth_category" in filtered.columns else None,
            title="Depth Distribution (km)",
            labels={"depth_km": "Depth (km)", "count": "Number of Events"},
        )
        st.plotly_chart(fig_depth_hist, use_container_width=True)

st.subheader("Cleaned Earthquake Records")
st.dataframe(filtered, use_container_width=True)
