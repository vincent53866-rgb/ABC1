import streamlit as st
import pandas as pd
from nba_api.stats.static import players, teams
from nba_api.stats.endpoints import playergamelog
import altair as alt

st.set_page_config(page_title="NBA Player Analyzer", page_icon="🏀", layout="wide")

st.title("🏀 NBA Player Stats Analyzer (NBA.com Data)")

# --- UI: Player Input & Controls ---
player_name = st.text_input("Enter player name (e.g., Stephen Curry):")

# Stat selector dropdown (final simplified version)
stat_choice = st.selectbox(
    "Select stat to display:",
    [
        "Points",
        "Rebounds",
        "Assists",
        "PRA (Points + Rebounds + Assists)"
    ],
    index=0
)

# Prop line input
prop_line = st.number_input("Enter prop line (optional):", min_value=0.0, max_value=100.0, value=0.0, step=0.5)

# --- Opponent Team Filter ---
nba_teams = teams.get_teams()
team_names = ["All Teams"] + sorted([t["full_name"] for t in nba_teams])
selected_team = st.selectbox("Filter by opponent:", team_names)

if player_name:
    player_info = players.find_players_by_full_name(player_name)

    if not player_info:
        st.error("Player not found. Please check spelling and try again.")
    else:
        player_id = player_info[0]['id']
        player_full = player_info[0]['full_name']

        try:
            gamelog = playergamelog.PlayerGameLog(player_id=player_id, season='2024-25')
            df = gamelog.get_data_frames()[0]

            # Select relevant columns
            cols = ['GAME_DATE', 'MATCHUP', 'PTS', 'REB', 'AST']
            recent = df[cols].copy()
            recent.rename(columns={
                'GAME_DATE': 'Date',
                'MATCHUP': 'Matchup',
                'PTS': 'Points',
                'REB': 'Rebounds',
                'AST': 'Assists'
            }, inplace=True)

            # Add combo stat (PRA)
            recent["PRA (Points + Rebounds + Assists)"] = (
                recent["Points"] + recent["Rebounds"] + recent["Assists"]
            )

            # --- Filter by team ---
            if selected_team != "All Teams":
                team_abbrev = next((t["abbreviation"] for t in nba_teams if t["full_name"] == selected_team), None)
                if team_abbrev:
                    recent = recent[recent["Matchup"].str.contains(team_abbrev)]
                else:
                    st.warning("Team not found in data. Showing all games.")

            # Automatically limit to last 10 games (or fewer)
            recent = recent.head(10)

            # --- Display ---
            if recent.empty:
                st.warning(f"No recent games found for {player_full} vs {selected_team}.")
            else:
                selected_col = stat_choice
                chart_df = recent[["Date", selected_col]].copy()
                chart_df["Over/Under"] = chart_df[selected_col].apply(
                    lambda x: "Over" if prop_line > 0 and x > prop_line else ("Under" if prop_line > 0 else "Neutral")
                )

                # --- Calculate average stat ---
                avg_value = round(chart_df[selected_col].mean(), 1)
                team_label = f" vs {selected_team}" if selected_team != "All Teams" else ""
                st.markdown(f"### 📈 Average {selected_col}{team_label}: **{avg_value}**")

                st.subheader(f"📊 {stat_choice} — Last {len(recent)} Games ({player_full}{team_label})")
                st.dataframe(recent[["Date", "Matchup", selected_col]])

                # --- Chart ---
                color_scale = alt.Scale(domain=["Over", "Under", "Neutral"], range=["#16a34a", "#dc2626", "#3b82f6"])
                bars = alt.Chart(chart_df).mark_bar().encode(
                    x=alt.X('Date:N', sort=None, title="Game Date"),
                    y=alt.Y(f'{selected_col}:Q', title=selected_col),
                    color=alt.Color('Over/Under:N', scale=color_scale, legend=None),
                    tooltip=['Date', selected_col]
                )

                # Add prop and average lines
                chart_layers = [bars]
                if prop_line > 0:
                    chart_layers.append(
                        alt.Chart(pd.DataFrame({"y": [prop_line]}))
                        .mark_rule(color='orange', strokeDash=[6, 3])
                        .encode(y='y')
                    )

                chart_layers.append(
                    alt.Chart(pd.DataFrame({"y": [avg_value]}))
                    .mark_rule(color='gray', strokeDash=[4, 2])
                    .encode(y='y')
                )

                chart = alt.layer(*chart_layers)
                st.altair_chart(chart.properties(width=700, height=400), use_container_width=True)

        except Exception as e:
            st.error(f"Error fetching player data: {e}")
