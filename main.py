import streamlit as st
import pandas as pd
from datetime import datetime
from nba_api.stats.static import players, teams
from nba_api.stats.endpoints import playergamelog
import altair as alt
import time

# --- Streamlit Page Setup ---
st.set_page_config(page_title="NBA Player Stats Analyzer", page_icon="🏀", layout="wide")
st.title("StatScope")


# --- Player Input ---
player_name = st.text_input("Enter player name (e.g., Stephen Curry):")

# --- Stat Selector ---
stat_choice = st.selectbox(
    "Select stat to display:",
    ["Points", "Rebounds", "Assists", "PRA (Points + Rebounds + Assists)"],
    index=0
)

# --- Prop Line Input ---
prop_line = st.number_input(
    "Enter prop line (optional):",
    min_value=0.0, max_value=100.0, value=0.0, step=0.5
)

# --- Opponent Team Filter ---
nba_teams = teams.get_teams()
team_names = ["All Teams"] + sorted([t["full_name"] for t in nba_teams])
selected_team = st.selectbox("Filter by opponent:", team_names)

# --- Fetch Player Data ---
if player_name:
    player_info = players.find_players_by_full_name(player_name)

    if not player_info:
        st.error("Player not found. Please check spelling and try again.")
    else:
        player_id = player_info[0]["id"]
        player_full = player_info[0]["full_name"]

        # Player headshot (official NBA CDN)
        player_img_url = f"https://cdn.nba.com/headshots/nba/latest/1040x760/{player_id}.png"

        # --- Gather Last 5 Seasons (Regular + Playoffs) ---
        current_year = datetime.now().year
        if datetime.now().month >= 10:
            current_season_start = current_year
        else:
            current_season_start = current_year - 1

        # Generate last 5 seasons (e.g., 2021–22 to 2025–26)
        seasons_to_get = [f"{yr}-{str(yr + 1)[-2:]}" for yr in range(current_season_start - 4, current_season_start + 1)]

        st.info("Fetching data for the last 5 seasons... ⏳")

        all_games = []
        for s in seasons_to_get:
            for stype in ["Regular Season", "Playoffs"]:
                try:
                    temp = playergamelog.PlayerGameLog(
                        player_id=player_id,
                        season=s,
                        season_type_all_star=stype
                    ).get_data_frames()[0]
                    temp["SEASON"] = s
                    all_games.append(temp)
                    time.sleep(0.1)  # slight delay avoids rate limit
                except Exception:
                    continue

        if not all_games:
            st.error("No data found for this player.")
            st.stop()

        df = pd.concat(all_games, ignore_index=True)

        # --- Clean + Sort Data ---
        df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
        df.sort_values("GAME_DATE", ascending=False, inplace=True)
        df.reset_index(drop=True, inplace=True)

        # --- Prepare Columns ---
        cols = ["GAME_DATE", "MATCHUP", "PTS", "REB", "AST", "SEASON"]
        recent = df[cols].copy()
        recent.rename(columns={
            "GAME_DATE": "Date", "MATCHUP": "Matchup",
            "PTS": "Points", "REB": "Rebounds", "AST": "Assists"
        }, inplace=True)
        recent["PRA (Points + Rebounds + Assists)"] = (
            recent["Points"] + recent["Rebounds"] + recent["Assists"]
        )

        # --- Filter by Opponent (before truncating) ---
        if selected_team != "All Teams":
            team_abbrev = next((t["abbreviation"] for t in nba_teams if t["full_name"] == selected_team), None)
            if team_abbrev:
                recent = recent[recent["Matchup"].str.contains(team_abbrev, case=False, na=False)]
            else:
                st.warning("Team not found. Showing all games.")

        # Limit to last 10 games (newest first)
        recent = recent.head(10)

        if recent.empty:
            st.warning(f"No games found for {player_full} vs {selected_team} in the last 5 seasons.")
            st.stop()

        # --- Player Header ---
        cols = st.columns([1, 5])
        with cols[0]:
            st.image(player_img_url, width=120)
        with cols[1]:
            st.markdown(f"## **{player_full}**")

        # --- Chart Data ---
        selected_col = stat_choice
        chart_df = recent[["Date", selected_col]].copy()
        chart_df["Date"] = pd.to_datetime(chart_df["Date"]).dt.strftime("%b %d, %Y")
        chart_df["Over/Under"] = chart_df[selected_col].apply(
            lambda x: "Over" if prop_line > 0 and x > prop_line else ("Under" if prop_line > 0 else "Neutral")
        )

        # --- Average Stat ---
        avg_value = round(chart_df[selected_col].mean(), 1)
        team_label = f" vs {selected_team}" if selected_team != "All Teams" else ""
        st.markdown(f"### 📈 Average {selected_col}{team_label}: **{avg_value}**")

        # --- Table ---
        st.dataframe(recent[["Date", "Matchup", "SEASON", selected_col]])

        # --- Altair Chart ---
        color_scale = alt.Scale(domain=["Over", "Under", "Neutral"], range=["#16a34a", "#dc2626", "#3b82f6"])

        bars = alt.Chart(chart_df).mark_bar().encode(
            x=alt.X("Date:N", sort="ascending", title="Game Date"),
            y=alt.Y(f"{selected_col}:Q", title=selected_col),
            color=alt.Color("Over/Under:N", scale=color_scale, legend=None),
            tooltip=["Date", selected_col]
        )

        chart_layers = [bars]

        if prop_line > 0:
            chart_layers.append(
                alt.Chart(pd.DataFrame({"y": [prop_line]}))
                .mark_rule(color="orange", strokeDash=[6, 3])
                .encode(y="y")
            )

        chart_layers.append(
            alt.Chart(pd.DataFrame({"y": [avg_value]}))
            .mark_rule(color="gray", strokeDash=[4, 2])
            .encode(y="y")
        )

        chart = alt.layer(*chart_layers).configure_axisX(labelAngle=-45)
        st.altair_chart(chart.properties(width=700, height=400), use_container_width=True)
