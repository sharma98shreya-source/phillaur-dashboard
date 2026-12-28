"""
Data sources for the Phillaur dashboard.

LIVE  : the survey Google Sheet (and, later, a social-media log sheet). The sheet is read as CSV,
        its columns are matched automatically (English, Punjabi or Hindi headers) and the answers
        are cleaned into a standard shape.
DEMO  : anything not connected yet. Every demo frame carries is_demo=True so the app can label it.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

# ------------------------------------------------------------------ column matching
# Order matters: specific fields are matched before generic ones ("vote in 2022" before "vote").
FIELDS: list[tuple[str, str, list[str]]] = [
    ("timestamp", "Time of interview", ["timestamp", "date", "submitted", "ਮਿਤੀ", "ਤਾਰੀਖ", "तारीख", "दिनांक"]),
    ("vote_2022", "Vote in 2022", ["2022", "last election", "pichli", "ਪਿਛਲੀ", "पिछले", "पिछली"]),
    ("knows_candidate", "Knows Harjot Kaur Lohtia", ["harjot", "lohtia", "ਹਰਜੋਤ", "हरजोत", "know the candidate",
                                                     "recognise", "recognize", "ਜਾਣਦੇ", "जानते"]),
    ("vote", "Vote in 2027", ["2027", "who will you vote", "which party", "kis party", "vote for", "will vote",
                              "vote", "ਵੋਟ", "वोट", "party preference"]),
    ("issues", "Main issues", ["issue", "issues", "problem", "problems", "ਮੁੱਦ", "ਮਸਲ", "ਸਮੱਸਿਆ", "मुद्द", "समस्या"]),
    ("village", "Village", ["village", "pind", "gaon", "ਪਿੰਡ", "गांव", "गाँव", "ward", "ਵਾਰਡ", "locality"]),
    ("booth", "Booth", ["booth", "polling station", "ਬੂਥ", "बूथ"]),
    ("surveyor", "Surveyor", ["surveyor", "enumerator", "filled by", "volunteer", "ਸਰਵੇਅਰ", "सर्वेयर", "email address"]),
    ("gender", "Gender", ["gender", "sex", "ਲਿੰਗ", "लिंग", "male/female"]),
    ("age", "Age", ["age", "age group", "umar", "ਉਮਰ", "उम्र", "आयु"]),
    ("occupation", "Occupation", ["occupation", "profession", "work", "ਕਿੱਤਾ", "ਕੰਮ", "पेशा", "व्यवसाय"]),
    ("rating", "Rating of MLA / government", ["rating", "rate", "satisf", "ਤਸੱਲੀ", "संतुष्ट"]),
]
FIELD_LABEL = {k: lab for k, lab, _ in FIELDS}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def _has(text: str, kw: str) -> bool:
    if kw.isascii():
        return re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", text) is not None
    return kw in text


def detect_columns(columns: list[str], overrides: dict | None = None) -> dict[str, str]:
    """Map standard fields -> sheet column names. Explicit overrides (from secrets) win."""
    overrides = {k: v for k, v in (overrides or {}).items() if v in columns}
    used = set(overrides.values())
    found = dict(overrides)
    for key, _label, kws in FIELDS:
        if key in found:
            continue
        for col in columns:
            if col in used:
                continue
            if any(_has(_norm(col), kw) for kw in kws):
                found[key] = col
                used.add(col)
                break
    return found


# ------------------------------------------------------------------ answer cleaning
PARTY_RULES = [
    ("Undecided", ["undecided", "not decided", "can't say", "cant say", "cannot say", "not sure", "pata nahi",
                   "pata nahin", "ਪਤਾ ਨਹੀਂ", "ਨਹੀਂ ਪਤਾ", "पता नहीं", "नहीं पता", "abhi nahi", "decide nahi", "nota"]),
    ("AAP", ["aap", "aam aadmi", "aam admi", "ਆਪ", "ਆਮ ਆਦਮੀ", "आप", "आम आदमी", "jhadu", "jhaadu", "ਝਾੜੂ", "झाड़ू"]),
    ("INC", ["congress", "inc", "cong", "ਕਾਂਗਰਸ", "कांग्रेस", "panja", "ਪੰਜਾ", "पंजा"]),
    ("SAD", ["akali", "akali dal", "sad", "ਅਕਾਲੀ", "अकाली", "takadi", "takkdi", "ਤੱਕੜੀ"]),
    ("BJP", ["bjp", "ਭਾਜਪਾ", "भाजपा", "kamal", "ਕਮਲ", "कमल"]),
    ("BSP", ["bsp", "bahujan", "ਬਸਪਾ", "बसपा", "hathi", "haathi", "ਹਾਥੀ", "हाथी"]),
]
PARTY_ORDER = ["AAP", "INC", "SAD", "BJP", "BSP", "Other", "Undecided"]
PARTY_COLORS = {"AAP": "#2F80ED", "INC": "#19A974", "SAD": "#E2A400", "BJP": "#F2994A", "BSP": "#3D2B8C",
                "Other": "#8C6D62", "Undecided": "#B0B7C3", "Harjot Kaur Lohtia": "#7B1F35"}


def clean_party(v, candidate_party: str = "") -> str | None:
    if pd.isna(v) or str(v).strip() == "":
        return None
    t = _norm(v)
    if any(_has(t, k) for k in ["harjot", "lohtia", "ਹਰਜੋਤ", "हरजोत"]):
        return candidate_party or "Harjot Kaur Lohtia"
    for party, kws in PARTY_RULES:
        if any(_has(t, k) for k in kws):
            return party
    return "Other"


def clean_yes_no(v) -> str | None:
    if pd.isna(v) or str(v).strip() == "":
        return None
    t = _norm(v)
    if any(_has(t, k) for k in ["no", "nahi", "nahin", "not", "ਨਹੀਂ", "नहीं", "na"]):
        return "No"
    if any(_has(t, k) for k in ["yes", "haan", "han", "ha", "ji", "ਹਾਂ", "हाँ", "हां", "know", "thoda", "little",
                                "heard", "suna"]):
        return "Yes"
    return "Not sure"


def clean_gender(v) -> str | None:
    if pd.isna(v):
        return None
    t = _norm(v)
    if any(_has(t, k) for k in ["female", "f", "woman", "mahila", "aurat", "ਔਰਤ", "ਇਸਤਰੀ", "ਮਹਿਲਾ", "महिला", "स्त्री"]):
        return "Female"
    if any(_has(t, k) for k in ["male", "m", "man", "purush", "mard", "ਮਰਦ", "ਪੁਰਸ਼", "पुरुष"]):
        return "Male"
    return "Other"


def clean_age(v) -> str | None:
    if pd.isna(v) or str(v).strip() == "":
        return None
    m = re.search(r"\d+", str(v))
    if m and not re.search(r"\d+\s*[-–]\s*\d+", str(v)):
        a = int(m.group())
        for lo, hi, lab in [(18, 25, "18–25"), (26, 35, "26–35"), (36, 50, "36–50"), (51, 65, "51–65"), (66, 120, "65+")]:
            if lo <= a <= hi:
                return lab
        return None
    return str(v).strip()


def split_issues(v) -> list[str]:
    if pd.isna(v) or str(v).strip() == "":
        return []
    parts = re.split(r"[,;/|\n]+", str(v))
    return [p.strip().capitalize() for p in parts if p.strip()]


def clean_survey(raw: pd.DataFrame, cols: dict[str, str], candidate_party: str = "") -> pd.DataFrame:
    df = pd.DataFrame(index=raw.index)
    if "timestamp" in cols:
        df["timestamp"] = pd.to_datetime(raw[cols["timestamp"]], errors="coerce", dayfirst=True)
    for key in ["village", "booth", "surveyor", "occupation"]:
        if key in cols:
            df[key] = raw[cols[key]].astype(str).str.strip().replace({"": None, "nan": None})
    if "village" in df:
        df["village"] = df.village.str.title()
    if "vote" in cols:
        df["vote"] = raw[cols["vote"]].map(lambda v: clean_party(v, candidate_party))
    if "vote_2022" in cols:
        df["vote_2022"] = raw[cols["vote_2022"]].map(lambda v: clean_party(v, candidate_party))
    if "knows_candidate" in cols:
        df["knows_candidate"] = raw[cols["knows_candidate"]].map(clean_yes_no)
    if "gender" in cols:
        df["gender"] = raw[cols["gender"]].map(clean_gender)
    if "age" in cols:
        df["age"] = raw[cols["age"]].map(clean_age)
    if "issues" in cols:
        df["issues"] = raw[cols["issues"]].map(split_issues)
    if "rating" in cols:
        df["rating"] = raw[cols["rating"]].astype(str).str.strip()
    return df.dropna(how="all")


# ------------------------------------------------------------------ Google Sheet access
def sheet_csv_url(url: str) -> str:
    """Turn any Google Sheet link into its CSV export link (keeps the tab's gid)."""
    url = url.strip()
    if "output=csv" in url or "format=csv" in url or not url.startswith("http"):
        return url
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]+)", url)
    if not m:
        return url
    gid = re.search(r"[#&?]gid=(\d+)", url)
    return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=csv" + (f"&gid={gid.group(1)}" if gid else "")


