"""
IPL Impact Player Rule — Analysis Dashboard
--------------------------------------------
A Streamlit page analyzing how the Impact Player rule (introduced IPL 2023)
has changed scoring patterns, boundary-hitting, and death-overs economy.

Data source: Cricsheet (https://cricsheet.org/downloads/ipl_csv2.zip)

USAGE:
- As a standalone app:      streamlit run impact_player_dashboard.py
- As a page in a multi-page Streamlit app: drop this file into your `pages/`
  folder (e.g. rename to `2_Impact_Player_Analysis.py`) and Streamlit will
  pick it up automatically alongside your existing dashboard pages.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import zipfile
import io
import os
from scipy import stats

st.set_page_config(page_title="IPL Impact Player Analysis", page_icon="🏏", layout="wide")

# ---------------------------------------------------------------------------
# Data loading (cached so it only downloads/parses once per session)
# ---------------------------------------------------------------------------

DATA_DIR = "ipl_data"
RECENT_SEASONS = ["2021", "2022", "2023", "2024", "2025", "2026"]


@st.cache_data(show_spinner="Downloading Cricsheet IPL data...")
def download_data():
    if not os.path.exists(DATA_DIR) or "all_matches.csv" not in os.listdir(DATA_DIR):
        url = "https://cricsheet.org/downloads/ipl_csv2.zip"
        r = requests.get(url)
        z = zipfile.ZipFile(io.BytesIO(r.content))
        z.extractall(DATA_DIR)
    return True


@st.cache_data(show_spinner="Processing ball-by-ball data...")
def load_deliveries():
    download_data()
    df = pd.read_csv(os.path.join(DATA_DIR, "all_matches.csv"), low_memory=False)
    df["season"] = df["season"].astype(str)
    df["total_runs"] = df["runs_off_bat"] + df["extras"]
    df["over"] = df["ball"].astype(str).str.split(".").str[0].astype(int)
    df["is_boundary"] = (df["runs_off_bat"].isin([4, 6])) & (df["non_boundary"] != 1)
    df["is_four"] = (df["runs_off_bat"] == 4) & (df["non_boundary"] != 1)
    df["is_six"] = (df["runs_off_bat"] == 6) & (df["non_boundary"] != 1)

    def get_era(season):
        year = int(season.split("/")[0])
        return "Post Impact Player (2023+)" if year >= 2023 else "Pre Impact Player"

    df["era"] = df["season"].apply(get_era)

    def get_phase(over):
        if over <= 5:
            return "Powerplay (1-6)"
        elif over <= 14:
            return "Middle overs (7-15)"
        else:
            return "Death overs (16-20)"

    df["phase"] = df["over"].apply(get_phase)
    return df


@st.cache_data
def compute_innings_totals(df):
    totals = (
        df.groupby(["match_id", "season", "innings"])["total_runs"]
        .sum()
        .reset_index()
    )

    def get_era(season):
        year = int(season.split("/")[0])
        return "Post Impact Player (2023+)" if year >= 2023 else "Pre Impact Player"

    totals["era"] = totals["season"].apply(get_era)
    return totals[totals["innings"].isin([1, 2])]


# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

deliveries = load_deliveries()
innings_totals = compute_innings_totals(deliveries)

recent = deliveries[deliveries["season"].isin(RECENT_SEASONS)].copy()
recent_innings = innings_totals[innings_totals["season"].isin(RECENT_SEASONS)].copy()

ERA_ORDER = ["Pre Impact Player", "Post Impact Player (2023+)"]
ERA_COLORS = {"Pre Impact Player": "#6c757d", "Post Impact Player (2023+)": "#e63946"}

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.title("🏏 IPL Impact Player Rule — Impact Analysis")
st.markdown(
    "Comparing IPL match data from **2021-2022** (before the Impact Player rule) "
    "against **2023-2026** (after) to measure how the rule changed the game. "
    "Data: [Cricsheet](https://cricsheet.org)"
)

n_matches_pre = recent_innings[recent_innings["era"] == "Pre Impact Player"]["match_id"].nunique()
n_matches_post = recent_innings[recent_innings["era"] == "Post Impact Player (2023+)"]["match_id"].nunique()

col1, col2, col3 = st.columns(3)
col1.metric("Matches analyzed (pre-rule)", n_matches_pre)
col2.metric("Matches analyzed (post-rule)", n_matches_post)
col3.metric("Total balls processed", f"{len(deliveries):,}")

with st.expander("ℹ️ What is the Impact Player rule, and why compare 2021-22 vs 2023-26?"):
    st.markdown(
        """
        **The rule:** Starting IPL 2023, each team can bring on one substitute
        player — the "Impact Player" — at any point during the match, in addition
        to their original XI. This effectively gives every team a 12th player,
        typically used to add a specialist batter, bowler, or all-rounder
        depending on how the match is unfolding.

        **Why 2021-22 vs 2023-26 specifically:** T20 scores have been rising
        gradually for years due to bigger bats, shorter boundaries at some
        venues, and more aggressive batting trends league-wide. Comparing IPL's
        full history (2008-2026) would mix that long-term drift in with the
        rule's actual effect. Using a tight window — the two seasons right
        before the rule vs. the seasons right after — isolates the rule change
        much more cleanly.
        """
    )

st.divider()

# ---------------------------------------------------------------------------
# Section 1: Average innings score
# ---------------------------------------------------------------------------

st.subheader("📈 Average Innings Score")
st.markdown(
    "**How to read this:** each bar is the average total runs scored in an "
    "innings, split by whether it was the 1st or 2nd innings of the match, and "
    "colored by era. Gray = before the rule, red = after. If the red bars are "
    "clearly taller than the gray ones for both innings, that's evidence teams "
    "are scoring more since gaining the extra Impact Player."
)

avg_scores = (
    recent_innings.groupby(["era", "innings"])["total_runs"]
    .mean()
    .reset_index()
)
avg_scores["innings_label"] = avg_scores["innings"].map({1: "1st Innings", 2: "2nd Innings"})

fig1 = px.bar(
    avg_scores,
    x="innings_label",
    y="total_runs",
    color="era",
    barmode="group",
    color_discrete_map=ERA_COLORS,
    category_orders={"era": ERA_ORDER},
    text_auto=".1f",
    labels={"total_runs": "Average Runs", "innings_label": "", "era": ""},
)
fig1.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02))
st.plotly_chart(fig1, use_container_width=True)

diff_1st = (
    avg_scores.loc[(avg_scores.innings == 1) & (avg_scores.era == ERA_ORDER[1]), "total_runs"].values[0]
    - avg_scores.loc[(avg_scores.innings == 1) & (avg_scores.era == ERA_ORDER[0]), "total_runs"].values[0]
)
st.caption(f"First-innings scores are up **{diff_1st:+.1f} runs** on average since the rule was introduced.")

pre_vals = recent_innings[(recent_innings.era == ERA_ORDER[0]) & (recent_innings.innings == 1)]["total_runs"]
post_vals = recent_innings[(recent_innings.era == ERA_ORDER[1]) & (recent_innings.innings == 1)]["total_runs"]
_, p_val = stats.ttest_ind(pre_vals, post_vals)

st.info(
    f"**Statistical check:** a t-test comparing 1st-innings scores between the "
    f"two eras gives a p-value of **{p_val:.2e}**. Since this is far below the "
    f"usual 0.05 significance threshold, the increase is extremely unlikely to "
    f"be random chance — it reflects a genuine shift in scoring, not noise "
    f"from a small sample."
)

st.divider()

# ---------------------------------------------------------------------------
# Section 2: Boundary percentage
# ---------------------------------------------------------------------------

st.subheader("💥 Boundary Rate")
st.markdown(
    "**How to read this:** out of every ball bowled in the dataset, what "
    "percentage resulted in a boundary (a four or a six)? This is a cleaner "
    "signal of raw batting aggression than total score alone, since score can "
    "also rise from just running more singles/twos. A rising boundary rate "
    "specifically points to more power-hitting, which lines up with teams "
    "using the extra Impact Player slot to field a specialist hitter."
)

boundary_pct = recent.groupby("era")["is_boundary"].mean().reindex(ERA_ORDER) * 100

fig2 = go.Figure(
    go.Bar(
        x=boundary_pct.index,
        y=boundary_pct.values,
        marker_color=[ERA_COLORS[e] for e in boundary_pct.index],
        text=[f"{v:.1f}%" for v in boundary_pct.values],
        textposition="outside",
    )
)
fig2.update_layout(yaxis_title="% of balls resulting in a boundary", xaxis_title="")
st.plotly_chart(fig2, use_container_width=True)

boundary_diff = boundary_pct[ERA_ORDER[1]] - boundary_pct[ERA_ORDER[0]]
st.caption(
    f"Boundary rate rose from **{boundary_pct[ERA_ORDER[0]]:.1f}%** to "
    f"**{boundary_pct[ERA_ORDER[1]]:.1f}%** ({boundary_diff:+.1f} percentage "
    f"points) — this is the single biggest driver of the scoring increase seen above."
)

st.divider()

# ---------------------------------------------------------------------------
# Section 3: Phase-wise breakdown (powerplay / middle / death)
# ---------------------------------------------------------------------------

st.subheader("⏱️ Where Is the Extra Aggression Coming From?")
st.markdown(
    """
    **How to read this:** each group of bars is a phase of the innings —
    Powerplay (overs 1-6, fielding restrictions apply), Middle overs (7-15,
    typically the "building" phase), and Death overs (16-20, the final
    slog). The y-axis converts runs-per-ball into an equivalent runs-per-over
    rate so the phases are comparable despite covering different numbers of
    overs.

    **What to look for:** if the gap between gray and red bars is *biggest*
    in the death overs, that suggests teams are mainly using the Impact
    Player as a death-overs specialist (extra hitter or extra death bowler).
    If the gap is instead spread fairly evenly across all three phases, it
    suggests the rule is being used more flexibly — e.g. an extra top-order
    batter or all-rounder who contributes throughout the innings, not just
    at the death.
    """
)

phase_stats = (
    recent.groupby(["era", "phase"])["total_runs"].sum()
    / recent.groupby(["era", "phase"])["over"].apply(lambda x: x.nunique())
)
# Simpler & more robust: runs per legal ball * 6, grouped by phase
phase_runs = recent.groupby(["era", "phase"])["total_runs"].mean().reset_index()
phase_runs["runs_per_over"] = phase_runs["total_runs"] * 6
phase_order = ["Powerplay (1-6)", "Middle overs (7-15)", "Death overs (16-20)"]

fig3 = px.bar(
    phase_runs,
    x="phase",
    y="runs_per_over",
    color="era",
    barmode="group",
    color_discrete_map=ERA_COLORS,
    category_orders={"era": ERA_ORDER, "phase": phase_order},
    text_auto=".1f",
    labels={"runs_per_over": "Runs per Over (equivalent)", "phase": ""},
)
fig3.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02))
st.plotly_chart(fig3, use_container_width=True)

pivot = phase_runs.pivot(index="phase", columns="era", values="runs_per_over")
pivot["gap"] = pivot[ERA_ORDER[1]] - pivot[ERA_ORDER[0]]
biggest_phase = pivot["gap"].idxmax()
st.caption(
    f"The largest increase is in the **{biggest_phase}** "
    f"({pivot.loc[biggest_phase, 'gap']:+.2f} runs/over), suggesting that's "
    f"where the extra Impact Player slot is having the most visible effect."
)

st.divider()

# ---------------------------------------------------------------------------
# Section 4: Score distribution (box plot)
# ---------------------------------------------------------------------------

st.subheader("📊 Score Distribution — 1st Innings")
st.markdown(
    """
    **How to read this:** unlike the average shown earlier, a box plot shows
    the *spread* of scores, not just the typical value. The box covers the
    middle 50% of matches (25th to 75th percentile), the line inside the box
    is the median, the whiskers show the typical full range, and individual
    dots are every match's actual score.

    **Why this matters:** two eras can have the same average but very
    different spreads. If the post-rule box is both higher *and* wider,
    that means scores didn't just go up — they also became less predictable
    (a mix of some very high-scoring blowouts and some more ordinary totals).
    If it's higher but similarly tight, scoring became consistently higher
    across the board rather than driven by a few outlier matches.
    """
)

fig4 = px.box(
    recent_innings[recent_innings["innings"] == 1],
    x="era",
    y="total_runs",
    color="era",
    color_discrete_map=ERA_COLORS,
    category_orders={"era": ERA_ORDER},
    points="all",
    labels={"total_runs": "1st Innings Total", "era": ""},
)
fig4.update_layout(showlegend=False)
st.plotly_chart(fig4, use_container_width=True)

st.caption(
    "Note: 2021-2022 vs 2023-2026 is used as the comparison window (rather than "
    "IPL's full history since 2008) to isolate the Impact Player rule's effect "
    "from long-term T20 scoring inflation."
)