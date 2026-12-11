from __future__ import annotations

import duckdb


def rebuild_daily_rollups(conn: duckdb.DuckDBPyConnection) -> int:
    """Agregasi tabel Silver (enriched_items) ke Gold (daily_issue_rollups) + hitung spike z-score."""
    conn.execute("DELETE FROM daily_issue_rollups")
    conn.execute(
        """
        WITH base AS (
            SELECT
                CAST(published_at AS DATE) AS issue_date,
                civic_topic,
                primary_location,
                platform,
                COUNT(*) AS mention_count,
                AVG(sentiment_score) AS avg_sentiment,
                SUM(engagement_score) AS total_engagement,
                SUM(CASE WHEN urgency = 'kritis' THEN 1 ELSE 0 END) AS critical_count
            FROM enriched_items
            WHERE published_at IS NOT NULL
            GROUP BY 1, 2, 3, 4
        ),
        topic_stats AS (
            SELECT
                civic_topic,
                AVG(mention_count) AS mean_mentions,
                COALESCE(STDDEV_POP(mention_count), 0.0) AS std_mentions
            FROM base
            GROUP BY 1
        )
        INSERT INTO daily_issue_rollups (
            issue_date,
            civic_topic,
            primary_location,
            platform,
            mention_count,
            avg_sentiment,
            total_engagement,
            critical_count,
            spike_zscore
        )
        SELECT
            b.issue_date,
            b.civic_topic,
            b.primary_location,
            b.platform,
            b.mention_count,
            ROUND(b.avg_sentiment, 3),
            ROUND(b.total_engagement, 2),
            b.critical_count,
            CASE
                WHEN ts.std_mentions > 0 THEN ROUND((b.mention_count - ts.mean_mentions) / ts.std_mentions, 2)
                ELSE 0.0
            END AS spike_zscore
        FROM base b
        JOIN topic_stats ts ON b.civic_topic = ts.civic_topic
        """
    )
    count = conn.execute("SELECT COUNT(*) FROM daily_issue_rollups").fetchone()[0]
    return int(count)
