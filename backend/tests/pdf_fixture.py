"""Small generated PDFs for testing without third-party fixtures or private content."""

from pathlib import Path


def pdf(
    *pages: bytes, active: bool = False, unicode_text: bool = False, encrypted: bool = False
) -> bytes:
    kids = b" ".join(f"{5 + index * 2} 0 R".encode() for index in range(len(pages)))
    extra = b" /OpenAction << /S /JavaScript /JS (synthetic marker) >>" if active else b""
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica"
    if unicode_text:
        font += f" /ToUnicode {5 + len(pages) * 2} 0 R".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R" + extra + b" >>",
        b"<< /Type /Pages /Kids [" + kids + b"] /Count " + str(len(pages)).encode() + b" >>",
        font + b" >>",
        b"<< >>",
    ]
    for number, page in enumerate(pages):
        objects += [
            (
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 300]"
                b" /Resources << /Font << /F1 3 0 R >> >> /Contents "
                + f"{6 + number * 2} 0 R >>".encode()
            ),
            _stream(page),
        ]
    if unicode_text:
        objects.append(_stream(b"begincmap 1 beginbfchar <41> <0939> endbfchar endcmap"))
    trailer = ""
    if encrypted:
        # A standard encryption dictionary with a nonmatching user key exercises
        # password rejection before the parser reads the protected content.
        objects.append(
            b"<< /Filter /Standard /V 1 /R 2 /P -4 /O <"
            + b"1" * 64
            + b"> /U <"
            + b"2" * 64
            + b"> >>"
        )
        trailer = f" /Encrypt {len(objects)} 0 R /ID [<abcd> <abcd>]"
    result = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, data in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f"{number} 0 obj\n".encode() + data + b"\nendobj\n")
    xref = len(result)
    result.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        result.extend(f"{offset:010d} 00000 n \n".encode())
    result.extend(
        (
            f"trailer\n<< /Root 1 0 R /Size {len(offsets)}{trailer} >>\nstartxref\n{xref}\n%%EOF\n"
        ).encode()
    )
    return bytes(result)


def _stream(data: bytes) -> bytes:
    return f"<< /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream"


def text_page(value: str) -> bytes:
    return f"BT /F1 14 Tf 40 240 Td ({value}) Tj ET\n".encode()


def table_page() -> bytes:
    return (
        text_page("TenderPilot generated procurement fixture")
        + b"40 100 m 240 100 l 240 180 l 40 180 l h S\n"
        + b"140 100 m 140 180 l S\n40 140 m 240 140 l S\n"
        + b"BT /F1 11 Tf 48 154 Td (Item) Tj 100 0 Td (Quantity) Tj ET\n"
        + b"BT /F1 11 Tf 48 115 Td (Pump) Tj 100 0 Td (12) Tj ET\n"
    )


def write_sample(path: Path) -> None:
    path.write_bytes(pdf(table_page(), text_page("Inspection and commissioning instructions")))
