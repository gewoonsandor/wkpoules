import requests
from abc import ABC, abstractmethod


class VoetbalPoulePlatform(ABC):
    def __init__(self, platform_name: str, cookies: dict):
        self.platform_name = platform_name
        self.session = requests.Session()
        self.session.cookies.update(cookies)
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:135.0) Gecko/20100101 Firefox/135.0",
                "Accept": "*/*",
                "Content-Type": "application/json",
            }
        )

    @abstractmethod
    def submit_prediction(self, match_id, home_score: int, away_score: int):
        pass


class ScoritoAPI(VoetbalPoulePlatform):
    def __init__(self, token: str):
        # We gebruiken hier een dummy dict voor cookies omdat Scorito nu Token-based werkt
        super().__init__("scorito", {})
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept-Language": "nl-NL",
                "Referer": "https://www.scorito.com/footballtournament/301/1",
                "Origin": "https://www.scorito.com",
            }
        )

    def submit_prediction(self, match_id, home_score: int, away_score: int):
        # Let op: marketId en marketPhaseId kunnen variabel zijn,
        # voor nu gebruiken we de waarden uit je voorbeeld.
        url = "https://ftm-prediction-command.scorito.com/5//v1.0/matchprediction"
        payload = {
            "marketId": 301,
            "marketPhaseId": 458,
            "matchId": int(match_id),
            "homeScore": home_score,
            "awayScore": away_score,
        }
        response = self.session.post(url, json=payload)
        response.raise_for_status()


class VoetbalpoulesAPI(VoetbalPoulePlatform):
    def __init__(self, cookies: dict, participant_id: str):
        super().__init__("voetbalpoules", cookies)
        self.participant_id = participant_id
        self.session.headers.update(
            {
                "App-Version": "2.0.3",
                "Referer": "https://www.voetbalpoules.nl/",
                "Origin": "https://www.voetbalpoules.nl",
            }
        )

    def submit_prediction(self, match_id, home_score: int, away_score: int):
        url = f"https://api.voetbalpoules.nl/deelnemer/{self.participant_id}/voorspellingen"
        payload = {
            "match_id": int(match_id),
            "voorspelling_1": home_score,
            "voorspelling_2": away_score,
        }
        response = self.session.post(url, json=payload)
        response.raise_for_status()
