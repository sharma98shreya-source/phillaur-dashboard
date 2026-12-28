# Phillaur 2027 — Campaign Dashboard (Harjot Kaur Lohtia)

## Run on your laptop
```
pip install -r requirements.txt
streamlit run app.py
```
Password on your laptop: the `app_password` in `.streamlit/secrets.toml` (change it).

## What is live and what is demo
- **Survey** — live from the Google Sheet in `survey_sheet_url`. Refreshes every 5 minutes
  (or press "Refresh survey now"). If a village is surveyed again, the newest entry is used. Phone numbers are masked on screen.
- **Social media posts and analytics** — demo until you add `social_sheet_url`
  (a sheet with one row per post: date, platform, type, topic, reach, likes, comments, shares, link).
- **Campaign clock** — survey coverage is live, other tasks are demo.

Every section shows a green LIVE or a pink DEMO DATA tag.

## The Google Sheet must be shared
Share → General access → "Anyone with the link" → Viewer. Otherwise the dashboard can't read it
and falls back to demo data with a warning.

## Streamlit Cloud
Upload everything except `.streamlit/secrets.toml` to a private GitHub repo. In the app's
Settings → Secrets, paste the contents of your secrets.toml.
