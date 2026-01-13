from flask import Flask
from flask_session import Session
import redis

from datetime import timedelta

app = Flask(__name__)

# -------------------- CONFIG --------------------
app.config.update(
    SECRET_KEY="8804cba208167411d9f7577839064f9b",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False,
    SESSION_TYPE="redis",
    SESSION_PERMANENT=False,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=6),
)

app.config["SESSION_REDIS"] = redis.Redis(
    host="localhost",
    port=6379,
    db=0,
    decode_responses=False
)
app.config['SESSION_SERIALIZATION_FORMAT'] = 'json'
Session(app)

# -------------------- ROUTES --------------------
from Ticketing_System.Ticket_System.backend.routes.auth_routes import auth_bp

app.register_blueprint(auth_bp)


@app.route("/")
def home():
    return "Hello, World!"


# -------------------- RUN --------------------
if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)