def read_sheet(url_or_path: str) -> pd.DataFrame:
    return pd.read_csv(sheet_csv_url(url_or_path))


# ------------------------------------------------------------------ demo data
DEMO_ISSUES = ["Drugs (nasha)", "Jobs", "Roads", "Drainage", "Drinking water", "Health", "Ration / schemes",
               "Crop prices", "Electricity", "Schools"]


def demo_survey(n_villages: int = 40, per_village: int = 42, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    surveyors = [f"Surveyor {i}" for i in range(1, 9)]
    start = datetime(2026, 12, 8, 9, 0)
    rows = []
    for v in range(1, n_villages + 1):
        lean = rng.dirichlet([3.2, 2.4, 1.4, 0.8, 1.2, 0.3, 1.6])
        known = rng.uniform(0.25, 0.75)
        day = (v - 1) // 2
        for _ in range(int(rng.integers(per_village - 8, per_village + 8))):
            vote = rng.choice(PARTY_ORDER, p=lean)
            v22 = vote if rng.random() < 0.62 else rng.choice(["AAP", "INC", "SAD", "BJP", "BSP", "Other"],
                                                                  p=[.42, .27, .14, .06, .09, .02])
            rows.append(dict(
                timestamp=start + timedelta(days=day, minutes=int(rng.integers(0, 540))),
                village=f"Village {v:02d}", booth=f"Booth {int(rng.integers(1, 160))}",
                surveyor=surveyors[(v - 1) % len(surveyors)],
                gender=rng.choice(["Male", "Female"], p=[.52, .48]),
                age=rng.choice(["18–25", "26–35", "36–50", "51–65", "65+"], p=[.2, .24, .28, .18, .1]),
                occupation=rng.choice(["Farming", "Labour", "Private job", "Business", "Govt job", "Homemaker",
                                       "Student"], p=[.22, .26, .14, .1, .06, .16, .06]),
                vote=vote, vote_2022=v22,
                knows_candidate=rng.choice(["Yes", "No", "Not sure"], p=[known, (1 - known) * .8, (1 - known) * .2]),
                issues=list(rng.choice(DEMO_ISSUES, size=int(rng.integers(1, 4)), replace=False,
                                       p=np.array([18, 16, 12, 10, 9, 9, 8, 7, 6, 5]) / 100)),
            ))
    return pd.DataFrame(rows)


def demo_social(seed: int = 11, start: date = date(2026, 11, 15), end: date | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Demo post log and daily follower counts for each platform."""
    rng = np.random.default_rng(seed)
    end = end or date.today()
    days = pd.date_range(start, end, freq="D")
    platforms = {"Facebook": (8_200, 45), "Instagram": (2_300, 22), "YouTube": (350, 4), "X": (600, 3)}
    fol = []
    for p, (base, growth) in platforms.items():
        val = float(base)
        for d in days:
            val += max(0, rng.normal(growth, growth * 0.6))
            fol.append(dict(date=d.date(), platform=p, followers=int(val)))
    types = {"Reel / short video": 2.6, "Village visit photos": 1.7, "Speech video": 1.3, "Poster / graphic": 0.5,
             "Live": 1.9, "Testimonial": 2.2}
    topics = ["Nasha mukt Phillaur", "Village visit", "Women's meet", "Youth and jobs", "Roads and drains",
              "Farmers' samvad", "Gurdwara sewa", "Report card"]
    posts = []
    for d in days:
        for _ in range(int(rng.integers(1, 4))):
            p = rng.choice(list(platforms), p=[.45, .38, .1, .07])
            t = rng.choice(list(types))
            reach = int(rng.lognormal(7.2, 0.55) * types[t] * (1.6 if p == "Facebook" else 1))
            likes = int(reach * rng.uniform(0.03, 0.08))
            posts.append(dict(date=d.date(), platform=p, type=t, topic=rng.choice(topics), reach=reach, likes=likes,
                              comments=int(likes * rng.uniform(0.05, 0.2)), shares=int(likes * rng.uniform(0.05, 0.3)),
                              hour=int(rng.choice([8, 10, 13, 17, 19, 21], p=[.1, .15, .15, .2, .25, .15]))))
    return pd.DataFrame(posts), pd.DataFrame(fol)


SOCIAL_COLS = {"date": ["date", "posted on", "ਮਿਤੀ"], "platform": ["platform", "channel"], "type": ["type", "format"],
               "topic": ["topic", "caption", "post", "title"], "reach": ["reach", "views", "impressions"],
               "likes": ["likes", "reactions"], "comments": ["comments"], "shares": ["shares", "reposts"],
               "link": ["link", "url"]}


def clean_social(raw: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=raw.index)
    used = set()
    for key, kws in SOCIAL_COLS.items():
        for col in raw.columns:
            if col not in used and any(_has(_norm(col), k) for k in kws):
                out[key] = raw[col]
                used.add(col)
                break
    out["date"] = pd.to_datetime(out.get("date"), errors="coerce", dayfirst=True).dt.date
    for k in ["reach", "likes", "comments", "shares"]:
        out[k] = pd.to_numeric(out.get(k, 0), errors="coerce").fillna(0).astype(int)
    for k in ["platform", "type", "topic"]:
        out[k] = out.get(k, "—")
    out["hour"] = 12
    return out.dropna(subset=["date"])
