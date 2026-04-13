# app/blueprint.py

import base64
import logging
from flask import Blueprint, request, jsonify
from app.auth import require_auth
from app.a3 import generate_pdfa3 ,extract_pdfa3
logger = logging.getLogger("PDF-a3")
pdf_a3_bp = Blueprint("pdf_a3", __name__)


@pdf_a3_bp.route("/generate", methods=["POST"])
@require_auth
def generate():
    """
    Generate a PDF/A-3 document with embedded attachments.
    ---
    security:
      - Bearer: []
    tags:
      - PDF/A-3
    consumes:
      - application/json
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - pdf
            - xml
          properties:
            pdf:
              type: object
              properties:
                content:
                  type: string
                  description: Base64-encoded base PDF
            xml:
              type: object
              properties:
                content:
                  type: string
                  description: Base64-encoded XML metadata
            lang:
              type: string
              example: en-US
            afrelationship:
              type: string
              example: Data
            attachments:
              type: array
              items:
                type: object
                properties:
                  content:
                    type: string
                  mimeType:
                    type: string
                  filename:
                    type: string
    responses:
      200:
        description: PDF/A-3 generated successfully
        schema:
          type: object
          properties:
            successful:
              type: boolean
            pdfa3:
              type: object
              properties:
                content:
                  type: string
      400:
        description: Bad Request
      401:
        description: Unauthorized
      403:
        description: Forbidden
    """
    data = request.get_json()

    # ── Validate required fields ───────────────────────────────────────
    if not data or "pdf" not in data or "xml" not in data:
        return jsonify({"error": "Missing required fields: 'pdf' and 'xml'"}), 400

    try:
        pdf_bytes = base64.b64decode(data["pdf"]["content"])
        xml_bytes = base64.b64decode(data["xml"]["content"])
    except Exception:
        return jsonify({"error": "Invalid Base64 encoding in 'pdf' or 'xml'"}), 400

    lang = data.get("lang", "en-US")
    afrelationship = data.get("afrelationship", "Data")
    attachments_raw = data.get("attachments", [])

    # Decode optional attachments
    attachments = []
    for att in attachments_raw:
        try:
            attachments.append({
                "content": base64.b64decode(att["content"]),
                "mimeType": att.get("mimeType", "application/octet-stream"),
                "filename": att.get("filename", "attachment"),
            })
        except Exception:
            return jsonify({"error": "Invalid Base64 in attachment"}), 400

    # ── Call business logic (a3.py) ────────────────────────────────────
    # from app.a3 import generate_pdfa3
    # result_bytes = generate_pdfa3(pdf_bytes, xml_bytes, lang, afrelationship, attachments)

    # Placeholder — replace with real a3 logic:
    result_bytes = generate_pdfa3(pdf_bytes,xml_bytes,lang,afrelationship,attachments)
    result_b64 = base64.b64encode(result_bytes).decode("utf-8")
    logger.info("PDF/A-3 generated successfully.")

    return jsonify({
        "successful": True,
        "pdfa3": {"content": result_b64}
    }), 200
@pdf_a3_bp.route("/extract", methods=["POST"])
@require_auth
def extract():
    """
    Extract attachments from a PDF/A-3 document.
    ---
    security:
      - Bearer: []
    tags:
      - PDF/A-3
    consumes:
      - application/json
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - pdfa3
          properties:
            pdfa3:
              type: object
              properties:
                content:
                  type: string
                  description: Base64-encoded PDF/A-3 document
    responses:
      200:
        description: Attachments extracted successfully
        schema:
          type: object
          properties:
            successful:
              type: boolean
            attachments:
              type: array
              items:
                type: object
                properties:
                  content:
                    type: string
                  mimeType:
                    type: string
                  filename:
                    type: string
            xml:
              type: object
              properties:
                content:
                  type: string
                mimeType:
                  type: string
                filename:
                  type: string
      400:
        description: Bad Request
      401:
        description: Unauthorized
      403:
        description: Forbidden
    """
    data = request.get_json()

    if not data or "pdfa3" not in data:
        return jsonify({"error": "Missing required field: 'pdfa3'"}), 400

    try:
        pdf_bytes = base64.b64decode(data["pdfa3"]["content"])
    except Exception:
        return jsonify({"error": "Invalid Base64 encoding in 'pdfa3'"}), 400

    # 1. Call business logic to get raw bytes
    attachments, xml_data = extract_pdfa3(pdf_bytes)

    # 2. Convert raw bytes to Base64 strings so JSON can handle them
    # Convert the main XML file
    if xml_data and "content" in xml_data:
        xml_data["content"] = base64.b64encode(xml_data["content"]).decode("utf-8")

    # Convert all other attachments
    for att in attachments:
        if "content" in att:
            att["content"] = base64.b64encode(att["content"]).decode("utf-8")

    logger.info("PDF/A-3 extraction completed and encoded to Base64.")

    return jsonify({
        "successful": True,
        "attachments": attachments,
        "xml": xml_data
    }), 200