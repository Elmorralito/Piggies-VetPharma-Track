"""Minimal valid PDFs for receipt-extraction tests.

Each line is a positioned text operator so a layout reader keeps the line breaks.
"""

from __future__ import annotations


def pdf_pages(texts: list[str]) -> bytes:
    """One page per string. Newlines inside a string become separate text lines."""
    streams = [_content_stream(text) for text in texts]
    page_ids = [4 + index * 2 for index in range(len(texts))]
    content_ids = [page_id + 1 for page_id in page_ids]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {len(texts)} /Kids [{kids}] >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for stream, content_id in zip(streams, content_ids, strict=True):
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode()
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    return _serialize(objects)


def _content_stream(text: str) -> bytes:
    commands = ["BT", "/F1 12 Tf"]
    y_position = 720
    for line in text.split("\n"):
        literal = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        commands.append(f"1 0 0 1 72 {y_position} Tm ({literal}) Tj")
        y_position -= 16
    commands.append("ET")
    return "\n".join(commands).encode("latin-1")


def _serialize(objects: list[bytes]) -> bytes:
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{index} 0 obj\n".encode())
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref_at = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode())
    out.extend((f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n").encode())
    return bytes(out)
