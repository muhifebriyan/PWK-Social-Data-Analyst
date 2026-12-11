from __future__ import annotations

import argparse
from collectors.rss_collector import GoogleNewsRSSCollector
from collectors.sample_collector import SamplePurwakartaCollector
from pipeline.cleaner import load_taxonomy
from pipeline.enricher import enrich_raw_record, locations_to_json
from pipeline.trend_detector import rebuild_daily_rollups
from storage.db import get_connection, init_db


def ingest_events(source: str, limit: int = 20) -> int:
    events = []
    if source in ("sample", "all"):
        events.extend(SamplePurwakartaCollector().collect(limit=limit))
    if source in ("rss", "all"):
        try:
            events.extend(GoogleNewsRSSCollector().collect(target="Purwakarta", limit=limit))
        except Exception as exc:
            print(f"[WARN] RSS collector gagal: {exc}")

    if not events:
        return 0

    with get_connection() as conn:
        for ev in events:
            conn.execute(
                """
                INSERT INTO raw_events (
                    id, platform, external_id, event_type, parent_external_id,
                    author_hash, published_at, text_content, url,
                    likes_count, comments_count, shares_count, views_count, payload_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (platform, external_id) DO NOTHING
                """,
                ev.to_raw_row(),
            )
    return len(events)


def run_enrichment() -> tuple[int, int]:
    taxonomy = load_taxonomy()
    enriched_count = 0
    skipped_spam = 0

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT r.id, r.platform, r.published_at, r.text_content,
                   r.likes_count, r.comments_count, r.shares_count, r.views_count
            FROM raw_events r
            LEFT JOIN enriched_items e ON r.id = e.raw_event_id
            WHERE e.raw_event_id IS NULL
            """
        ).fetchall()

        for row in rows:
            raw_id, platform, pub_at, text_content, likes, comments, shares, views = row
            res = enrich_raw_record(
                text_content=text_content or "",
                likes=likes or 0,
                comments=comments or 0,
                shares=shares or 0,
                views=views or 0,
                taxonomy=taxonomy,
            )
            if res is None:
                skipped_spam += 1
                continue

            conn.execute(
                """
                INSERT INTO enriched_items (
                    id, raw_event_id, platform, published_at, clean_text, language,
                    civic_topic, sentiment_label, sentiment_score, urgency,
                    locations, primary_location, content_potential, angle_type,
                    hook_summary, engagement_score
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (raw_event_id) DO NOTHING
                """,
                (
                    f"enr:{raw_id}",
                    raw_id,
                    platform,
                    pub_at,
                    res.clean_text,
                    res.language,
                    res.civic_topic,
                    res.sentiment_label,
                    res.sentiment_score,
                    res.urgency,
                    locations_to_json(res.locations),
                    res.primary_location,
                    res.content_potential,
                    res.angle_type,
                    res.hook_summary,
                    res.engagement_score,
                ),
            )
            enriched_count += 1

    return enriched_count, skipped_spam


def print_summary() -> None:
    with get_connection() as conn:
        total_raw = conn.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
        total_enr = conn.execute("SELECT COUNT(*) FROM enriched_items").fetchone()[0]
        print(f"\n=== PWK Social Data Analyst Summary ===")
        print(f"Bronze (raw_events): {total_raw} | Silver (enriched_items): {total_enr}")

        print("\nTop Isu Civic & Wilayah:")
        top_issues = conn.execute(
            """
            SELECT civic_topic, primary_location, COUNT(*) AS cnt,
                   ROUND(AVG(sentiment_score), 2) AS avg_sent,
                   ROUND(SUM(engagement_score), 1) AS total_eng
            FROM enriched_items
            GROUP BY 1, 2
            ORDER BY total_eng DESC, cnt DESC
            LIMIT 10
            """
        ).fetchall()
        for topic, loc, cnt, sent, eng in top_issues:
            print(f"  - [{loc}] {topic}: {cnt} item | sentimen={sent} | eng={eng}")

        print("\nTop Peluang Konten (Creator Lens):")
        creators = conn.execute(
            """
            SELECT platform, angle_type, content_potential, hook_summary, engagement_score
            FROM enriched_items
            ORDER BY engagement_score DESC
            LIMIT 5
            """
        ).fetchall()
        for plat, angle, pot, hook, eng in creators:
            print(f"  - ({plat} | {angle} | {pot} | eng={eng}) {hook}")


def main() -> None:
    parser = argparse.ArgumentParser(description="PWK Social Data Analyst CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Inisialisasi skema database DuckDB")

    run_p = sub.add_parser("run", help="Jalankan pipeline: collect -> enrich -> rollup")
    run_p.add_argument("--source", choices=["sample", "rss", "all"], default="sample")
    run_p.add_argument("--limit", type=int, default=20)

    sub.add_parser("summary", help="Tampilkan ringkasan isu Purwakarta dari database")

    args = parser.parse_args()

    if args.command == "init":
        db_path = init_db()
        print(f"Database siap di: {db_path}")
    elif args.command == "run":
        init_db()
        fetched = ingest_events(args.source, args.limit)
        enriched, spam = run_enrichment()
        with get_connection() as conn:
            rollups = rebuild_daily_rollups(conn)
        print(f"Selesai -> Fetched: {fetched} | Enriched: {enriched} | Filtered Spam: {spam} | Rollup rows: {rollups}")
        print_summary()
    elif args.command == "summary":
        print_summary()


if __name__ == "__main__":
    main()
