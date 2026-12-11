from __future__ import annotations

import sys
from pathlib import Path
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from storage.db import get_connection, init_db
from main import ingest_events, run_enrichment
from pipeline.analyst_agent import ask_analyst
from pipeline.trend_detector import rebuild_daily_rollups

st.set_page_config(page_title="PWK Social Data Analyst", layout="wide")
st.title("PWK Social Data Analyst — Purwakarta Issue Intelligence")
st.caption("Riset Konten Kreator • Monitoring Media • Civic & Policy Intelligence")

init_db()


def seed_if_empty() -> None:
    with get_connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM enriched_items").fetchone()[0]
    if count == 0:
        ingest_events("sample", limit=20)
        run_enrichment()
        with get_connection() as conn:
            rebuild_daily_rollups(conn)


seed_if_empty()

with get_connection() as conn:
    df = conn.execute(
        """
        SELECT platform, published_at, clean_text, language, civic_topic,
               sentiment_label, sentiment_score, urgency, primary_location,
               content_potential, angle_type, hook_summary, engagement_score
        FROM enriched_items
        ORDER BY engagement_score DESC, published_at DESC
        """
    ).fetchdf()

if df.empty:
    st.warning("Belum ada data di database. Klik tombol di sidebar untuk memuat data.")
    st.stop()

# Sidebar Filters & Actions
st.sidebar.header("Sumber Data")
if st.sidebar.button("Tarik Berita Lokal (RSS)", icon=":material/newspaper:", width="stretch"):
    with st.spinner("Mengambil berita Purwakarta dari Google News RSS..."):
        ingest_events("rss", limit=20)
        run_enrichment()
        with get_connection() as conn:
            rebuild_daily_rollups(conn)
    st.rerun()

if st.sidebar.button("Muat Data Simulasi", icon=":material/database:", width="stretch"):
    ingest_events("sample", limit=20)
    run_enrichment()
    with get_connection() as conn:
        rebuild_daily_rollups(conn)
    st.rerun()

st.sidebar.header("Filter Data")
platforms = ["Semua"] + sorted(df["platform"].dropna().unique().tolist())
selected_platform = st.sidebar.selectbox("Platform", platforms)

locations = ["Semua"] + sorted(df["primary_location"].dropna().unique().tolist())
selected_loc = st.sidebar.selectbox("Wilayah / Kecamatan", locations)

filtered = df.copy()
if selected_platform != "Semua":
    filtered = filtered[filtered["platform"] == selected_platform]
if selected_loc != "Semua":
    filtered = filtered[filtered["primary_location"] == selected_loc]

# KPI Row
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Isu Teranalisis", len(filtered))
c2.metric("Isu Kritis", int((filtered["urgency"] == "kritis").sum()))
c3.metric("Rata-rata Sentimen", f"{filtered['sentiment_score'].mean():.2f}")
c4.metric("Peluang Konten High", int((filtered["content_potential"] == "high").sum()))

tab1, tab2, tab3, tab4 = st.tabs([
    "Civic & Policy Intelligence",
    "Creator & Media Radar",
    "Data Explorer",
    "AI Analyst (Tanya Data)",
])

with tab1:
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Distribusi Topik Isu")
        topic_counts = filtered.groupby("civic_topic")["engagement_score"].sum().sort_values(ascending=False)
        st.bar_chart(topic_counts)
    with col_b:
        st.subheader("Sebaran Kecamatan / Lokasi")
        loc_counts = filtered.groupby("primary_location").size().sort_values(ascending=False)
        st.bar_chart(loc_counts)

    st.subheader("Isu Prioritas (Urgensi Kritis & Negatif)")
    civic_view = filtered[["primary_location", "civic_topic", "urgency", "sentiment_label", "platform", "clean_text"]]
    st.dataframe(civic_view, width="stretch")

with tab2:
    st.subheader("Radar Peluang Konten Viral Purwakarta")
    creator_view = filtered[
        ["platform", "angle_type", "content_potential", "engagement_score", "primary_location", "hook_summary"]
    ].sort_values(by="engagement_score", ascending=False)
    st.dataframe(creator_view, width="stretch")

with tab3:
    st.subheader("Seluruh Item Terstruktur (Silver Layer)")
    st.dataframe(filtered, width="stretch")

with tab4:
    st.subheader("Tanya PWK AI Analyst (Text-to-SQL)")
    st.caption("Ajukan pertanyaan riset dalam Bahasa Indonesia. Jika GEMINI_API_KEY tersedia, query SQL dibuat otomatis oleh Gemini; jika belum, sistem memakai mode analitik lokal.")

    preset_cols = st.columns(3)
    preset_q = None
    if preset_cols[0].button("Sebaran isu per kecamatan", width="stretch"):
        preset_q = "Kecamatan mana yang paling banyak isu dan engagement-nya?"
    if preset_cols[1].button("Peluang konten viral", width="stretch"):
        preset_q = "Apa ide konten viral terbaik untuk kreator hari ini?"
    if preset_cols[2].button("Daftar keluhan kritis", width="stretch"):
        preset_q = "Tampilkan keluhan kritis dan negatif warga Purwakarta"

    with st.form("ai_analyst_form"):
        user_question = st.text_input(
            "Pertanyaan analisis",
            placeholder="Contoh: Topik apa yang sentimennya paling negatif di Bungursari?",
        )
        submitted = st.form_submit_button("Analisis Sekarang", icon=":material/analytics:", width="content")

    active_question = preset_q or (user_question.strip() if submitted else "")
    if active_question:
        secret_key = None
        try:
            secret_key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            secret_key = None

        with get_connection() as conn:
            result = ask_analyst(active_question, conn, api_key=secret_key)

        st.info(result.answer, icon=":material/smart_toy:")
        st.caption(f"Mode eksekusi: `{result.mode}` (Read-Only DuckDB SQL)")
        st.dataframe(result.dataframe, width="stretch")
        with st.expander("Lihat Query SQL yang Dijalankan"):
            st.code(result.sql, language="sql")
