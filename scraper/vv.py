"""Client voor de GraphQL-API van voetbalvlaanderen.be (persisted queries, zonder browser).
Hashes komen uit de verkenning (data/discovery*). Verandert de site, dan geeft de API een fout
terug en moet de verkenning opnieuw draaien."""
import json, time, urllib.request

BASE = "https://www.voetbalvlaanderen.be"
UA = "Mozilla/5.0 (compatible; voetbalapp/0.1; persoonlijk project)"

OPS = {
    "ranking": ("getSeriesAndRankingsQuery", "18a00fb0be3d9ac68294cba3c1542b0f48e52a1de5e792a158557f4ce78b9cf1"),
    "calendar": ("GetTeamCalendar", "5cc5fac5f4819eb5aba7e1961e46bb61105a99f234141f0f862a344bdc17b164"),
    "team": ("GetTeam", "e16f98f7985e6b7d6553c8ca60aea3a2b65b6b84dfcabbb02b4ee55261413858"),
    "club_teams": ("getClubTeams", "79a7fb506ae28a8f7de7711dfa2dc37ac1cc8697798fe92b1ada0fffec2e6f22"),
}

class VVError(Exception):
    pass

def call(op_key, variables, retries=3, pause=1.0, ops=OPS):
    name, sha = ops[op_key]
    body = json.dumps({"operationName": name, "variables": variables,
                       "extensions": {"persistedQuery": {"version": 1, "sha256Hash": sha}}}).encode()
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(BASE + "/graphql", data=body, method="POST",
                                         headers={"Content-Type": "application/json", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.loads(r.read().decode("utf-8"))
            if j.get("errors"):
                raise VVError(f"{name}: {json.dumps(j['errors'])[:300]}")
            return j["data"]
        except Exception as e:      # netwerk of API-fout: opnieuw proberen
            last = e
            time.sleep(pause * (i + 1))
    raise VVError(f"{name} mislukt na {retries} pogingen: {last}")

def ranking(team_id):
    return call("ranking", {"teamId": str(team_id), "language": "nl"})

def calendar(team_id):
    return call("calendar", {"teamId": str(team_id), "language": "nl", "sortByDate": "asc"})

def club_teams(club_id):
    return call("club_teams", {"clubId": str(club_id), "language": "nl"})

class Client:
    """Dunne laag zodat de pijplijn in tests vervangen kan worden door een stub."""
    def __init__(self, pause=0.25):
        self.pause = pause
    def _p(self):
        time.sleep(self.pause)
    def club_teams(self, club_id):
        self._p(); return club_teams(club_id)
    def ranking(self, team_id):
        self._p(); return ranking(team_id)
    def calendar(self, team_id):
        self._p(); return calendar(team_id)
