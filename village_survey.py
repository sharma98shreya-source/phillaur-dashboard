"""
Phillaur village survey (one row per village, filled by field teams).

Reads the Google Form "Phillaur Village Survey Responses" and turns its free-text answers into
numbers the dashboard can chart: party counts in the groups met, the team's village estimate,
booths, voters, problems, sarpanch details and what people say about Harjot ji.
Phone numbers are masked before anything reaches the screen.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

# ------------------------------------------------------------------ columns (matched by the English part)
COLS = {
    "timestamp": ["timestamp"],
    "team": ["team name", "team"],
    "village": ["village /", "village"],
    "groups": ["people in this group", "groups"],
    "group_support": ["party support in this group"],
    "village_support": ["party support in village"],
    "why": ["why this party"],
    "shift": ["votes shifted"],
    "influencers": ["influential people"],
    "problems": ["main problems"],
    "remarks_party": ["remarks: group"],
    "sarpanch": ["sarpanch /", "sarpanch"],
    "sarpanch_work": ["who does the sarpanch"],
    "panches": ["all panches"],
    "pop_voters": ["total population"],
    "communities": ["communities"],
    "abroad": ["families living abroad", "abroad"],
    "facilities": ["facilities"],
    "remarks_village": ["remarks: village"],
}
LABELS = {
    "timestamp": "Time submitted", "team": "Team", "village": "Village", "groups": "Groups met",
    "group_support": "Party support in the groups", "village_support": "Party support in village (estimate)",
    "why": "Why this party", "shift": "Votes shifted", "influencers": "Influential people",
    "problems": "Main problems", "remarks_party": "Remarks: group and parties", "sarpanch": "Sarpanch",
    "sarpanch_work": "Who does the sarpanch's work", "panches": "Panches", "pop_voters": "Population and voters",
    "communities": "Communities", "abroad": "Families abroad", "facilities": "Facilities and work done",
    "remarks_village": "Remarks: village",
}


def match_columns(columns: list[str], overrides: dict | None = None) -> dict[str, str]:
    overrides = {k: v for k, v in (overrides or {}).items() if v in columns}
    found, used = dict(overrides), set(overrides.values())
    for key, kws in COLS.items():
        if key in found:
            continue
        for kw in kws:  # try the most specific phrase first
            hit = next((c for c in columns if c not in used and c.lower().strip().startswith(kw)), None) or \
                  next((c for c in columns if c not in used and kw in c.lower()), None)
            if hit:
                found[key] = hit
                used.add(hit)
                break
    return found


# ------------------------------------------------------------------ parsing helpers
PARTY_PAT = [
    ("AAP", r"aam\s*aadmi|aam\s*admi|(?<![a-z])(?:aap|app)(?![a-z])"),
    ("INC", r"congress|(?<![a-z])(?:inc|cong)(?![a-z])"),
    ("SAD", r"akali(?:\s*dal)?|(?<![a-z])sad(?![a-z])"),
    ("BJP", r"bjp"),
    ("BSP", r"bsp|bahujan"),
    ("NOTA", r"\bnota\b"),
    ("Undecided", r"un\s*decided|not\s*de?ci?ded|not\s*dicided|can'?t\s*say"),
    ("Other", r"others?|independent"),
]
PARTY_RE = re.compile("|".join(f"(?P<{k}>{p})" for k, p in PARTY_PAT), re.I)
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
PARTY_ORDER = ["AAP", "INC", "BSP", "SAD", "BJP", "Other", "Undecided", "NOTA"]
PARTY_COLORS = {"AAP": "#2F80ED", "INC": "#19A974", "SAD": "#E2A400", "BJP": "#F2994A", "BSP": "#3D2B8C",
                "Other": "#8C6D62", "Undecided": "#B0B7C3", "NOTA": "#6B7280"}


def parse_party_numbers(text) -> dict[str, float]:
    """'AAP 21, Congress 4, BJP 1' / '30 app,bjp 4' / 'APP 60% ,20BSP ,INC15%' -> {party: number}."""
    if pd.isna(text):
        return {}
    out: dict[str, float] = {}
    # ignore anything after population / total-vote notes typed into the same box
    text = re.split(r"\d+\s*(?:to|-)\s*\d+\s*votes|population|total", str(text), flags=re.I)[0]
    for chunk in re.split(r"[,;\n/+]|\s{2,}", str(text)):
        parties = [(m.lastgroup, m.start(), m.end()) for m in PARTY_RE.finditer(chunk)]
        if not parties:
            continue
        nums = [(float(m.group()), m.start(), m.end()) for m in NUM_RE.finditer(chunk)]
        used = set()
        for i, (party, ps, pe) in enumerate(parties):
            nxt = parties[i + 1][1] if i + 1 < len(parties) else len(chunk)
            prv = parties[i - 1][2] if i > 0 else 0
            after = [n for n in nums if pe <= n[1] < nxt and n[1] not in used]
            before = [n for n in nums if prv <= n[1] < ps and n[1] not in used]
            pick = after[0] if after else (before[-1] if before else None)
            if pick:
                used.add(pick[1])
                out[party] = out.get(party, 0) + pick[0]
    return out


def number_near(text, words: list[str]) -> float | None:
    """Number written next to one of the words (ranges like 1100 to 1200 -> 1150)."""
    if pd.isna(text):
        return None
    t = str(text).lower()
    rng = r"(\d{2,6})(?:\s*(?:-|–|to)\s*(\d{2,6}))?"
    for w in words:
        for pat in [rf"{rng}\s*{w}", rf"{w}\w*\s*[-:]?\s*{rng}"]:
            m = re.search(pat, t)
            if m:
                a, b = m.group(1), m.group(2)
                return (float(a) + float(b)) / 2 if b else float(a)
    return None


def parse_voters(text) -> float | None:
    v = number_near(text, ["voter", "voting", "vote"])
    if v is None:
        v = number_near(text, ["polling"])
    if v is None and not pd.isna(text):
        nums = [float(x) for x in re.findall(r"\d{3,6}", str(text))]
        v = min(nums) if nums else None
    return v


def parse_booths(name: str) -> list[int]:
    m = re.search(r"booths?\s*([\d\s,\-–&and]+)", str(name), re.I)
    if not m:
        return []
    nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
    if len(nums) == 2 and "-" in m.group(1) and nums[1] > nums[0] and nums[1] - nums[0] < 10:
        return list(range(nums[0], nums[1] + 1))
    return nums


def clean_village(name: str) -> str:
    return re.sub(r"\s*\(.*?\)\s*", "", str(name)).strip().title()


SC_WORDS = r"ravidas\w*|rabidas\w*|adharmi|valmiki|balmiki|bazigar|bajigar|mazhabi|sc\b"


def sc_share(text) -> float | None:
    if pd.isna(text):
        return None
    t = str(text).lower()
    tot, hit = 0.0, False
    for chunk in re.split(r"[,;\n]", t):
        if re.search(SC_WORDS, chunk):
            m = re.search(r"(\d{1,3})\s*%|%?\s*(\d{1,3})", chunk)
            if m:
                tot += float(m.group(1) or m.group(2))
                hit = True
    return min(tot, 100) / 100 if hit else None


ISSUES = [
    ("Roads", r"road|sadak|sarak|tarki"),
    ("No dispensary / hospital", r"dispensar|hospital|doctor|dawai|davai"),
    ("Pond (chappar) and drainage", r"chapp?a[rd]|chapad|nikas|drain|sewer|sewage|naliy|pani\s*nhi\s*nik|water niche"),
    ("Street lights", r"street\s*light"),
    ("Ground, park, stadium", r"ground|park|stadium|gym"),
    ("School and teachers", r"school|teacher|trachers"),
    ("Theft and robbery", r"robbery|chori|loot"),
    ("Drugs (nasha)", r"nasha|drug"),
    ("Bus and transport", r"bus|transport|adda"),
    ("Garbage and cleanliness", r"garbage|kuda|kooda|clean|saf\b|safai"),
    ("Ration", r"ration"),
    ("Road accidents", r"accident|speed\s*breaker"),
    ("Electricity supply", r"light\s*\d+\s*hours|bijli|power cut"),
    ("Grant not used", r"grant|fund"),
]
REASONS = [
    ("Free electricity / bill waiver", r"electricity|bijli|bill"),
    ("Old-age pension", r"pension"),
    ("Money for women", r"women|mahila|aurat"),
    ("CM Bhagwant Mann's face", r"cm face|cm\b|bhagwant|man ji|mann"),
    ("Harjot ji's connect and visits", r"lohi?a?t?i?y?a|lohtia|lohiita|madam|\bmam\b|ma'am|maam"),
    ("Work done by the government", r"kaam|kam kiya|work|schemes?"),
    ("Less drugs", r"nasha"),
    ("Free / cheap ration", r"ration|kanak|atta"),
    ("MLA doesn't visit (anti-incumbent)", r"mla\s*(?:ata|aata)?\s*nhi|mla\s*nahi|mla pind mai nhi"),
    ("Loyal / old supporters", r"old supporter|purane"),
]
CAND_RE = re.compile(r"lohi?[a-z]{0,3}t?i?y?a|lohtia|lohtiya|lohatiya|lohiita|lohita|\bmadam\b|\bmam\b|ma'am|maam", re.I)


def tag(text, rules) -> list[str]:
    if pd.isna(text):
        return []
    t = str(text).lower()
    return [name for name, pat in rules if re.search(pat, t)]


def mask_phones(text) -> str:
    if pd.isna(text):
        return ""
    return re.sub(r"(?<!\d)(\d{2})\d{4,8}(\d{2})(?!\d)", r"\1xxxxxx\2", str(text))


def party_of(text) -> str:
    if pd.isna(text) or not str(text).strip():
        return "Not given"
    t = str(text).lower()
    for party, pat in [("AAP", r"\baap\b|\bapp\b|aam aadmi"), ("INC", r"\binc\b|congress"), ("BSP", r"\bbsp\b"),
                       ("SAD", r"akali|\bsad\b"), ("BJP", r"\bbjp\b"), ("Independent", r"independent|indipendent")]:
        if re.search(pat, t):
            return party
    return "Not given"


def who_works(text) -> str:
    if pd.isna(text) or not str(text).strip():
        return "Not given"
    t = str(text).lower()
    if "both" in t:
        return "Sarpanch and family"
    if "self" in t:
        return "Sarpanch"
    if "husband" in t:
        return "Husband"
    return "Someone else"


def candidate_quotes(row) -> list[str]:
    out = []
    for key in ["why", "remarks_party", "remarks_village", "problems"]:
        t = row.get(key)
        if pd.isna(t):
            continue
        for sent in re.split(r"\n+|\s\d\.\s*|(?<=\.)\s+(?=\d\.)", str(t)):
            if CAND_RE.search(sent) and len(sent.strip()) > 8:
                sent = re.sub(r"\s+", " ", sent).strip(" ,.")
                out.append(mask_phones(sent[:240] + ("…" if len(sent) > 240 else "")))
    return list(dict.fromkeys(out))


def shift_from_to(text) -> tuple[str | None, str | None]:
    """'Congress se AAP ki taraf' -> (INC, AAP). 'inc or BSP ka app ko ja rha hai' -> (INC + BSP, AAP)."""
    if pd.isna(text):
        return None, None
    t = str(text)
    hits = [(m.lastgroup, m.start(), m.end()) for m in PARTY_RE.finditer(t)
            if m.lastgroup in ("AAP", "INC", "BSP", "SAD", "BJP")]
    parties = list(dict.fromkeys(h[0] for h in hits))
    if len(parties) < 2:
        return None, None
    targets: list[int] = []
    for i, (party, a, b) in enumerate(hits):
        after, before = t[b:b + 22].lower(), t[max(0, a - 6):a].lower()
        if re.match(r"\W*(?:party\s*)?(?:ko|ki\s*t[a]?r[a]?f|ki\s*taraf|side|me|mein)\b", after) or \
           re.search(r"(?:into|to)\s*$", before):
            targets.append(i)
    # 'aap or inc ko' -> both are targets
    for i in sorted(targets, reverse=True):
        j = i
        while j > 0 and re.fullmatch(r"\W*(?:or|aur|and|&)\W*", t[hits[j - 1][2]:hits[j][1]].lower()):
            j -= 1
            targets.append(j)
    if not targets:
        if not re.search(r"\bse\b|from|to\b|\bko\b|taraf|traf|tarf|into|shift", t.lower()):
            return None, None
        targets = [len(hits) - 1]
    tgt = list(dict.fromkeys(hits[i][0] for i in sorted(set(targets))))
    src = [p for p in parties if p not in tgt]
    if not src:
        return None, None
    return " + ".join(src), " + ".join(tgt)


def team_name(text) -> str:
    """'Fazal ,Sadik ,Manish' / 'TEAM JATIN' / 'Davinderpal singh' -> 'Team Fazal' / 'Team Jatin' / 'Team Davinderpal'."""
    words = re.findall(r"[A-Za-z]+", str(text))
    words = [w for w in words if w.lower() != "team"]
    return f"Team {words[0].title()}" if words else "—"


# ------------------------------------------------------------------ main
def prepare(raw: pd.DataFrame, cols: dict[str, str]) -> pd.DataFrame:
    d = pd.DataFrame({k: raw[c] for k, c in cols.items()})
    d = d.dropna(subset=["village"]) if "village" in d else d
    d["timestamp"] = pd.to_datetime(d.get("timestamp"), errors="coerce", format="mixed")
    d["village_raw"] = d.village.astype(str)
    d["village"] = d.village_raw.map(clean_village)
    d["booths"] = d.village_raw.map(parse_booths)
    d["team"] = d.get("team", pd.Series("—", index=d.index)).fillna("—").astype(str).str.strip()
    d["team_short"] = d.team.map(team_name)
    d["groups_n"] = pd.to_numeric(d.get("groups"), errors="coerce")
    d["group_counts"] = d.get("group_support", pd.Series(index=d.index, dtype=object)).map(parse_party_numbers)
    d["est"] = d.get("village_support", pd.Series(index=d.index, dtype=object)).map(parse_party_numbers)
    d["est_share"] = d.est.map(lambda x: {k: v / sum(x.values()) for k, v in x.items()} if x and sum(x.values()) else {})
    d["people_met"] = d.group_counts.map(lambda x: sum(x.values()) if x else np.nan)
    d["voters"] = d.get("pop_voters", pd.Series(index=d.index, dtype=object)).map(parse_voters)
    d["population"] = d.get("pop_voters", pd.Series(index=d.index, dtype=object)).map(
        lambda t: number_near(t, ["population", "abadi"]))
    d["sc_share"] = d.get("communities", pd.Series(index=d.index, dtype=object)).map(sc_share)
    issue_src = d.get("problems", pd.Series("", index=d.index)).fillna("").astype(str) + " \n " + \
        d.get("remarks_village", pd.Series("", index=d.index)).fillna("").astype(str)
    d["issues"] = issue_src.map(lambda t: tag(t, ISSUES))
    d["reasons"] = (d.get("why", pd.Series("", index=d.index)).fillna("").astype(str)).map(lambda t: tag(t, REASONS))
    d["sarpanch_party"] = d.get("sarpanch", pd.Series(index=d.index, dtype=object)).map(party_of)
    d["sarpanch_work_by"] = d.get("sarpanch_work", pd.Series(index=d.index, dtype=object)).map(who_works)
    d["cand_quotes"] = d.apply(candidate_quotes, axis=1)
    d["mentions_cand"] = d.cand_quotes.map(bool)
    sh = d.get("shift", pd.Series(index=d.index, dtype=object)).map(shift_from_to)
    d["shift_from"], d["shift_to"] = sh.map(lambda x: x[0]), sh.map(lambda x: x[1])

    def lead(r):
        src = r.est_share or ({k: v / sum(r.group_counts.values()) for k, v in r.group_counts.items()}
                              if r.group_counts else {})
        src = {k: v for k, v in src.items() if k not in ("Undecided", "NOTA", "Other")}
        return max(src, key=src.get) if src else "—"
    d["lead"] = d.apply(lead, axis=1)
    for p in PARTY_ORDER:
        d[f"est_{p}"] = d.est_share.map(lambda x, p=p: x.get(p, np.nan) if x else np.nan)
        d[f"grp_{p}"] = d.group_counts.map(lambda x, p=p: x.get(p, 0) if x else 0)
    # keep the latest entry per village (a re-survey replaces the old one)
    d = d.sort_values("timestamp").drop_duplicates("village", keep="last").reset_index(drop=True)
    return d


# ------------------------------------------------------------------ demo
def demo(seed: int = 5, n: int = 40) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    teams = ["Team Fazal", "Team Jatin", "Team Davinder", "Team Aditya"]
    probs = ["Main road kharab hai", "No dispensary", "Chappar saaf nahi", "No street lights", "Ground nahi hai",
             "School mein teachers nahi", "Robbery", "Bus stand nahi hai", "Garbage"]
    why = ["Electricity bill maaf", "Old age pension", "Mahilao ko paise", "CM face Bhagwant Mann",
           "Madam Lohtia ji pind aati hai", "AAP ne kaam kiya", "Nasha kam hua"]
    rows = []
    for i in range(n):
        aap = int(rng.integers(35, 75)); inc = int(rng.integers(10, 35)); bsp = int(rng.integers(5, 25))
        other = max(0, 100 - aap - inc - bsp)
        b = 10 + i * 6
        rows.append({
            "timestamp": pd.Timestamp("2026-12-20") + pd.Timedelta(hours=int(rng.integers(0, 190))),
            "team": teams[i % 4], "village": f"Village {i + 1:02d} (booths {b}-{b + 1})",
            "groups": int(rng.integers(1, 5)),
            "group_support": f"AAP {int(rng.integers(5, 25))}, INC {int(rng.integers(1, 8))}, BSP {int(rng.integers(0, 6))}, undecided {int(rng.integers(0, 5))}",
            "village_support": f"AAP {aap}%, INC {inc}%, BSP {bsp}%, others {other}%",
            "why": ", ".join(rng.choice(why, 2, replace=False)),
            "shift": rng.choice(["Congress se AAP ki taraf", "BSP voters AAP ko", "Not much shifted"]),
            "influencers": "Ex sarpanch (AAP), Numberdar (INC), shopkeeper",
            "problems": ", ".join(rng.choice(probs, 3, replace=False)),
            "remarks_party": rng.choice(["Mam pind mein aati hai", "MLA ata nahi", "Lohtia ji logo se connect hai", ""]),
            "sarpanch": f"Sarpanch {i + 1} ({rng.choice(['AAP', 'INC', 'BSP', 'Independent'], p=[.5, .25, .15, .1])})",
            "sarpanch_work": rng.choice(["Self", "Husband", "Both"]),
            "panches": "4 panch", "pop_voters": f"Population {int(rng.integers(7, 30)) * 100}, voters {int(rng.integers(5, 25)) * 100}",
            "communities": f"Ravidasia {int(rng.integers(40, 80))}%, Jat Sikh 20%, others",
            "abroad": rng.choice(["No", "8-10 families", "20%"]), "facilities": "Electricity bill, pension",
            "remarks_village": "",
        })
    raw = pd.DataFrame(rows)
    return prepare(raw, {k: k for k in raw.columns})
