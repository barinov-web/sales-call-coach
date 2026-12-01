"""Mask personal data in transcripts before they are stored or sent to a model.

Rules-based on purpose: predictable, testable, no extra model. Covers the
data a seller collects on a Polish insurance call: PESEL, phone numbers,
e-mail, IBAN, car registration plates, postal codes and the customer's name
(known from the CRM record). Free-form names of other people are NOT caught;
see "Limitations" in the README.
"""

from __future__ import annotations

import re

PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("IBAN", re.compile(r"\bPL ?\d{2}(?: ?\d{4}){6}\b")),
    ("PESEL", re.compile(r"(?<!\d)\d{11}(?!\d)")),
    ("PHONE", re.compile(r"(?<![\d-])(?:\+48 ?)?\d{3}[ -]?\d{3}[ -]?\d{3}(?![\d-])")),
    ("POSTCODE", re.compile(r"(?<!\d)\d{2}-\d{3}(?!\d)")),
    # Polish plates: 2-3 letter district code + 4-5 characters, e.g. "DW 4821K", "WPI 12345"
    ("PLATE", re.compile(r"\b[A-Z]{2,3} ?(?=[A-Z0-9]{4,5}\b)(?=[A-Z0-9]*\d)[A-Z0-9]{4,5}\b")),
]


def _name_forms(full_name: str) -> list[str]:
    """Surname and common Polish case forms (Kowalski -> Kowalskiego, Kowalska -> Kowalskiej ...)."""
    forms = set()
    parts = full_name.split()
    for part in parts:
        forms.add(part)
        if part.endswith("ski") or part.endswith("cki") or part.endswith("dzki"):
            stem = part[:-1]
            forms.update({stem + "iego", stem + "iemu", stem + "im"})
        elif part.endswith("ska") or part.endswith("cka") or part.endswith("dzka"):
            stem = part[:-1]
            forms.update({stem + "iej", stem + "ą"})
    return sorted(forms, key=len, reverse=True)


def mask(text: str, names: list[str] | None = None) -> tuple[str, list[tuple[str, str]]]:
    """Return masked text and a list of (label, original) pairs that were masked."""
    found: list[tuple[str, str]] = []

    def repl(label):
        def _r(m):
            found.append((label, m.group(0)))
            return f"[{label}]"
        return _r

    for label, pat in PATTERNS:
        text = pat.sub(repl(label), text)
    for name in names or []:
        for form in _name_forms(name):
            pat = re.compile(rf"\b{re.escape(form)}\b")
            text = pat.sub(repl("NAME"), text)
    return text, found


def mask_call(call: dict) -> tuple[dict, list[tuple[str, str]]]:
    """Copy of the call with masked turn texts and customer name."""
    names = [call.get("customer", {}).get("name", "")]
    names = [n for n in names if n]
    all_found: list[tuple[str, str]] = []
    turns = []
    for t in call["turns"]:
        masked, found = mask(t["text"], names)
        all_found += found
        turns.append({**t, "text": masked})
    out = {**call, "turns": turns}
    if "customer" in out:
        out["customer"] = {**out["customer"], "name": "[NAME]"}
    return out, all_found
