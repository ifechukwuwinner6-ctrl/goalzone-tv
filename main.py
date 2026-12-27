
import os
import json
import time
import urllib.request
import urllib.error
import urllib.parse

from flask import Flask, jsonify, send_from_directory, request

app = Flask(__name__)

API_BASE = "https://api.football-data.org/v4"
API_TOKEN = os.environ.get("FOOTBALL_DATA_TOKEN")

# Competitions available on the free tier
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
    "BSA": "Brazil Serie A",
    "WC": "World Cup",
    "EC": "European Championship"
}

# Small cache to reduce API requests
cache = {}
CACHE_TIME = 60


def football_request(endpoint):
    if not API_TOKEN:
        return None, "API key is missing from Render."

    now = time.time()

    if endpoint in cache:
        saved_time, saved_data = cache[endpoint]
        if now - saved_time < CACHE_TIME:
            return saved_data, None

    url = API_BASE + endpoint

    req = urllib.request.Request(
        url,
        headers={
            "X-Auth-Token": API_TOKEN,
            "Accept": "application/json",
            "User-Agent": "GoalzoneTV/1.0"
        }
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))

            cache[endpoint] = (now, data)

            return data, None

    except urllib.error.HTTPError as error:
        message = error.read().decode("utf-8", errors="replace")

        if error.code == 429:
            return None, "Football API request limit reached. Try again later."

        if error.code in (401, 403):
            return None, "API key invalid or this competition is not included in your plan."

        return None, f"Football API error: HTTP {error.code}"

    except urllib.error.URLError:
        return None, "Could not connect to the football data service."

    except Exception:
        return None, "An unexpected error occurred."


@app.route("/")
def home():
    return send_from_directory(".", "index.html")


@app.route("/api/health")
def health():
    return jsonify({
        "website": "Goalzone TV",
        "backend": "online",
        "api_key_configured": bool(API_TOKEN)
    })


@app.route("/api/competitions")
def competitions():
    data, error = football_request("/competitions")

    if error:
        return jsonify({"error": error}), 503

    available = []

    for competition in data.get("competitions", []):
        code = competition.get("code")

        if code in ALLOWED_LEAGUES:
            available.append(competition)

    return jsonify({
        "count": len(available),
        "competitions": available
    })


@app.route("/api/matches")
def matches():
    code = request.args.get("competition", "PL").upper()

    if code not in ALLOWED_LEAGUES:
        return jsonify({"error": "Competition not supported."}), 400

    allowed_filters = [
        "dateFrom",
        "dateTo",
        "status",
        "matchday",
        "season"
    ]

    filters = {}

    for key in allowed_filters:
        value = request.args.get(key)

        if value:
            filters[key] = value

    query = urllib.parse.urlencode(filters)

    endpoint = f"/competitions/{code}/matches"

    if query:
        endpoint += "?" + query

    data, error = football_request(endpoint)

    if error:
        return jsonify({"error": error}), 503

    return jsonify({
        "competition": ALLOWED_LEAGUES[code],
        "count": data.get("count", 0),
        "matches": data.get("matches", [])
    })


@app.route("/api/standings")
def standings():
    code = request.args.get("competition", "PL").upper()

    if code not in ALLOWED_LEAGUES:
        return jsonify({"error": "Competition not supported."}), 400

    data, error = football_request(
        f"/competitions/{code}/standings"
    )

    if error:
        return jsonify({"error": error}), 503

    return jsonify({
        "competition": ALLOWED_LEAGUES[code],
        "standings": data.get("standings", [])
    })


@app.route("/api/scorers")
def scorers():
    code = request.args.get("competition", "PL").upper()

    if code not in ALLOWED_LEAGUES:
        return jsonify({"error": "Competition not supported."}), 400

    data, error = football_request(
        f"/competitions/{code}/scorers"
    )

    if error:
        return jsonify({"error": error}), 503

    return jsonify({
        "competition": ALLOWED_LEAGUES[code],
        "scorers": data.get("scorers", [])
    })


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
    
