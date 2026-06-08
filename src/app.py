import streamlit as st
from database import init_db, get_db, Credentials, MatchMapping, Prediction, sync_with_github
from platforms import ScoritoAPI, VoetbalpoulesAPI

# Initialiseer de database tabellen bij de start
init_db()
db = get_db()

st.set_page_config(page_title="Poule Syncer", page_icon="⚽")
st.title("⚽ Voetbalpoule Synchronisator")

# ---------------------------------------------------------
# AUTHENTICATIE & DATABASE PERSISTENCE
# ---------------------------------------------------------
st.sidebar.header("🔑 Authenticatie")

# Haal bestaande cookies/tokens op uit de database (indien aanwezig)
existing_scorito = (
    db.query(Credentials).filter(Credentials.platform == "scorito").first()
)
existing_vp = (
    db.query(Credentials).filter(Credentials.platform == "voetbalpoules").first()
)

scorito_saved_token = (
    existing_scorito.cookies.get("token", "") if existing_scorito else ""
)
vp_saved_val = list(existing_vp.cookies.values())[0] if existing_vp else ""
vp_participant_saved = (
    existing_vp.cookies.get("participant_id", "") if existing_vp else ""
)

# Input velden in de sidebar (met de reeds opgeslagen waarde als standaard)
scorito_token = st.sidebar.text_input(
    "Scorito Bearer Token", value=scorito_saved_token, type="password"
)
vp_cookie_val = st.sidebar.text_input(
    "Voetbalpoules Sessie Cookie", value=vp_saved_val, type="password"
)
vp_participant_id = st.sidebar.text_input(
    "Voetbalpoules Deelnemer ID", value=vp_participant_saved
)

if st.sidebar.button("💾 Cookies & Tokens Opslaan"):
    # Sla Scorito op
    scorito_data = {"token": scorito_token}
    if existing_scorito:
        existing_scorito.cookies = scorito_data
    else:
        db.add(Credentials(platform="scorito", cookies=scorito_data))

    # Sla Voetbalpoules op
    vp_cookies = {"vp_session": vp_cookie_val, "participant_id": vp_participant_id}
    if existing_vp:
        existing_vp.cookies = vp_cookies
    else:
        db.add(Credentials(platform="voetbalpoules", cookies=vp_cookies))

    db.commit()
    st.sidebar.success("✅ Gegevens veilig opgeslagen in MySQL!")
    st.rerun()

# ---------------------------------------------------------
# AUTOMATISCHE UPDATES VOOR PLACEHOLDERS (GITHUB)
# ---------------------------------------------------------
if "github_synced" not in st.session_state:
    if sync_with_github(db):
        st.sidebar.info("✨ Wedstrijdschema bijgewerkt via GitHub!")
    st.session_state.github_synced = True

if st.sidebar.button("🔄 Sync Schema met GitHub", use_container_width=True):
    if sync_with_github(db):
        st.sidebar.success("✅ Database up-to-date!")
        st.rerun()
    else:
        st.sidebar.info("ℹ️ Geen nieuwe wijzigingen.")

# ---------------------------------------------------------
# HOOFDPROCES: WEDSTRIJDEN EN SYNC
# ---------------------------------------------------------
# Haal de wedstrijd-mappings op uit de database
wedstrijden_data = db.query(MatchMapping).order_by(MatchMapping.date).all()

st.header("🏆 Voorspelling Invoeren")

# Filter per ronde
# Haal unieke rondes op in de volgorde waarin ze chronologisch voorkomen
rondes = []
for m in wedstrijden_data:
    if m.round and m.round not in rondes:
        rondes.append(m.round)

if not rondes:
    rondes = ["Alle"]

# Gebruik session_state om de huidige ronde-index bij te houden
if "ronde_index" not in st.session_state:
    st.session_state.ronde_index = 0

# Zorg dat de index binnen de grenzen blijft (bijv. na database updates)
st.session_state.ronde_index = max(
    0, min(st.session_state.ronde_index, len(rondes) - 1)
)

# Navigatie-knoppen voor de rondes
nav_col1, nav_col2, nav_col3 = st.columns([1, 3, 1])

with nav_col1:
    if st.button("⬅️ Vorige", use_container_width=True):
        if st.session_state.ronde_index > 0:
            st.session_state.ronde_index -= 1
            st.rerun()

