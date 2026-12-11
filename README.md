# PWK Social Data Analyst

Arsitektur analitik isu sosial media & berita lokal khusus **Kabupaten Purwakarta** untuk tiga kebutuhan sekaligus:
1. **Riset & Konten Kreator** (deteksi topik viral, *angle* konten, *hook summary*)
2. **Monitoring Media** (lintas TikTok, Instagram, Facebook, Threads, YouTube, dan Google News RSS)
3. **Civic & Policy Intelligence Pribadi** (pemetaan 17 kecamatan, sentimen bahasa Indonesia & Sunda, tingkat urgensi)

## Struktur Arsitektur (Medallion: Bronze → Silver → Gold)

- `config/taxonomy.yaml` — Kamus 17 kecamatan Purwakarta, landmark, taksonomi isu civic, dan leksikon sentimen Sunda–Indonesia.
- `config/watchlist.yaml` — Daftar target akun, hashtag, grup, dan keyword lokal.
- `collectors/` — Pengumpul data seragam (`UnifiedEvent`) dari berbagai sumber.
- `pipeline/` — Pembersihan spam (`cleaner.py`), NLP enrichment & geo-tagging (`enricher.py`), serta agregasi tren & spike z-score (`trend_detector.py`).
- `storage/` — Skema DuckDB (`001_init.sql`) dan helper koneksi (`db.py`).
- `dashboard/app.py` — Dashboard interaktif Streamlit.

## Cara Menjalankan

```bash
# 1. Buat virtual environment & install dependensi
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 2. Jalankan pipeline dengan data simulasi Purwakarta
python main.py run --source sample

# (Opsional) Tambah berita lokal live dari Google News RSS
python main.py run --source rss

# 3. Lihat ringkasan di terminal
python main.py summary

# 4. Buka dashboard Streamlit
streamlit run dashboard/app.py
```
