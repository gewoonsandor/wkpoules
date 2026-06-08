import os
from sqlalchemy import create_engine, Column, Integer, String, JSON, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker

# Haal de database URL op uit de omgevingsvariabelen (veilig via Docker)
# Formaat: mysql+pymysql://username:password@hostname:port/database_name
DATABASE_URL = os.getenv(
    "DATABASE_URL", "mysql+pymysql://user:password@localhost:3306/poule_db"
)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# Tabel om je cookies/tokens in op te slaan
class Credentials(Base):
    __tablename__ = "credentials"
    id = Column(Integer, primary_key=True, index=True)
    platform = Column(
        String(50), unique=True, nullable=False
    )  # 'scorito' of 'voetbalpoules'
    cookies = Column(JSON, nullable=False)  # Slaat de cookie-dict op


# Tabel voor de wedstrijden en hun ID's op beide platformen
class MatchMapping(Base):
    __tablename__ = "match_mappings"
    id = Column(Integer, primary_key=True, index=True)
    match_name = Column(String(255), nullable=False)
    team1_name = Column(String(100), nullable=True)
    team2_name = Column(String(100), nullable=True)
    team1_fifa = Column(String(10), nullable=True)
    team2_fifa = Column(String(10), nullable=True)
    team1_flag = Column(String(50), nullable=True)
    team2_flag = Column(String(50), nullable=True)
    scorito_match_id = Column(String(50), nullable=True)
    voetbalpoules_match_id = Column(String(50), nullable=True)
    round = Column(String(100), nullable=True)
    date = Column(String(50), nullable=True)
    match_num = Column(Integer, nullable=True)


# Tabel voor opgeslagen voorspellingen
class Prediction(Base):
    __tablename__ = "predictions"
    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(Integer, ForeignKey("match_mappings.id"), unique=True)
    home_score = Column(Integer, default=0)
    away_score = Column(Integer, default=0)


# Functie om de database tabellen aan te maken
def init_db():
    Base.metadata.create_all(bind=engine)
    seed_db()


def seed_db():
    db = SessionLocal()
    try:
        # Check of er al wedstrijden zijn
        if db.query(MatchMapping).first():
            return

        import json

        # Laad teams voor vlaggen en FIFA codes
        # We gebruiken een mapping op naam en op FIFA code voor maximale compatibiliteit
        teams_path = os.path.join(os.path.dirname(__file__), "..", "data", "teams.json")
        flags = {}
        fifa_mapping = {}

        if os.path.exists(teams_path):
            with open(teams_path, "r") as f:
                teams_data = json.load(f)
                for t in teams_data:
                    flags[t["name"]] = t["flag_icon"]
                    flags[t["fifa_code"]] = t["flag_icon"]
                    fifa_mapping[t["name"]] = t["fifa_code"]

        # Laad de samengevoegde wedstrijden (bevat IDs voor Scorito & Voetbalpoules)
        matches_path = os.path.join(
            os.path.dirname(__file__), "..", "data", "merged_matches.json"
        )
        if not os.path.exists(matches_path):
            print(f"Waarschuwing: {matches_path} niet gevonden!")
            return

        with open(matches_path, "r") as f:
            matches_data = json.load(f)

        for m in matches_data:
            t1_name = m.get("team1")
            t2_name = m.get("team2")
            t1_fifa = m.get("team1_fifa")
            t2_fifa = m.get("team2_fifa")

            match = MatchMapping(
                match_name=f"{t1_name} - {t2_name}",
                team1_name=t1_name,
                team2_name=t2_name,
                team1_fifa=t1_fifa,
                team2_fifa=t2_fifa,
                team1_flag=flags.get(t1_name) or flags.get(t1_fifa) or "🏳️",
                team2_flag=flags.get(t2_name) or flags.get(t2_fifa) or "🏳️",
                scorito_match_id=str(m.get("scorito_matchid", "")),
                voetbalpoules_match_id=str(m.get("voetbalpoules_matchid", "")),
                round=m.get("round"),
                date=m.get("date"),
                match_num=m.get("num"),
            )
            db.add(match)
        db.commit()
    except Exception as e:
        print(f"Error seeding database: {e}")
        db.rollback()
    finally:
        db.close()


def sync_with_github(db):
    """Haalt de nieuwste data van GitHub en updatet de database."""
    GITHUB_URL = "https://raw.githubusercontent.com/openfootball/worldcup.json/master/2026/worldcup.json"
    import requests
    import json

    try:
        response = requests.get(GITHUB_URL)
        if response.status_code != 200:
            return False

        github_data = response.json()
        matches = github_data.get("matches", [])

        # Laad teams voor vlaggen
        teams_path = os.path.join(os.path.dirname(__file__), "..", "data", "teams.json")
        flags = {}
        fifa_codes = {}
        if os.path.exists(teams_path):
            with open(teams_path, "r") as f:
                teams_data = json.load(f)
                for t in teams_data:
                    flags[t["name"]] = t["flag_icon"]
                    fifa_codes[t["name"]] = t["fifa_code"]

        # Haal alle matches uit de DB
        db_matches = db.query(MatchMapping).all()

        updated = False
        for g_match in matches:
            # Zoek match in DB (op match_num voor knockouts, of datum/namen voor group stage)
            db_match = None
            if g_match.get("num"):
                db_match = next(
                    (m for m in db_matches if m.match_num == g_match["num"]), None
                )
            else:
                db_match = next(
                    (
                        m
                        for m in db_matches
                        if m.date == g_match["date"]
                        and m.round == g_match["round"]
                        and m.team1_name == g_match["team1"]
                    ),
                    None,
                )

            if db_match:
                # Check of er iets veranderd is (bijv. van 1A naar Nederland)
                t1 = g_match["team1"]
                t2 = g_match["team2"]

                if t1 != db_match.team1_name or t2 != db_match.team2_name:
                    # Alleen updaten als het nu echte landen zijn (geen placeholders)
                    is_real_t1 = not any(p in t1 for p in ["1", "2", "3", "W", "L"])
                    is_real_t2 = not any(p in t2 for p in ["1", "2", "3", "W", "L"])

                    if is_real_t1:
                        db_match.team1_name = t1
                        db_match.team1_fifa = fifa_codes.get(t1)
                        db_match.team1_flag = flags.get(t1, "🏳️")

                    if is_real_t2:
                        db_match.team2_name = t2
                        db_match.team2_fifa = fifa_codes.get(t2)
                        db_match.team2_flag = flags.get(t2, "🏳️")

                    if is_real_t1 or is_real_t2:
                        db_match.match_name = (
                            f"{db_match.team1_name} - {db_match.team2_name}"
                        )
                        updated = True

        if updated:
            db.commit()
            return True
    except Exception as e:
        print(f"Error syncing with GitHub: {e}")

    return False


# Helper functie om een databasesessie te krijgen
def get_db():
    db = SessionLocal()
    try:
        return db
    finally:
        db.close()
