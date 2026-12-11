from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
import duckdb
import pandas as pd
import yaml

BASE_DIR = Path(__file__).resolve().parent.parent
SEMANTIC_PATH = BASE_DIR / "config" / "semantic_schema.yaml"

FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|COPY|EXPORT|IMPORT|PRAGMA|CALL)\b",
    re.IGNORECASE,
)


@dataclass
class AnalystResponse:
    sql: str
    dataframe: pd.DataFrame
    answer: str
    mode: str  # "gemini" | "local-fallback"


def load_semantic_schema() -> str:
    return SEMANTIC_PATH.read_text(encoding="utf-8")


def validate_readonly_sql(sql: str) -> str:
    cleaned = sql.strip().strip("`").strip()
    if cleaned.lower().startswith("sql"):
        cleaned = cleaned[3:].strip()
    # Ambil hanya statement pertama jika ada titik koma di akhir
    cleaned = cleaned.rstrip(";").strip()
    if ";" in cleaned:
        raise ValueError("Hanya satu query SELECT yang diizinkan.")
    upper = cleaned.upper()
    if not (upper.startswith("SELECT") or upper.startswith("WITH")):
        raise ValueError("Query harus diawali SELECT atau WITH (read-only).")
    if FORBIDDEN_SQL_RE.search(cleaned):
        raise ValueError("Query mengandung perintah non-read-only yang dilarang.")
    return cleaned


def _local_fallback_sql(question: str) -> tuple[str, str]:
    q = question.lower()
    if any(k in q for k in ("kecamatan", "wilayah", "daerah", "lokasi", "mana")):
        sql = """
SELECT primary_location,
       COUNT(*) AS jumlah_isu,
       ROUND(AVG(sentiment_score), 2) AS rata_sentimen,
       ROUND(SUM(engagement_score), 1) AS total_engagement,
       SUM(CASE WHEN urgency = 'kritis' THEN 1 ELSE 0 END) AS isu_kritis
FROM enriched_items
GROUP BY primary_location
ORDER BY total_engagement DESC, jumlah_isu DESC
LIMIT 10
""".strip()
        summary_prefix = "Berikut ringkasan sebaran isu per kecamatan/lokasi di Purwakarta berdasarkan total engagement:"
    elif any(k in q for k in ("konten", "viral", "kreator", "hook", "angle", "ide")):
        sql = """
SELECT platform, primary_location, angle_type, content_potential,
       ROUND(engagement_score, 1) AS engagement_score, hook_summary
FROM enriched_items
ORDER BY engagement_score DESC
LIMIT 8
""".strip()
        summary_prefix = "Berikut daftar peluang konten paling potensial (Creator Lens) diurutkan dari engagement tertinggi:"
    elif any(k in q for k in ("kritis", "keluhan", "negatif", "parah", "rusak", "ruksak", "masalah")):
        sql = """
SELECT primary_location, civic_topic, platform, urgency,
       ROUND(sentiment_score, 2) AS sentiment_score,
       ROUND(engagement_score, 1) AS engagement_score,
       clean_text
FROM enriched_items
WHERE urgency IN ('kritis', 'sedang') OR sentiment_label = 'negatif'
ORDER BY engagement_score DESC
LIMIT 10
""".strip()
        summary_prefix = "Berikut daftar keluhan dan isu kritis/negatif warga Purwakarta:"
    elif any(k in q for k in ("lonjakan", "spike", "tren", "trend", "harian")):
        sql = """
SELECT issue_date, civic_topic, primary_location, platform,
       mention_count, avg_sentiment, total_engagement, spike_zscore
FROM daily_issue_rollups
ORDER BY issue_date DESC, total_engagement DESC
LIMIT 15
""".strip()
        summary_prefix = "Berikut tren harian dan skor lonjakan (spike_zscore) isu Purwakarta:"
    else:
        sql = """
SELECT civic_topic,
       COUNT(*) AS jumlah_isu,
       ROUND(AVG(sentiment_score), 2) AS rata_sentimen,
       ROUND(SUM(engagement_score), 1) AS total_engagement
FROM enriched_items
GROUP BY civic_topic
ORDER BY total_engagement DESC
LIMIT 10
""".strip()
        summary_prefix = "Berikut ringkasan topik isu Purwakarta yang paling banyak dibicarakan:"
    return sql, summary_prefix


def _try_gemini_sql(question: str, schema_yaml: str, api_key: str) -> str:
    from google import genai

    client = genai.Client(api_key=api_key)
    prompt = f"""Kamu adalah AI Data Analyst untuk proyek PWK Social Data Analyst (isu sosial media Kabupaten Purwakarta).
Berdasarkan semantic schema berikut, ubah pertanyaan pengguna menjadi SATU query SQL DuckDB yang valid dan READ-ONLY (hanya SELECT atau WITH).
Jangan sertakan penjelasan apa pun, kembalikan HANYA query SQL-nya.

Semantic Schema:
{schema_yaml}

Pertanyaan pengguna:
{question}
"""
    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return resp.text or ""


def _try_gemini_summary(question: str, df: pd.DataFrame, api_key: str) -> str:
    from google import genai

    client = genai.Client(api_key=api_key)
    preview = df.head(15).to_markdown(index=False) if not df.empty else "(Tidak ada baris data)"
    prompt = f"""Jawab pertanyaan pengguna secara ringkas, tajam, dan berbasis data (Bahasa Indonesia).
Sertakan insight untuk sisi Civic/Kebijakan dan peluang Konten Kreator bila relevan.

Pertanyaan: {question}

Hasil Query:
{preview}
"""
    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return (resp.text or "").strip()


def ask_analyst(question: str, conn: duckdb.DuckDBPyConnection, api_key: str | None = None) -> AnalystResponse:
    key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
    schema_yaml = load_semantic_schema()

    if key:
        try:
            raw_sql = _try_gemini_sql(question, schema_yaml, key)
            sql = validate_readonly_sql(raw_sql)
            df = conn.execute(sql).fetchdf()
            answer = _try_gemini_summary(question, df, key)
            return AnalystResponse(sql=sql, dataframe=df, answer=answer, mode="gemini")
        except Exception:
            # Fallback aman ke mode lokal jika API/kuota/SQL bermasalah
            pass

    sql, prefix = _local_fallback_sql(question)
    sql = validate_readonly_sql(sql)
    df = conn.execute(sql).fetchdf()
    if df.empty:
        answer = "Data belum ditemukan untuk pertanyaan tersebut."
    else:
        top_row = df.iloc[0].to_dict()
        answer = f"{prefix} Ditemukan **{len(df)} baris** hasil. Sorotan teratas: `{top_row}`."
    return AnalystResponse(sql=sql, dataframe=df, answer=answer, mode="local-fallback")
