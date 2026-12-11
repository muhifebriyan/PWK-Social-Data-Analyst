from __future__ import annotations

import json
from dataclasses import dataclass
from pipeline.cleaner import clean_text, compute_engagement_score, is_spam, load_taxonomy

SUNDA_MARKERS = {
    "ruksak", "paeh", "hese", "euy", "pisan", "loba", "euweuh",
    "ayeuna", "keur", "peuting", "cai", "caah", "alus", "hade", "teu", "mah",
}


@dataclass
class EnrichedResult:
    clean_text: str
    language: str
    civic_topic: str
    sentiment_label: str
    sentiment_score: float
    urgency: str
    locations: list[str]
    primary_location: str
    content_potential: str
    angle_type: str
    hook_summary: str
    engagement_score: float


def detect_language(text_lower: str) -> str:
    tokens = set(text_lower.replace(",", " ").replace(".", " ").split())
    sunda_hits = len(tokens.intersection(SUNDA_MARKERS))
    if sunda_hits >= 3:
        return "su"
    if sunda_hits >= 1:
        return "mix"
    return "id"


def extract_locations(text_lower: str, taxonomy: dict) -> tuple[list[str], str]:
    found: list[str] = []
    kecamatan_map = taxonomy.get("kecamatan", {})
    for kec, meta in kecamatan_map.items():
        aliases = [kec.lower()] + [a.lower() for a in meta.get("aliases", [])]
        if any(alias in text_lower for alias in aliases):
            found.append(kec)

    for landmark in taxonomy.get("landmarks_umum", []):
        if landmark.lower() in text_lower and landmark.title() not in found:
            found.append(landmark.title())

    primary = found[0] if found else "Purwakarta (Umum)"
    return found, primary


def classify_civic_topic(text_lower: str, taxonomy: dict) -> str:
    topics = taxonomy.get("civic_topics", {})
    best_topic = "sosial_keamanan"
    best_hits = 0
    for key, meta in topics.items():
        hits = sum(1 for kw in meta.get("keywords", []) if kw.lower() in text_lower)
        if hits > best_hits:
            best_hits = hits
            best_topic = key
    return best_topic if best_hits > 0 else "umum_lainnya"


def score_sentiment_and_urgency(text_lower: str, taxonomy: dict) -> tuple[str, float, str]:
    lex = taxonomy.get("sentiment_lexicon", {})
    neg_hits = sum(1 for w in lex.get("negative_local", []) if w.lower() in text_lower)
    pos_hits = sum(1 for w in lex.get("positive_local", []) if w.lower() in text_lower)
    urg_hits = sum(1 for w in lex.get("urgency_high_markers", []) if w.lower() in text_lower)

    raw_score = (pos_hits - neg_hits) / max(1, pos_hits + neg_hits)
    score = round(max(-1.0, min(1.0, raw_score)), 2)

    if score <= -0.2:
        label = "negatif"
    elif score >= 0.2:
        label = "positif"
    else:
        label = "netral"

    if urg_hits >= 1 or neg_hits >= 3:
        urgency = "kritis"
    elif neg_hits >= 1:
        urgency = "sedang"
    else:
        urgency = "rendah"

    return label, score, urgency


def infer_creator_lens(
    text: str,
    sentiment_label: str,
    urgency: str,
    engagement_score: float,
    primary_location: str,
    civic_topic: str,
) -> tuple[str, str, str]:
    if engagement_score >= 1000 or urgency == "kritis":
        potential = "high"
    elif engagement_score >= 250:
        potential = "medium"
    else:
        potential = "low"

    text_lower = text.lower()
    if "debat" in text_lower or "kebijakan" in text_lower or "?" in text:
        angle = "debat"
    elif sentiment_label == "negatif":
        angle = "keluhan_viral"
    elif sentiment_label == "positif":
        angle = "human_interest"
    else:
        angle = "informasi"

    short_snippet = text[:110].rstrip() + ("..." if len(text) > 110 else "")
    hook = f"[{primary_location} | {civic_topic}] {short_snippet}"
    return potential, angle, hook


def enrich_raw_record(
    text_content: str,
    likes: int = 0,
    comments: int = 0,
    shares: int = 0,
    views: int = 0,
    taxonomy: dict | None = None,
) -> EnrichedResult | None:
    tax = taxonomy or load_taxonomy()
    cleaned = clean_text(text_content)
    if is_spam(cleaned, tax.get("spam_patterns", [])):
        return None

    text_lower = cleaned.lower()
    lang = detect_language(text_lower)
    locations, primary_loc = extract_locations(text_lower, tax)
    topic = classify_civic_topic(text_lower, tax)
    sent_label, sent_score, urgency = score_sentiment_and_urgency(text_lower, tax)
    eng_score = compute_engagement_score(likes, comments, shares, views)
    potential, angle, hook = infer_creator_lens(
        cleaned, sent_label, urgency, eng_score, primary_loc, topic
    )

    return EnrichedResult(
        clean_text=cleaned,
        language=lang,
        civic_topic=topic,
        sentiment_label=sent_label,
        sentiment_score=sent_score,
        urgency=urgency,
        locations=locations,
        primary_location=primary_loc,
        content_potential=potential,
        angle_type=angle,
        hook_summary=hook,
        engagement_score=eng_score,
    )


def locations_to_json(locations: list[str]) -> str:
    return json.dumps(locations, ensure_ascii=False)
