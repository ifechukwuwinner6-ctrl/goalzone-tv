
import os
import json
import time
import uuid
import urllib.request
import urllib.error
import urllib.parse

from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__)

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

FOOTBALL_TOKEN = os.environ.get("FOOTBALL_DATA_TOKEN", "")
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_SECRET_KEY = os.environ.get("SUPABASE_SECRET_KEY", "")

FOOTBALL_API = "https://api.football-data.org/v4"

ALLOWED_LEAGUES = {
    "PL": "Premier League",
    "PD": "La Liga",
    "BL1": "Bundesliga",
    "SA": "Serie A",
    "FL1": "Ligue 1",
    "CL": "Champions League",
    "DED": "Eredivisie",
    "PPL": "Primeira Liga",
    "ELC": "Championship",
    "BSA": "Brazilian Serie A",
    "WC": "World Cup",
    "EC": "European Championship"
}

cache = {}
CACHE_SECONDS = 60


# --------------------------------------------------
# GENERAL HELPERS
# --------------------------------------------------

def make_error(message, status=400):
    return jsonify({"error": message}), status


def cached_request(url, headers=None):
    now = time.time()

    if url in cache:
        saved_time, saved_data = cache[url]
        if now - saved_time < CACHE_SECONDS:
            return saved_data

    req = urllib.request.Request(url, headers=headers or {})

    with urllib.request.urlopen(req, timeout=20) as response:
        data = json.loads(response.read().decode("utf-8"))

    cache[url] = (now, data)
    return data


def football_request(path, params=None):
    if not FOOTBALL_TOKEN:
        raise ValueError("Football API token is not configured on Render.")

    url = FOOTBALL_API + path

    if params:
        query = urllib.parse.urlencode(params)
        url += "?" + query

    headers = {
        "X-Auth-Token": FOOTBALL_TOKEN,
        "Accept": "application/json"
    }

    return cached_request(url, headers)


def check_supabase():
    if not SUPABASE_URL or not SUPABASE_SECRET_KEY:
        return False
    return True


def supabase_request(path, method="GET", body=None, prefer=None):
    if not check_supabase():
        raise ValueError(
            "Supabase is not configured. Check SUPABASE_URL and SUPABASE_SECRET_KEY in Render."
        )

    url = SUPABASE_URL + "/rest/v1/" + path

    headers = {
        "apikey": SUPABASE_SECRET_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    if prefer:
        headers["Prefer"] = prefer

    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            result = response.read().decode("utf-8")
            return json.loads(result) if result else []

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            "Supabase returned an error: " + details[:500]
        )


# --------------------------------------------------
# WEBSITE HOME
# --------------------------------------------------

@app.route("/")
def home():
    return send_from_directory(".", "index.html")


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.route("/api/health")
def health():
    return jsonify({
        "website": "Goalzone TV",
        "backend": "online",
        "football_api_configured": bool(FOOTBALL_TOKEN),
        "supabase_configured": check_supabase()
    })


# --------------------------------------------------
# FOOTBALL COMPETITIONS
# --------------------------------------------------

@app.route("/api/competitions")
def competitions():
    return jsonify({
        "competitions": [
            {"code": code, "name": name}
            for code, name in ALLOWED_LEAGUES.items()
        ]
    })


# --------------------------------------------------
# FOOTBALL MATCHES
# --------------------------------------------------

@app.route("/api/matches")
def matches():
    competition = request.args.get("competition", "PL").upper()

    if competition not in ALLOWED_LEAGUES:
        return make_error("Competition is not supported.", 400)

    params = {}

    for field in ["dateFrom", "dateTo", "status", "matchday", "season"]:
        value = request.args.get(field)
        if value:
            params[field] = value

    try:
        data = football_request(
            "/competitions/" + competition + "/matches",
            params
        )
        return jsonify(data)

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        return make_error("Football API error: " + details[:400], error.code)

    except Exception as error:
        return make_error(str(error), 500)


# --------------------------------------------------
# LEAGUE STANDINGS
# --------------------------------------------------

@app.route("/api/standings")
def standings():
    competition = request.args.get("competition", "PL").upper()

    if competition not in ALLOWED_LEAGUES:
        return make_error("Competition is not supported.", 400)

    try:
        data = football_request(
            "/competitions/" + competition + "/standings"
        )
        return jsonify(data)

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        return make_error("Football API error: " + details[:400], error.code)

    except Exception as error:
        return make_error(str(error), 500)


# --------------------------------------------------
# TOP SCORERS
# --------------------------------------------------

@app.route("/api/scorers")
def scorers():
    competition = request.args.get("competition", "PL").upper()

    if competition not in ALLOWED_LEAGUES:
        return make_error("Competition is not supported.", 400)

    try:
        data = football_request(
            "/competitions/" + competition + "/scorers"
        )
        return jsonify(data)

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        return make_error("Football API error: " + details[:400], error.code)

    except Exception as error:
        return make_error(str(error), 500)


# --------------------------------------------------
# GET FAN VOTE TOTALS
# --------------------------------------------------

@app.route("/api/votes", methods=["GET"])
def get_votes():
    match_id = request.args.get("match_id", "").strip()

    if not match_id or len(match_id) > 100:
        return make_error("A valid match_id is required.", 400)

    try:
        safe_match_id = urllib.parse.quote(match_id, safe="")
        path = (
            "match_votes?select=choice"
            "&match_id=eq." + safe_match_id
        )

        rows = supabase_request(path)

        totals = {
            "HOME": 0,
            "AWAY": 0,
            "DRAW": 0
        }

        for row in rows:
            choice = row.get("choice")
            if choice in totals:
                totals[choice] += 1

        total_votes = sum(totals.values())

        percentages = {}
        for choice, count in totals.items():
            if total_votes:
                percentages[choice] = round(
                    count / total_votes * 100
                )
            else:
                percentages[choice] = 0

        return jsonify({
            "match_id": match_id,
            "total_votes": total_votes,
            "votes": totals,
            "percentages": percentages
        })

    except Exception as error:
        return make_error(str(error), 500)


# --------------------------------------------------
# SUBMIT A FAN VOTE
# --------------------------------------------------

@app.route("/api/vote", methods=["POST"])
def submit_vote():
    data = request.get_json(silent=True) or {}

    match_id = str(data.get("match_id", "")).strip()
    voter_id = str(data.get("voter_id", "")).strip()
    choice = str(data.get("choice", "")).upper().strip()

    if not match_id or len(match_id) > 100:
        return make_error("A valid match ID is required.", 400)

    if choice not in ["HOME", "AWAY", "DRAW"]:
        return make_error("Choose HOME, AWAY or DRAW.", 400)

    try:
        uuid.UUID(voter_id)
    except (ValueError, TypeError, AttributeError):
        return make_error("A valid voter ID is required.", 400)

    vote = {
        "match_id": match_id,
        "voter_id": voter_id,
        "choice": choice
    }

    try:
        result = supabase_request(
            "match_votes",
            method="POST",
            body=vote,
            prefer="return=representation"
        )

        return jsonify({
            "success": True,
            "message": "Your vote has been saved.",
            "vote": result
        }), 201

    except RuntimeError as error:
        message = str(error)

        if "23505" in message or "duplicate key" in message.lower():
            return make_error(
                "You have already voted on this match.",
                409
            )

        return make_error(message, 500)

    except Exception as error:
        return make_error(str(error), 500)


# --------------------------------------------------
# START SERVER
# --------------------------------------------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
    
