"""Production WSGI entry point with reverse-proxy header support."""

import os

from werkzeug.middleware.proxy_fix import ProxyFix

from server import create_app


def build_wsgi_app():
    flask_app = create_app()
    proxies = int(os.environ.get("ONERSENE_TRUSTED_PROXIES", "1"))
    if proxies > 0:
        flask_app.wsgi_app = ProxyFix(
            flask_app.wsgi_app,
            x_for=proxies,
            x_proto=proxies,
            x_host=proxies,
        )
    return flask_app


application = build_wsgi_app()
app = application
