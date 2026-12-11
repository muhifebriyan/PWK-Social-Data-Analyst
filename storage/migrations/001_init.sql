-- Skema Fundamental Medallion (Bronze -> Silver -> Gold) untuk DuckDB

CREATE TABLE IF NOT EXISTS watchlist_sources (
    id VARCHAR PRIMARY KEY,
    platform VARCHAR NOT NULL,
    source_type VARCHAR NOT NULL,
    identifier VARCHAR NOT NULL,
    category VARCHAR NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- BRONZE: Data mentah apa adanya dari tiap platform
CREATE TABLE IF NOT EXISTS raw_events (
    id VARCHAR PRIMARY KEY,
    platform VARCHAR NOT NULL,
    external_id VARCHAR NOT NULL,
    event_type VARCHAR NOT NULL, -- 'post' | 'comment' | 'news'
    parent_external_id VARCHAR,
    author_hash VARCHAR,
    published_at TIMESTAMP,
    text_content VARCHAR,
    url VARCHAR,
    likes_count INTEGER DEFAULT 0,
    comments_count INTEGER DEFAULT 0,
    shares_count INTEGER DEFAULT 0,
    views_count INTEGER DEFAULT 0,
    payload_json JSON,
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(platform, external_id)
);

-- SILVER: Data bersih + hasil NLP & geo-tagging Purwakarta
CREATE TABLE IF NOT EXISTS enriched_items (
    id VARCHAR PRIMARY KEY,
    raw_event_id VARCHAR NOT NULL UNIQUE,
    platform VARCHAR NOT NULL,
    published_at TIMESTAMP,
    clean_text VARCHAR NOT NULL,
    language VARCHAR DEFAULT 'id', -- 'id' | 'su' | 'mix'
    civic_topic VARCHAR NOT NULL,
    sentiment_label VARCHAR NOT NULL, -- 'positif' | 'netral' | 'negatif'
    sentiment_score DOUBLE NOT NULL, -- -1.0 to +1.0
    urgency VARCHAR NOT NULL, -- 'kritis' | 'sedang' | 'rendah'
    locations VARCHAR, -- JSON array kecamatan/landmark terdeteksi
    primary_location VARCHAR, -- Kecamatan utama atau 'Purwakarta (Umum)'
    content_potential VARCHAR NOT NULL, -- 'high' | 'medium' | 'low'
    angle_type VARCHAR NOT NULL, -- 'keluhan_viral' | 'debat' | 'human_interest' | 'edukasi' | 'informasi'
    hook_summary VARCHAR,
    engagement_score DOUBLE DEFAULT 0.0,
    enriched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- GOLD: Agregasi harian per topik, kecamatan, dan platform + deteksi spike
CREATE TABLE IF NOT EXISTS daily_issue_rollups (
    issue_date DATE NOT NULL,
    civic_topic VARCHAR NOT NULL,
    primary_location VARCHAR NOT NULL,
    platform VARCHAR NOT NULL,
    mention_count INTEGER NOT NULL,
    avg_sentiment DOUBLE NOT NULL,
    total_engagement DOUBLE NOT NULL,
    critical_count INTEGER DEFAULT 0,
    spike_zscore DOUBLE DEFAULT 0.0,
    PRIMARY KEY (issue_date, civic_topic, primary_location, platform)
);
