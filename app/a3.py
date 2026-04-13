"""
app/a3.py

Business logic for PDF/A-3 generation and extraction.
Uses pikepdf to embed and extract attached files inside PDF/A-3 compliant documents.
"""

import io
import logging
import mimetypes
from datetime import datetime, timezone

import pikepdf
from pikepdf import Dictionary, Array, Name, String, Pdf

logger = logging.getLogger("PDF-a3")


# ─────────────────────────────────────────────────────────────
# HELPER: build the EmbeddedFile stream object
# ─────────────────────────────────────────────────────────────

def _make_embedded_file(pdf: Pdf, data: bytes, mime_type: str, filename: str) -> pikepdf.Object:
    """
    Create a PDF EmbeddedFile stream for the given raw bytes.
    This stream is what gets attached inside the PDF.
    """
    now = datetime.now(timezone.utc).strftime("D:%Y%m%d%H%M%S+00'00'")

    ef_stream = pdf.make_stream(data)
    ef_stream.stream_dict = Dictionary(
        Type=Name("/EmbeddedFile"),
        Subtype=String(mime_type),
        Params=Dictionary(
            Size=len(data),
            CreationDate=String(now),
            ModDate=String(now),
        ),
    )
    return ef_stream


def _make_filespec(pdf: Pdf, ef_stream: pikepdf.Object, filename: str, mime_type: str, af_relationship: str) -> Dictionary:
    """
    Create a PDF Filespec dictionary that wraps the EmbeddedFile stream.
    The Filespec is what the PDF catalog references in its EmbeddedFiles list.
    """
    return Dictionary(
        Type=Name("/Filespec"),
        F=String(filename),
        UF=String(filename),
        Subtype=String(mime_type),
        AFRelationship=Name(f"/{af_relationship}"),
        EF=Dictionary(
            F=ef_stream,
            UF=ef_stream,
        ),
    )


# ─────────────────────────────────────────────────────────────
# PUBLIC: generate_pdfa3
# ─────────────────────────────────────────────────────────────

def generate_pdfa3(
    pdf_bytes: bytes,
    xml_bytes: bytes,
    lang: str = "en-US",
    af_relationship: str = "Data",
    attachments: list = None,
) -> bytes:
    """
    Embed XML metadata and optional file attachments into a base PDF,
    producing a PDF/A-3 compliant document.

    Args:
        pdf_bytes:      Raw bytes of the base PDF.
        xml_bytes:      Raw bytes of the XML metadata to embed.
        lang:           Language code (e.g. 'en-US').
        af_relationship: PDF/A-3 AF relationship (e.g. 'Data', 'Source', 'Alternative').
        attachments:    List of dicts with keys: content (bytes), mimeType (str), filename (str).

    Returns:
        Raw bytes of the generated PDF/A-3 document.
    """
    if attachments is None:
        attachments = []

    logger.info("Starting PDF/A-3 generation. Attachments count: %d", len(attachments))

    pdf = Pdf.open(io.BytesIO(pdf_bytes))

    # ── 1. Set PDF/A-3 metadata in the document catalog ──────────────
    now = datetime.now(timezone.utc).strftime("D:%Y%m%d%H%M%S+00'00'")

    if "/Info" not in pdf.trailer:
        pdf.trailer["/Info"] = pdf.make_indirect(Dictionary())

    info = pdf.trailer["/Info"]
    info["/Creator"]  = String("PDF/A-3 Web API")
    info["/Producer"] = String("pikepdf / PDF/A-3 Web API")
    info["/CreationDate"] = String(now)
    info["/ModDate"]      = String(now)

    # Mark document language
    pdf.Root["/Lang"] = String(lang)

    # ── 2. Build the Names tree for embedded files ────────────────────
    #    The PDF spec requires all embedded files to be listed in
    #    /Root/Names/EmbeddedFiles as a flat name-tree (alternating
    #    key-value pairs).
    name_pairs = []   # [String(key), filespec_ref, ...]
    af_array   = []   # array of indirect references for /AF entry

    # ── 3. Embed the XML file first ───────────────────────────────────
    xml_mime     = "application/xml"
    xml_filename = "metadata.xml"

    xml_ef      = _make_embedded_file(pdf, xml_bytes, xml_mime, xml_filename)
    xml_filespec = _make_filespec(pdf, xml_ef, xml_filename, xml_mime, af_relationship)
    xml_ref      = pdf.make_indirect(xml_filespec)

    name_pairs.extend([String(xml_filename), xml_ref])
    af_array.append(xml_ref)

    logger.info("XML embedded: %s (%d bytes)", xml_filename, len(xml_bytes))

    # ── 4. Embed optional attachments ─────────────────────────────────
    for i, att in enumerate(attachments):
        data      = att["content"]          # already decoded bytes
        mime_type = att.get("mimeType", "application/octet-stream")
        filename  = att.get("filename", f"attachment_{i+1}")

        # Guess extension if mime is generic
        if mime_type == "application/octet-stream" and "." not in filename:
            ext = mimetypes.guess_extension(mime_type) or ".bin"
            filename = filename + ext

        ef      = _make_embedded_file(pdf, data, mime_type, filename)
        filespec = _make_filespec(pdf, ef, filename, mime_type, af_relationship)
        ref      = pdf.make_indirect(filespec)

        name_pairs.extend([String(filename), ref])
        af_array.append(ref)

        logger.info("Attachment embedded: %s (%d bytes)", filename, len(data))

    # ── 5. Register all embedded files in /Root/Names/EmbeddedFiles ───
    if "/Names" not in pdf.Root:
        pdf.Root["/Names"] = pdf.make_indirect(Dictionary())

    pdf.Root["/Names"]["/EmbeddedFiles"] = Dictionary(
        Names=Array(name_pairs)
    )

    # ── 6. Set /AF (Associated Files) on the document catalog ─────────
    #    Required by PDF/A-3 spec: the catalog must reference all
    #    associated files via an /AF array.
    pdf.Root["/AF"] = Array(af_array)

    # ── 7. Save to bytes ──────────────────────────────────────────────
    output = io.BytesIO()
    pdf.save(output)
    result = output.getvalue()

    logger.info("PDF/A-3 generation complete. Output size: %d bytes", len(result))
    return result


