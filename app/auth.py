# app/auth.py

import requests
import jwt
from functools import wraps
from flask import request, jsonify
import logging

logger = logging.getLogger("PDF-a3")

# ✅ Replace with your actual FrontEgg JWKS URL
FRONTEGG_JWKS_URL = "https://app-nk2wyasg1hkt.frontegg.com/.well-known/jwks.json"


def get_jwks():
    """Fetch public keys from FrontEgg's JWKS endpoint."""
    try:
        response = requests.get(FRONTEGG_JWKS_URL, timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Failed to fetch JWKS: {e}")
        return None


def validate_token(token):
    """
    Decode and validate a JWT Bearer token.
    Returns the decoded payload if valid, or None if invalid.
    """
    jwks = get_jwks()
    if not jwks:
        return None

    try:
        # Decode without full signature verification (lab/dev mode)
        # In production: use jwt.decode() with the public key for RS256 verification
        decoded = jwt.decode(
            token,
            options={"verify_signature": False},  # ⚠️ Dev only!
            algorithms=["RS256"],
        )

        # Check that the 'sub' claim exists (identifies the user)
        if decoded.get("sub"):
            return decoded
        return None

    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired.")
        return None
    except jwt.DecodeError as e:
        logger.warning(f"Token decode error: {e}")
        return None


def require_auth(f):
    """
    Decorator to protect routes with Bearer token authentication.
    Usage: @require_auth above any route function.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Missing or malformed Authorization header"}), 401

        token = auth_header.split(" ")[1]
        payload = validate_token(token)

        if payload is None:
            return jsonify({"error": "Token validation failed"}), 403

        return f(*args, **kwargs)

    return decorated


# TODO
#  upload document and directly convert it to base64 same with xml
#  api to download the document 