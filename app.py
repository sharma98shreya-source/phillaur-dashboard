"""
Phillaur 2027 — Campaign Dashboard for Harjot Kaur Lohtia
Run:  streamlit run app.py

Live:  survey Google Sheet (set survey_sheet_url in .streamlit/secrets.toml or the app's Secrets).
Demo:  social media, campaign clock and anything not connected yet — labelled on screen.
"""
import base64
import hmac
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import sources as S
import village_survey as V

NAVY, MAROON, GOLD = "#1E2A3A", "#7B1F35", "#C9A24A"
PAPER, ROSE, GREY, INK, MUTED, GREEN = "#F3F4F6", "#F5E7EA", "#D5D9DF", "#1E2A3A", "#6B7280", "#2E7D5B"
CANDIDATE = "Harjot Kaur Lohtia"

st.set_page_config(page_title="Phillaur 2027 · Harjot Kaur Lohtia", page_icon="🌾", layout="wide")

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Lora:wght@600;700&family=Lato:wght@400;700&family=Noto+Sans+Gurmukhi:wght@500;700&display=swap');
html, body, [class*="css"], .stMarkdown {{ font-family: 'Lato', 'Noto Sans Gurmukhi', sans-serif; }}
h1, h2, h3 {{ font-family: 'Lora', Georgia, serif !important; color: {INK}; }}
.block-container {{ padding-top: 1.2rem; max-width: 1400px; }}
#MainMenu, footer {{ visibility: hidden; }}
.pa {{ font-family: 'Noto Sans Gurmukhi', sans-serif; }}
.hero {{ background: {NAVY}; color: #fff; border-radius: 6px; padding: 22px 28px; display: flex; gap: 24px; align-items: center; }}
.hero .av {{ width: 88px; height: 88px; border-radius: 50%; border: 3px solid {GOLD}; object-fit: cover; flex: none;
            background: {MAROON}; color: #fff; display: flex; align-items: center; justify-content: center;
            font-family: 'Lora', serif; font-size: 2rem; font-weight: 700; }}
.hero .who {{ flex: 1; }}
.hero .pa-title {{ color: {GOLD}; font-size: 1.05rem; font-family: 'Noto Sans Gurmukhi', sans-serif; }}
.hero .title {{ font-family: 'Lora', serif; font-size: 2rem; font-weight: 700; line-height: 1.15; }}
.hero .sub {{ color: #C9CED6; font-size: .95rem; margin-top: 4px; }}
.hero .right {{ text-align: right; }}
.hero .right .n {{ font-family: 'Lora', serif; font-size: 3rem; font-weight: 700; color: {GOLD}; line-height: 1; }}
.hero .right .of {{ color: #C9CED6; font-size: .9rem; }}
.tag {{ display: inline-block; font-size: .72rem; font-weight: 700; padding: 2px 9px; border-radius: 10px; letter-spacing: .02em; }}
.tag.live {{ background: #E3F1EA; color: {GREEN}; }}
.tag.demo {{ background: {ROSE}; color: {MAROON}; }}
.kpi {{ background: {PAPER}; border-radius: 4px; padding: 16px 18px; height: 100%; border-top: 4px solid var(--c); }}
.kpi .lbl {{ font-weight: 700; color: {INK}; font-size: .92rem; }}
.kpi .val {{ font-family: 'Lora', serif; font-size: 2rem; font-weight: 700; color: {MAROON}; line-height: 1.2; margin-top: 4px; }}
.kpi .val small {{ font-size: 1rem; color: {MUTED}; font-weight: 400; }}
.kpi .tgt {{ color: {MUTED}; font-size: .85rem; }}
.note {{ color: {MUTED}; font-size: .82rem; font-style: italic; }}
.post {{ background: #fff; border: 1px solid {GREY}; border-radius: 6px; padding: 14px 16px; height: 100%; }}
.post .top {{ display: flex; justify-content: space-between; color: {MUTED}; font-size: .8rem; }}
.post .t {{ font-weight: 700; margin: 8px 0 4px; }}
.post .m {{ display: flex; gap: 14px; color: {INK}; font-size: .85rem; margin-top: 10px; }}
.task {{ display: grid; grid-template-columns: 2.4fr 1.1fr .9fr 1.1fr 1.2fr; gap: 10px; align-items: center;
         padding: 10px 12px; border-bottom: 1px solid {GREY}; font-size: .92rem; }}
.task.head {{ font-weight: 700; color: {MUTED}; font-size: .8rem; }}
.clock {{ display: inline-block; font-weight: 700; font-size: .82rem; padding: 3px 10px; border-radius: 12px; color: #fff; }}
.bar {{ background: {GREY}; height: 8px; border-radius: 4px; }} .bar > div {{ height: 8px; border-radius: 4px; }}
div[data-testid="stTabs"] button p {{ font-size: .98rem; font-weight: 700; }}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ helpers
def secret(key, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


def avatar(size_css: str = "") -> str:
    p = Path(__file__).parent / "assets" / "candidate.jpg"
    if p.exists():
        return (f'<img class="av" style="{size_css}" src="data:image/jpeg;base64,'
                f'{base64.b64encode(p.read_bytes()).decode()}" alt="{CANDIDATE}">')
    return f'<div class="av" style="{size_css}">HK</div>'


def fmt(n) -> str:
    n = int(round(n)); s = str(abs(n))
    if len(s) > 3:
        head, tail, g = s[:-3], s[-3:], []
        while len(head) > 2:
            g.insert(0, head[-2:]); head = head[:-2]
        if head:
            g.insert(0, head)
        s = ",".join(g + [tail])
    return ("-" if n < 0 else "") + s


def tag(live: bool) -> str:
    return "<span class='tag live'>● LIVE</span>" if live else "<span class='tag demo'>DEMO DATA</span>"


def kpi(col, label, value, sub="", colour=NAVY):
    col.markdown(f"<div class='kpi' style='--c:{colour}'><div class='lbl'>{label}</div><div class='val'>{value}</div>"
                 f"<div class='tgt'>{sub}</div></div>", unsafe_allow_html=True)


def style(fig, h=360, legend=True):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=40, b=10), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Lato, sans-serif", color=INK, size=13),
                      title_font=dict(family="Lora, serif", size=16), showlegend=legend,
                      legend=dict(orientation="h", y=-0.15, x=0))
    fig.update_xaxes(gridcolor="#E5E7EB", zeroline=False)
    fig.update_yaxes(gridcolor="#E5E7EB", zeroline=False)
    return fig


def chart(fig, **kw):
    st.plotly_chart(style(fig, **kw), width="stretch", config={"displayModeBar": False})


def section(title: str, live: bool):
    st.markdown(f"### {title} &nbsp; {tag(live)}", unsafe_allow_html=True)


# ------------------------------------------------------------------ password
def require_password():
    if st.session_state.get("auth_ok"):
        return
    pw_secret = str(secret("app_password", "") or "")
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown(f"""<div style="text-align:center;margin-top:8vh;display:flex;flex-direction:column;align-items:center">
            {avatar("width:92px;height:92px;font-size:2rem;border-radius:50%;border:3px solid #C9A24A;display:flex;align-items:center;justify-content:center;background:#7B1F35;color:#fff;font-family:Lora,serif;font-weight:700")}
            <div class="pa" style="color:{GOLD};margin-top:10px">ਫਿਲੌਰ 2027</div>
            <div style="font-family:Lora,serif;font-size:1.6rem;font-weight:700;color:{NAVY}">Campaign Dashboard</div>
            <div style="color:{MUTED};font-size:.9rem;margin-bottom:14px">Strictly confidential · enter the password to continue</div></div>""",
                    unsafe_allow_html=True)
        if not pw_secret:
            st.error("No password has been set yet. Add app_password in the app’s Secrets.")
            st.stop()
        with st.form("login"):
            pw = st.text_input("Password", type="password", label_visibility="collapsed", placeholder="Password")
            ok = st.form_submit_button("Open dashboard", width="stretch")
        if ok:
            if hmac.compare_digest(pw.encode(), pw_secret.encode()):
                st.session_state["auth_ok"] = True
                st.rerun()
            st.error("Wrong password. Try again.")
    st.stop()


require_password()


# ------------------------------------------------------------------ data
@st.cache_data(ttl=300, show_spinner="Reading the village survey sheet…")
def load_sheet(url: str) -> pd.DataFrame:
    return S.read_sheet(url)


@st.cache_data(ttl=300)
def load_live_social(url: str):
    return S.clean_social(S.read_sheet(url))


survey_url = str(secret("survey_sheet_url", "") or "")
overrides = dict(secret("columns", {}) or {})
survey_error, raw_cols, colmap = None, [], {}
SURVEY_LIVE = False
if survey_url:
    try:
        raw = load_sheet(survey_url)
        raw_cols = list(raw.columns)
        colmap = V.match_columns(raw_cols, overrides)
        if "village" not in colmap:
            raise ValueError("no Village column")
        vs = V.prepare(raw, colmap)
        SURVEY_LIVE = len(vs) > 0
        if not SURVEY_LIVE:
            survey_error = "The sheet opened but has no responses yet."
    except Exception as e:
        survey_error = (f"Could not read the survey sheet ({type(e).__name__}). Check the link and that the sheet "
                        "is shared as ‘Anyone with the link can view’.")
if not SURVEY_LIVE:
    vs = V.demo()

social_url = str(secret("social_sheet_url", "") or "")
SOCIAL_LIVE = False
if social_url:
    try:
        posts = load_live_social(social_url)
        SOCIAL_LIVE = len(posts) > 0
    except Exception:
        SOCIAL_LIVE = False
demo_posts, followers = S.demo_social()
if not SOCIAL_LIVE:
    posts = demo_posts

TOTAL_VILLAGES = int(secret("total_villages", 0) or 0)
POLL_DEFAULT = date(2027, 2, 8)
PC = V.PARTY_COLORS
MAIN = ["AAP", "INC", "BSP", "SAD", "BJP"]

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown(f"<div style='display:flex;justify-content:center'>{avatar('width:104px;height:104px;font-size:2.2rem;border-radius:50%;border:3px solid #C9A24A;display:flex;align-items:center;justify-content:center;background:#7B1F35;color:#fff;font-family:Lora,serif;font-weight:700;object-fit:cover')}</div>"
                f"<div style='text-align:center;font-weight:700;margin-top:8px'>{CANDIDATE}</div>"
                "<div class='pa' style='text-align:center;color:#7B1F35'>ਹਲਕਾ ਫਿਲੌਰ</div>", unsafe_allow_html=True)
    st.divider()
    teams = sorted(vs.team_short.unique())
    pick_team = st.multiselect("Teams", teams, placeholder="All teams")
    pick_v = st.multiselect("Villages", sorted(vs.village.unique()), placeholder="All villages")
    poll_date = st.date_input("Polling day", POLL_DEFAULT, min_value=date(2027, 1, 15), max_value=date(2027, 4, 30),
                              format="DD/MM/YYYY", help="Not announced yet. Change it the day the ECI announces.")
    st.divider()
    st.markdown(f"Village survey: {tag(SURVEY_LIVE)}<br>Social media: {tag(SOCIAL_LIVE)}<br>Campaign clock: {tag(False)}",
                unsafe_allow_html=True)
    if SURVEY_LIVE and st.button("Refresh survey now", width="stretch"):
        load_sheet.clear(); st.rerun()
    if st.button("Log out", width="stretch"):
        st.session_state["auth_ok"] = False; st.rerun()

v = vs.copy()
if pick_team:
    v = v[v.team_short.isin(pick_team)]
if pick_v:
    v = v[v.village.isin(pick_v)]

today = date.today()
days_left = (poll_date - today).days
w = v.voters.fillna(v.voters.median() if v.voters.notna().any() else 1)


def weighted_estimate(df: pd.DataFrame) -> pd.Series:
    """Village estimates averaged across villages, each village weighted by its voters."""
    if df.empty:
        return pd.Series(dtype=float)
    ww = df.voters.fillna(df.voters.median() if df.voters.notna().any() else 1)
    rows = []
    for share, wt in zip(df.est_share, ww):
        if share:
            rows.append({k: val * wt for k, val in share.items()} | {"_w": wt})
    if not rows:
        return pd.Series(dtype=float)
    t = pd.DataFrame(rows).fillna(0)
    out = t.drop(columns="_w").sum() / t["_w"].sum()
    return out.reindex([p for p in V.PARTY_ORDER if p in out.index])


# ------------------------------------------------------------------ hero
st.markdown(f"""
<div class="hero">{avatar()}
  <div class="who">
    <div class="pa-title">ਮਿਸ਼ਨ ਫਿਲੌਰ 2027</div>
    <div class="title">Campaign Dashboard</div>
    <div class="sub">{CANDIDATE} · Halka 30, Phillaur (SC) · Jalandhar</div>
  </div>
  <div class="right"><div class="of">Days to polling</div><div class="n">{max(days_left, 0)}</div>
    <div class="of">{today:%d %b %Y} · poll {poll_date:%d %b}</div></div>
</div>""", unsafe_allow_html=True)

if SURVEY_LIVE:
    last = vs.timestamp.max()
    st.success(f"Village survey is live from the Google Sheet: {len(vs)} villages · "
               f"{len({b for bl in vs.booths for b in bl})} booths"
               + (f" · last entry {last:%d %b, %I:%M %p}" if pd.notna(last) else "") + ". Refreshes every 5 minutes.")
else:
    st.warning((survey_error + " " if survey_error else "")
               + "Showing demo village data. Add survey_sheet_url in Secrets to switch to the live sheet.")

tabs = st.tabs(["Overview", "Villages", "Problems", "Harjot ji & votes", "Local leaders", "Survey progress",
                "Social media posts", "Social analytics", "Campaign clock", "Data sources"])

# ================================================================ OVERVIEW
with tabs[0]:
    section("Where the halka stands", SURVEY_LIVE)
    est = weighted_estimate(v)
    booths_cov = len({b for bl in v.booths for b in bl})
    c = st.columns(5)
    kpi(c[0], "Villages surveyed", f"{len(v)}" + (f"<small> / {TOTAL_VILLAGES}</small>" if TOTAL_VILLAGES else ""),
        f"{booths_cov} booths covered")
    kpi(c[1], "Voters in these villages", fmt(v.voters.sum()) if v.voters.notna().any() else "—",
        "As noted by the teams (approx.)")
    kpi(c[2], "People met in groups", fmt(v.people_met.sum()) if v.people_met.notna().any() else "—",
        f"in {int(v.groups_n.sum()) if v.groups_n.notna().any() else '—'} groups")
    lead_counts = v.lead.value_counts()
    kpi(c[3], "AAP ahead in", f"{int(lead_counts.get('AAP', 0))}<small> / {len(v)} villages</small>",
        "By the team’s village estimate", PC["AAP"])
    kpi(c[4], "Villages that mention Harjot ji", f"{int(v.mentions_cand.sum())}<small> / {len(v)}</small>",
        "Visits, connect, help — see ‘Harjot ji & votes’", MAROON)

    st.write("")
    c1, c2 = st.columns(2)
    with c1:
        if len(est):
            fig = go.Figure(go.Bar(x=est.index, y=est.values * 100, marker_color=[PC.get(p, "#999") for p in est.index],
                                   text=[f"{x:.0%}" for x in est.values], textposition="outside"))
            fig.update_yaxes(title="%", range=[0, est.max() * 100 * 1.2])
            fig.update_layout(title="Party support — team’s village estimate (weighted by voters)")
            chart(fig, legend=False)
    with c2:
        grp = pd.Series({p: v[f"grp_{p}"].sum() for p in V.PARTY_ORDER})
        grp = grp[grp > 0]
        if len(grp):
            fig = go.Figure(go.Bar(x=grp.index, y=grp.values, marker_color=[PC.get(p, "#999") for p in grp.index],
                                   text=[f"{int(x)} ({x / grp.sum():.0%})" for x in grp.values], textposition="outside"))
            fig.update_yaxes(title="People", range=[0, grp.max() * 1.2])
            fig.update_layout(title="What the people we met said (head count)")
            chart(fig, legend=False)

    st.markdown("### Village by village")
    order = v.sort_values(["lead", "est_AAP"], ascending=[True, False])
    fig = go.Figure()
    for p in V.PARTY_ORDER:
        col = f"est_{p}"
        if order[col].notna().any():
            fig.add_trace(go.Bar(y=order.village, x=order[col].fillna(0) * 100, name=p, orientation="h",
                                 marker_color=PC.get(p, "#999")))
    fig.update_layout(barmode="stack", title="Party support in each village (team’s estimate)")
    fig.update_yaxes(autorange="reversed"); fig.update_xaxes(title="%", range=[0, 100])
    chart(fig, h=max(380, 26 * len(order) + 140))
    st.markdown("<div class='note'>Teams write support in different ways (‘APP 60%’, ‘30 app’, ‘AAP-15’). The dashboard reads "
                "them all and scales each village to 100%. Where a team wrote head counts instead of %, those are scaled too.</div>",
                unsafe_allow_html=True)

# ================================================================ VILLAGES
with tabs[1]:
    section("Village register", SURVEY_LIVE)
    q = st.text_input("Search a village or booth number", placeholder="e.g. Atti or 192")
    t = v.copy()
    if q:
        t = t[t.village.str.contains(q, case=False) | t.booths.map(lambda bl: q.strip() in map(str, bl))]
    table = pd.DataFrame({
        "Village": t.village, "Booths": t.booths.map(lambda bl: ", ".join(map(str, bl))), "Team": t.team_short,
        "Date": t.timestamp.dt.strftime("%d %b"), "Ahead": t.lead,
        **{p: t[f"est_{p}"].round(2) for p in MAIN if t[f"est_{p}"].notna().any()},
        "Voters (approx.)": t.voters, "SC share (approx.)": t.sc_share.round(2),
        "Sarpanch party": t.sarpanch_party, "Mentions Harjot ji": t.mentions_cand,
        "Problems": t.issues.map(lambda x: ", ".join(x)),
    })
    cfg = {p: st.column_config.ProgressColumn(p, min_value=0, max_value=1, format="percent") for p in MAIN}
    cfg["SC share (approx.)"] = st.column_config.NumberColumn(format="percent")
    st.dataframe(table, width="stretch", hide_index=True, height=min(620, 38 + 35 * len(table)), column_config=cfg)
    st.download_button("Download this view as CSV", table.to_csv(index=False).encode("utf-8"),
                       file_name="phillaur_villages.csv", mime="text/csv")

    st.markdown("### Village profile")
    if len(t):
        name = st.selectbox("Open a village", t.village.tolist(), label_visibility="collapsed")
        r = t[t.village == name].iloc[0]
        c = st.columns(4)
        kpi(c[0], "Booths", ", ".join(map(str, r.booths)) or "—")
        kpi(c[1], "Voters (approx.)", fmt(r.voters) if pd.notna(r.voters) else "—")
        kpi(c[2], "Ahead", r.lead, "Team’s estimate", PC.get(r.lead, NAVY))
        kpi(c[3], "Surveyed by", r.team_short, f"{r.timestamp:%d %b %Y}" if pd.notna(r.timestamp) else "")
        st.write("")
        show = ["group_support", "village_support", "why", "shift", "problems", "remarks_party", "sarpanch",
                "sarpanch_work", "panches", "influencers", "pop_voters", "communities", "abroad", "facilities",
                "remarks_village"]
        rows = "".join(
            f"<tr><td style='padding:8px 12px;color:{MUTED};width:240px;vertical-align:top'>{V.LABELS[k]}</td>"
            f"<td style='padding:8px 12px;white-space:pre-wrap'>{V.mask_phones(r.get(k)) or '—'}</td></tr>"
            for k in show if k in r.index)
        st.markdown(f"<table style='width:100%;border-collapse:collapse;font-size:.92rem'>{rows}</table>",
                    unsafe_allow_html=True)
        st.markdown("<div class='note'>Phone numbers are hidden on screen (98xxxxxx01). The full numbers stay in the Google Sheet.</div>",
                    unsafe_allow_html=True)

# ================================================================ PROBLEMS
with tabs[2]:
    section("What villages want fixed", SURVEY_LIVE)
    ex = v[["village", "issues"]].explode("issues").dropna()
    if ex.empty:
        st.info("No problems recorded yet.")
    else:
        cnt = ex.issues.value_counts().sort_values()
        fig = go.Figure(go.Bar(y=cnt.index, x=cnt.values, orientation="h", marker_color=MAROON,
                               text=[f"{x} of {len(v)} villages" for x in cnt.values], textposition="outside"))
        fig.update_xaxes(range=[0, cnt.max() * 1.35], title="Villages")
        fig.update_layout(title="Problems raised, by number of villages")
        chart(fig, h=max(340, 30 * len(cnt) + 100), legend=False)
        st.markdown("### Which villages, for each problem")
        st.markdown("<div class='note'>Use this to plan visits and promises: one road or dispensary announcement "
                    "can cover several villages at once.</div>", unsafe_allow_html=True)
        grid = ex.groupby("issues").village.apply(lambda x: ", ".join(sorted(x))).reindex(cnt.index[::-1])
        st.dataframe(pd.DataFrame({"Problem": grid.index, "Villages": cnt.reindex(grid.index).values,
                                   "Where": grid.values}), width="stretch", hide_index=True)
        with st.expander("What the teams wrote (raw)"):
            st.dataframe(pd.DataFrame({"Village": v.village, "Main problems": v.problems.map(V.mask_phones)
                                       if "problems" in v else "", "Remarks": v.get("remarks_village", "").map(V.mask_phones)}),
                         width="stretch", hide_index=True)

# ================================================================ HARJOT JI & VOTES
with tabs[3]:
    section("Harjot ji and the vote", SURVEY_LIVE)
    c1, c2 = st.columns(2)
    with c1:
        rs = v.reasons.explode().dropna().value_counts().sort_values()
        if len(rs):
            fig = go.Figure(go.Bar(y=rs.index, x=rs.values, orientation="h",
                                   marker_color=[MAROON if "Harjot" in i else NAVY for i in rs.index],
                                   text=rs.values, textposition="outside"))
            fig.update_xaxes(range=[0, rs.max() * 1.3], title="Villages")
            fig.update_layout(title="Why people back their party")
            chart(fig, legend=False)
    with c2:
        sh = v.dropna(subset=["shift_from"])
        if len(sh):
            flows = sh.groupby(["shift_from", "shift_to"]).size().reset_index(name="n").sort_values("n")
            labels = [f"{a} → {b}" for a, b in zip(flows.shift_from, flows.shift_to)]
            fig = go.Figure(go.Bar(y=labels, x=flows.n, orientation="h", marker_color=GOLD, text=flows.n,
                                   textposition="outside"))
            fig.update_xaxes(range=[0, flows.n.max() * 1.3], title="Villages")
            fig.update_layout(title="Votes shifting since the last election")
            chart(fig, legend=False)
    st.markdown(f"### What villages say about Harjot ji &nbsp; <span class='note'>{int(v.mentions_cand.sum())} of {len(v)} villages</span>",
                unsafe_allow_html=True)
    qs = v[v.mentions_cand]
    if qs.empty:
        st.info("No mentions yet.")
    else:
        for r in qs.itertuples():
            items = "".join(f"<li>{q_}</li>" for q_ in r.cand_quotes)
            st.markdown(f"<div style='border-left:4px solid {MAROON};padding:6px 14px;margin:8px 0;background:{PAPER}'>"
                        f"<b>{r.village}</b> <span class='note'>· {r.team_short}</span><ul style='margin:4px 0'>{items}</ul></div>",
                        unsafe_allow_html=True)
    no = v[~v.mentions_cand].village.tolist()
    if no:
        st.markdown(f"**No mention of Harjot ji yet:** {', '.join(no)}")
        st.markdown("<div class='note'>Not a bad sign by itself, but these are good villages for her next visits.</div>",
                    unsafe_allow_html=True)

# ================================================================ LOCAL LEADERS
with tabs[4]:
    section("Sarpanches and influential people", SURVEY_LIVE)
    c1, c2 = st.columns(2)
    with c1:
        sp = v.sarpanch_party.value_counts()
        pal = {**PC, "Independent": "#8C6D62", "Not given": GREY}
        fig = go.Figure(go.Bar(x=sp.index, y=sp.values, marker_color=[pal.get(p, GREY) for p in sp.index],
                               text=sp.values, textposition="outside"))
        fig.update_yaxes(range=[0, sp.max() * 1.25])
        fig.update_layout(title="Sarpanch’s party")
        chart(fig, legend=False)
    with c2:
        wk = v.sarpanch_work_by.value_counts()
        fig = go.Figure(go.Bar(x=wk.index, y=wk.values, marker_color=NAVY, text=wk.values, textposition="outside"))
        fig.update_yaxes(range=[0, wk.max() * 1.25])
        fig.update_layout(title="Who actually does the sarpanch’s work")
        chart(fig, legend=False)
    st.markdown("<div class='note'>Where the husband or someone else runs the panchayat, that person is the one to meet.</div>",
                unsafe_allow_html=True)
    st.markdown("### Contacts by village")
    lead_tbl = pd.DataFrame({"Village": v.village, "Sarpanch": v.get("sarpanch", "").map(V.mask_phones),
                             "Party": v.sarpanch_party, "Work done by": v.get("sarpanch_work", "").map(V.mask_phones),
                             "Influential people": v.get("influencers", "").map(V.mask_phones)})
    st.dataframe(lead_tbl, width="stretch", hide_index=True, height=min(620, 38 + 60 * len(lead_tbl)))

# ================================================================ SURVEY PROGRESS
with tabs[5]:
    section("Survey progress", SURVEY_LIVE)
    c = st.columns(4)
    kpi(c[0], "Villages done", f"{len(vs)}" + (f"<small> / {TOTAL_VILLAGES}</small>" if TOTAL_VILLAGES else ""),
        f"{TOTAL_VILLAGES - len(vs)} to go" if TOTAL_VILLAGES else "Set total_villages in Secrets to see what’s left")
    kpi(c[1], "Booths covered", str(len({b for bl in vs.booths for b in bl})))
    recent = vs[vs.timestamp.dt.date >= today - timedelta(days=7)] if vs.timestamp.notna().any() else vs.iloc[0:0]
    kpi(c[2], "Last 7 days", f"{len(recent)} villages")
    kpi(c[3], "Teams active", str(vs.team_short.nunique()))
    if vs.timestamp.notna().any():
        daily = vs.groupby(vs.timestamp.dt.date).size()
        cum = daily.cumsum()
        fig = go.Figure()
        fig.add_trace(go.Bar(x=[str(d) for d in daily.index], y=daily.values, name="Villages a day", marker_color=NAVY))
        fig.add_trace(go.Scatter(x=[str(d) for d in cum.index], y=cum.values, name="Total", yaxis="y2",
                                 line=dict(color=MAROON, width=3)))
        if TOTAL_VILLAGES:
            fig.add_hline(y=TOTAL_VILLAGES, yref="y2", line=dict(color=GOLD, dash="dot"))
        fig.update_layout(title="Villages surveyed", yaxis2=dict(overlaying="y", side="right", showgrid=False))
        chart(fig)
    tp = vs.groupby("team_short").agg(Villages=("village", "count"), Booths=("booths", lambda x: len({b for bl in x for b in bl})),
                                      **{"Last entry": ("timestamp", "max")})
    tp["Last entry"] = tp["Last entry"].dt.strftime("%d %b %I:%M %p")
    tp["Members (as typed)"] = vs.groupby("team_short").team.agg(lambda x: x.value_counts().index[0])
    st.markdown("**By team**")
    st.dataframe(tp.sort_values("Villages", ascending=False), width="stretch")

# ================================================================ SOCIAL POSTS
with tabs[6]:
    section("Social media posts", SOCIAL_LIVE)
    p = posts.copy()
    p["engagement"] = p.likes + p.comments + p.shares
    c1, c2, c3 = st.columns([1, 1, 1])
    plat = c1.multiselect("Platform", sorted(p.platform.unique()), placeholder="All platforms")
    typ = c2.multiselect("Post type", sorted(p.type.unique()), placeholder="All types")
    sort = c3.selectbox("Sort by", ["Newest", "Most reach", "Most engagement"])
    if plat:
        p = p[p.platform.isin(plat)]
    if typ:
        p = p[p.type.isin(typ)]
    p = p.sort_values({"Newest": "date", "Most reach": "reach", "Most engagement": "engagement"}[sort], ascending=False)
    wk = p[p.date >= today - timedelta(days=7)]
    c = st.columns(4)
    kpi(c[0], "Posts this week", fmt(len(wk)), f"{fmt(len(p))} in total")
    kpi(c[1], "Reach this week", fmt(wk.reach.sum()), "People who saw a post")
    kpi(c[2], "Engagement this week", fmt(wk.engagement.sum()), "Likes + comments + shares")
    kpi(c[3], "Best post type", p.groupby("type").reach.mean().idxmax() if len(p) else "—", "Highest average reach", GOLD)
    st.write("")
    icon = {"Facebook": "📘", "Instagram": "📸", "YouTube": "▶️", "X": "✖️"}
    cards = p.head(12)
    for i in range(0, len(cards), 4):
        cols = st.columns(4)
        for col, r in zip(cols, cards.iloc[i:i + 4].itertuples()):
            link = getattr(r, "link", None)
            title = f"<a href='{link}' target='_blank'>{r.topic}</a>" if isinstance(link, str) and link.startswith("http") else r.topic
            col.markdown(f"""<div class='post'><div class='top'><span>{icon.get(r.platform, '•')} {r.platform}</span>
                <span>{pd.Timestamp(r.date):%d %b}</span></div><div class='t'>{title}</div>
                <div class='note' style='font-style:normal'>{r.type}</div>
                <div class='m'><span>👁 {fmt(r.reach)}</span><span>👍 {fmt(r.likes)}</span><span>💬 {fmt(r.comments)}</span>
                <span>↗ {fmt(r.shares)}</span></div></div>""", unsafe_allow_html=True)
        st.write("")
    with st.expander("All posts as a table"):
        st.dataframe(p.drop(columns=["hour"], errors="ignore"), width="stretch", hide_index=True)
    st.markdown("<div class='note'>To make this live: keep a Google Sheet with one row per post (date, platform, type, "
                "topic, reach, likes, comments, shares, link) and add social_sheet_url in Secrets.</div>",
                unsafe_allow_html=True)

# ================================================================ SOCIAL ANALYTICS
with tabs[7]:
    section("Social analytics", SOCIAL_LIVE)
    f = followers
    latest = f[f.date == f.date.max()].set_index("platform").followers
    month_ago = f[f.date == f.date.max() - timedelta(days=30)].set_index("platform").followers
    c = st.columns(len(latest))
    for col, (pl, v) in zip(c, latest.items()):
        gain = v - month_ago.get(pl, v)
        kpi(col, f"{pl} followers", fmt(v), f"+{fmt(gain)} in 30 days" if gain >= 0 else f"{fmt(gain)} in 30 days")
    st.write("")
    c1, c2 = st.columns(2)
    with c1:
        fig = go.Figure()
        pal = {"Facebook": NAVY, "Instagram": MAROON, "YouTube": GOLD, "X": MUTED}
        for pl in latest.index:
            d = f[f.platform == pl]
            fig.add_trace(go.Scatter(x=d.date, y=d.followers, name=pl, line=dict(color=pal.get(pl, NAVY), width=3)))
        fig.update_layout(title="Followers over time")
        chart(fig)
    with c2:
        pp = posts.assign(engagement=posts.likes + posts.comments + posts.shares)
        wk_ = pp.assign(week=pd.to_datetime(pp.date).dt.to_period("W").dt.start_time).groupby("week").reach.sum()
        fig = go.Figure(go.Bar(x=wk_.index, y=wk_.values, marker_color=NAVY))
        fig.update_layout(title="Weekly reach")
        chart(fig, legend=False)
    c1, c2 = st.columns(2)
    with c1:
        bt = pp.groupby("type").agg(reach=("reach", "mean"), eng=("engagement", "mean")).sort_values("reach")
        fig = go.Figure(go.Bar(y=bt.index, x=bt.reach, orientation="h", marker_color=MAROON,
                               text=[fmt(x) for x in bt.reach], textposition="outside"))
        fig.update_xaxes(range=[0, bt.reach.max() * 1.2])
        fig.update_layout(title="Average reach by post type")
        chart(fig, legend=False)
    with c2:
        bh = pp.groupby("hour").engagement.mean()
        fig = go.Figure(go.Bar(x=[f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}" for h in bh.index], y=bh.values,
                               marker_color=GOLD))
        fig.update_layout(title="Best time to post (avg engagement)")
        chart(fig, legend=False)
    top = pp.sort_values("engagement", ascending=False).head(5)
    st.markdown("**Top 5 posts**")
    st.dataframe(top[["date", "platform", "type", "topic", "reach", "engagement"]], width="stretch", hide_index=True)
    st.markdown("<div class='note'>Follower counts are demo until connected (Meta Business Suite export or a scraper "
                "writing into the social sheet).</div>", unsafe_allow_html=True)

# ================================================================ CAMPAIGN CLOCK
with tabs[8]:
    section("Campaign clock", False)
    ist = timezone(timedelta(hours=5, minutes=30))
    target_ms = int(datetime(poll_date.year, poll_date.month, poll_date.day, 7, tzinfo=ist).timestamp() * 1000)
    clock_html = f"""
    <div style="background:{NAVY};border-radius:6px;padding:18px 24px;font-family:Lato,'Segoe UI',sans-serif;color:#fff;
                display:flex;align-items:center;gap:28px;flex-wrap:wrap">
      <div style="flex:1;min-width:220px"><div style="color:{GOLD};font-size:15px">ਚੋਣਾਂ ਤੱਕ · Time left to polling</div>
        <div style="color:#C9CED6;font-size:13px;margin-top:4px">{poll_date:%A %d %B %Y}, 7:00 AM · assumed until the ECI announces</div></div>
      <div id="clk" style="display:flex;gap:14px"></div></div>
    <script>
      const target = {target_ms}; const box = document.getElementById('clk');
      const cell = (n, l) => `<div style="text-align:center;min-width:64px"><div style="font-family:Georgia,serif;font-size:38px;font-weight:700;color:{GOLD};line-height:1">${{n}}</div><div style="font-size:12px;color:#C9CED6;margin-top:4px">${{l}}</div></div>`;
      function tick() {{ let ms = Math.max(0, target - Date.now());
        const d = Math.floor(ms / 864e5); ms -= d * 864e5; const h = Math.floor(ms / 36e5); ms -= h * 36e5;
        const m = Math.floor(ms / 6e4); const s = Math.floor((ms - m * 6e4) / 1e3); const p = x => String(x).padStart(2, '0');
        box.innerHTML = cell(d, 'days') + cell(p(h), 'hours') + cell(p(m), 'minutes') + cell(p(s), 'seconds'); }}
      tick(); setInterval(tick, 1000);
    </script>"""
    if hasattr(st, "iframe"):
        st.iframe(clock_html, height=120)
    else:
        import streamlit.components.v1 as components
        components.html(clock_html, height=120)

    covered = vs.village.nunique()
    tot = TOTAL_VILLAGES or max(covered, 1) * 3
    T = [  # task, team, start, due, progress
        ("Survey every village — Round 1", "Survey", date(2026, 12, 8), poll_date - timedelta(days=45), min(1, covered / tot)),
        ("Contact list of sarpanches and influencers per village", "Data", date(2026, 12, 15), poll_date - timedelta(days=40), None),
        ("Social pages: one reel a day", "Digital", date(2026, 12, 1), poll_date - timedelta(days=1), None),
        ("Booth committees in every booth", "Ground", date(2026, 12, 20), poll_date - timedelta(days=30), None),
        ("Women's meetings in every zone", "Outreach", date(2027, 1, 1), poll_date - timedelta(days=25), None),
        ("Form 6 for first-time voters, before nominations close", "Ground", date(2027, 1, 1), poll_date - timedelta(days=28), None),
        ("Visit every surveyed village that doesn’t mention Harjot ji yet", "Village visits", date(2026, 12, 20), poll_date - timedelta(days=10), None),
        ("Train a booth agent for every booth", "Ground", date(2027, 1, 10), poll_date - timedelta(days=5), None),
        ("Polling-day war room ready", "Strategy", poll_date - timedelta(days=7), poll_date - timedelta(days=1), None),
    ]
    rows = ["<div class='task head'><div>Task</div><div>Team</div><div>Due</div><div>Clock</div><div>Progress</div></div>"]
    for task, team, start, due, prog in sorted(T, key=lambda t: t[3]):
        span = max(1, (due - start).days)
        exp_ = min(1, max(0, (today - start).days / span))
        prg = exp_ if prog is None else prog
        left = (due - today).days
        if prg >= 0.995:
            clk, bg = "✓ Done", NAVY
        elif today < start:
            clk, bg = f"Starts in {(start - today).days} days", MUTED
        elif left < 0:
            clk, bg = f"{-left} days late", MAROON
        else:
            clk, bg = f"⏱ {left} days left", MAROON if left <= 3 else (GOLD if left <= 10 else NAVY)
        rows.append(f"<div class='task'><div>{task}</div><div class='note' style='font-style:normal'>{team}</div>"
                    f"<div>{due:%a %d %b}</div><div><span class='clock' style='background:{bg}'>{clk}</span></div>"
                    f"<div><div class='bar'><div style='width:{prg * 100:.0f}%;background:{NAVY}'></div></div>"
                    f"<span class='note' style='font-style:normal'>{prg:.0%}</span></div></div>")
    st.markdown("".join(rows), unsafe_allow_html=True)
    st.markdown("<div class='note'>The survey task uses live village coverage; the other tasks are demo until their teams report.</div>",
                unsafe_allow_html=True)

# ================================================================ DATA SOURCES
with tabs[9]:
    st.markdown("### Data sources")
    st.markdown(f"""
| Component | Status | Source |
|---|---|---|
| Village survey | {'🟢 Live' if SURVEY_LIVE else '🟠 Demo'} | {'Google Sheet (Phillaur Village Survey Responses)' if survey_url else 'Not connected — add survey_sheet_url'} |
| Social media posts and analytics | {'🟢 Live' if SOCIAL_LIVE else '🟠 Demo'} | {'Google Sheet' if social_url else 'Not connected — add social_sheet_url'} |
| Campaign clock | 🟠 Demo | Survey coverage is live; other tasks to connect |
""")
    if raw_cols:
        st.markdown("#### How the sheet’s columns were read")
        st.dataframe(pd.DataFrame([{"Dashboard field": V.LABELS[k], "Sheet column": colmap.get(k, "— not found —")}
                                   for k in V.COLS]), width="stretch", hide_index=True)
        st.markdown("If a column is matched wrongly, fix it in Secrets, for example:")
        st.code('[columns]\nvillage = "Village / गाँव / ਪਿੰਡ"', language="toml")
    if survey_error:
        st.error(survey_error)
    st.markdown("#### Settings (in .streamlit/secrets.toml or the app’s Secrets)")
    st.code('app_password = "choose-a-password"\n'
            'survey_sheet_url = "https://docs.google.com/spreadsheets/d/…/edit?gid=…"\n'
            '# optional\nsocial_sheet_url = ""\ntotal_villages = 0        # villages in the halka', language="toml")
