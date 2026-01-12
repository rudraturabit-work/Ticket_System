from flask import Flask
from backend.routes.auth_routes import auth_bp

app = Flask(__name__)


app.register_blueprint(auth_bp)

app.config.update(
SECRET_KEY="8804cba208167411d9f7577839064f9b" ,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False
)

@app.route("/")
def home():
    return "Hello, World!"


if __name__ == "__main__":
    app.run(debug=True)