with nav_col2:
    gekozen_ronde = rondes[st.session_state.ronde_index]
    st.markdown(
        f"<h2 style='text-align: center; color: #FFD700;'>{gekozen_ronde}</h2>",
        unsafe_allow_html=True,
    )

with nav_col3:
    if st.button("Volgende ➡️", use_container_width=True):
        if st.session_state.ronde_index < len(rondes) - 1:
            st.session_state.ronde_index += 1
            st.rerun()

filtered_matches = (
    [m for m in wedstrijden_data if m.round == gekozen_ronde]
    if rondes != ["Alle"]
    else wedstrijden_data
)

gekozen_voorspellingen = []

for index, wedstrijd in enumerate(filtered_matches):
    # Laad bestaande voorspelling
    bestaande_voorspelling = db.query(Prediction).filter(Prediction.match_id == wedstrijd.id).first()
    
    default_home = bestaande_voorspelling.home_score if bestaande_voorspelling else 0
    default_away = bestaande_voorspelling.away_score if bestaande_voorspelling else 0

    st.markdown(f"### {wedstrijd.round} - {wedstrijd.date}")
    col_flag1, col_name1, col_vs, col_name2, col_flag2 = st.columns([1, 4, 1, 4, 1])

    with col_flag1:
        st.markdown(f"## {wedstrijd.team1_flag}")
    with col_name1:
        st.markdown(f"**{wedstrijd.team1_name}**")
        home_score = st.number_input(
            "Score",
            min_value=0,
            max_value=15,
            step=1,
            key=f"home_{wedstrijd.id}",
            value=default_home,
            label_visibility="collapsed",
        )
    with col_vs:
        st.markdown("## vs")
    with col_name2:
        st.markdown(f"**{wedstrijd.team2_name}**")
        away_score = st.number_input(
            "Score",
            min_value=0,
            max_value=15,
            step=1,
            key=f"away_{wedstrijd.id}",
            value=default_away,
            label_visibility="collapsed",
        )
    with col_flag2:
        st.markdown(f"## {wedstrijd.team2_flag}")

    gekozen_voorspellingen.append(
        {
            "match_id": wedstrijd.id,
            "match_name": wedstrijd.match_name,
            "scorito_match_id": wedstrijd.scorito_match_id,
            "voetbalpoules_match_id": wedstrijd.voetbalpoules_match_id,
            "home_score": home_score,
            "away_score": away_score,
        }
    )
    st.divider()

if st.button("💾 Voorspellingen Opslaan", use_container_width=True):
    for pred in gekozen_voorspellingen:
        bestaande = db.query(Prediction).filter(Prediction.match_id == pred["match_id"]).first()
        if bestaande:
            bestaande.home_score = pred["home_score"]
            bestaande.away_score = pred["away_score"]
        else:
            db.add(Prediction(match_id=pred["match_id"], home_score=pred["home_score"], away_score=pred["away_score"]))
    db.commit()
    st.success("✅ Voorspellingen opgeslagen!")

if st.button("🚀 Synchroniseer Uitslagen", use_container_width=True):
    if not scorito_token or not vp_cookie_val:
        st.error("❌ Zorg dat er tokens en cookies zijn ingevoerd en opgeslagen!")
    else:
        st.info("Synchronisatie gestart via opgeslagen sessies...")
        try:
            scorito = ScoritoAPI(token=scorito_token)
            voetbalpoules = VoetbalpoulesAPI(
                cookies={"vp_session": vp_cookie_val},
                participant_id=vp_participant_id,
            )

            for pred in gekozen_voorspellingen:
                # [Hier komt de lus-logica om submit_prediction aan te roepen, zoals in het vorige voorbeeld]
                # We roepen beide API's aan
                if pred["scorito_match_id"]:
                    scorito.submit_prediction(
                        pred["scorito_match_id"],
                        pred["home_score"],
                        pred["away_score"],
                    )
                if pred["voetbalpoules_match_id"]:
                    voetbalpoules.submit_prediction(
                        pred["voetbalpoules_match_id"],
                        pred["home_score"],
                        pred["away_score"],
                    )

                st.success(
                    f"✅ Gesynchroniseerd: {pred['match_name']} ({pred['home_score']}-{pred['away_score']})"
                )
            st.balloons()
        except Exception as e:
            st.error(f"Fout tijdens de sync: {e}")
