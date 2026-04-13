# app/__init__.py

from flask import Flask
from flasgger import Swagger

def create_app():
    app = Flask(__name__)

    # ── Swagger / Flasgger configuration ──────────────────────────────
    swagger_config = {
        "headers": [],
        "specs": [
            {
                "endpoint": "apispec",
                "route": "/pdf-a3/apispec.json",
                "rule_filter": lambda rule: True,
                "model_filter": lambda tag: True,
            }
        ],
        "static_url_path": "/flasgger_static",
        "swagger_ui": True,
        "specs_route": "/pdf-a3/apidocs/",   # ← Swagger UI available here
    }

    swagger_template = {
        "swagger": "2.0",
        "info": {
            "title": "PDF/A-3 Web API",
            "description": "API for embedding and extracting attachments in PDF/A-3 documents.",
            "version": "1.0.0",
        },
        "basePath": "/",
        "securityDefinitions": {
            "Bearer": {
                "type": "apiKey",
                "name": "Authorization",
                "in": "header",
                "description": "Enter: **Bearer &lt;your_token&gt;**",
            }
        },
    }

    Swagger(app, config=swagger_config, template=swagger_template)

    # ── Register Blueprint ─────────────────────────────────────────────
    from app.blueprint import pdf_a3_bp
    app.register_blueprint(pdf_a3_bp, url_prefix="/pdf-a3")

    return app