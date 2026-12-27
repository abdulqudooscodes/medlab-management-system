import os
from flask import Flask, request
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_wtf.csrf import CSRFProtect, CSRFError
from config import Config


# =========================================
# FLASK APPLICATION INITIALIZATION
# =========================================

app = Flask(__name__)

app.config.from_object(Config)

# Behind a hosting proxy (for example Render), set TRUSTED_PROXIES=1 so that
# the sign-in limit sees each visitor's own address. Keep 0 without a proxy.
proxies = int(os.getenv("TRUSTED_PROXIES", "1" if os.getenv("RENDER") else "0"))
if proxies:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies)

# CSRF Protection
csrf = CSRFProtect(app)


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    app.logger.warning("CSRF validation failed: %s", error.description)
    return (
        "Your form session has expired or the security token is invalid. "
        "Please go back, refresh the page, and try again.",
        400
    )


@app.context_processor
def inject_test_photos():
    folder = os.path.join(app.static_folder, "images", "tests")
    names = os.listdir(folder) if os.path.isdir(folder) else []
    return {"test_photos": " ".join(n[:-4] for n in names if n.endswith(".jpg"))}


@app.before_request
def reject_null_characters():
    # PostgreSQL text cannot hold them.
    if any("\x00" in value for _, value in request.values.items(multi=True)):
        return "The form contains invalid characters. Please go back and try again.", 400
    return None


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response
