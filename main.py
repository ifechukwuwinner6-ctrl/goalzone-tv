
from flask import Flask, render_template_string
import os

app = Flask(__name__)

@app.route("/")
def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>GoalZone TV</title>
    </head>
    <body>
        <h1>GoalZone TV is running!</h1>
        <p>Welcome to our worldwide football website.</p>
        <p>Your website is successfully connected to Python.</p>
    </body>
    </html>
    """

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
  