# ─────────────────────────────────────────────────────────────
# PUBLIC: extract_pdfa3
# ─────────────────────────────────────────────────────────────

def extract_pdfa3(pdf_bytes: bytes) -> tuple:
    """
    Extract all embedded files (including XML metadata) from a PDF/A-3 document.

    Args:
        pdf_bytes: Raw bytes of the PDF/A-3 document.

    Returns:
        A tuple: (attachments, xml_data)
            attachments: list of dicts with keys: content (bytes), mimeType (str), filename (str)
            xml_data:    dict with keys: content (bytes), mimeType (str), filename (str)
                         Returns None if no XML file was found.
    """
    logger.info("Starting PDF/A-3 extraction.")

    pdf = Pdf.open(io.BytesIO(pdf_bytes))

    attachments = []
    xml_data    = None

    # ── 1. Navigate to /Root/Names/EmbeddedFiles/Names ────────────────
    try:
        names_tree = pdf.Root["/Names"]["/EmbeddedFiles"]["/Names"]
    except (KeyError, AttributeError):
        logger.warning("No EmbeddedFiles found in this PDF.")
        return attachments, xml_data

    # The Names array is flat: [name, filespec, name, filespec, ...]
    items = list(names_tree)
    if len(items) % 2 != 0:
        logger.error("Malformed EmbeddedFiles Names array (odd length).")
        return attachments, xml_data

    # ── 2. Iterate over every filespec ────────────────────────────────
    for i in range(0, len(items), 2):
        filename_obj = items[i]
        filespec     = items[i + 1]

        filename = str(filename_obj)

        # Extract raw bytes from the EmbeddedFile stream
        try:
            ef_stream = filespec["/EF"]["/F"]
            raw_data  = ef_stream.read_bytes()
        except (KeyError, AttributeError):
            logger.warning("Could not read EmbeddedFile stream for '%s'. Skipping.", filename)
            continue

        # Detect mime type
        mime_type = "application/octet-stream"
        if "/Subtype" in filespec:
            mime_type = str(filespec["/Subtype"])
        elif "/Subtype" in ef_stream.stream_dict:
            mime_type = str(ef_stream.stream_dict["/Subtype"])

        # Fallback: guess from filename extension
        if mime_type == "application/octet-stream":
            guessed, _ = mimetypes.guess_type(filename)
            if guessed:
                mime_type = guessed

        logger.info("Extracted: %s (%s, %d bytes)", filename, mime_type, len(raw_data))

        entry = {
            "content":  raw_data,
            "mimeType": mime_type,
            "filename": filename,
        }

        # Separate XML from general attachments
        if mime_type in ("application/xml", "text/xml") or filename.endswith(".xml"):
            xml_data = entry
        else:
            attachments.append(entry)

    logger.info(
        "Extraction complete. Attachments: %d, XML found: %s",
        len(attachments),
        xml_data is not None,
    )

    return attachments, xml_data