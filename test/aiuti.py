"""Aiuti per i test: PDF finti con testo, risposte HTTP finte."""
import json


def fai_pdf(righe, pad=12000):
    """PDF minimo con testo estraibile (Helvetica), con padding per superare la dimensione minima."""
    testo = "BT /F1 12 Tf 50 750 Td 14 TL " + " ".join(f"({r.replace('(', '').replace(')', '')}) '" for r in righe) + " ET"
    oggetti = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(testo)} >>\nstream\n{testo}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offs = []
    for i, o in enumerate(oggetti, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    out += b"%" + b"x" * pad + b"\n"
    xref = len(out)
    out += f"xref\n0 {len(oggetti)+1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(oggetti)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


class Risposta:
    def __init__(self, status=200, corpo=b"", url="", ctype="application/pdf"):
        self.status_code = status
        self.content = corpo if isinstance(corpo, bytes) else (json.dumps(corpo).encode() if not isinstance(corpo, str) else corpo.encode())
        self.url = url
        self.text = self.content.decode("latin-1")
        self.headers = {"content-type": ctype}

    def json(self):
        return json.loads(self.content)

    def iter_content(self, n):
        for i in range(0, len(self.content), n):
            yield self.content[i:i + n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")
