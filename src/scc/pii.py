"""Mask personal data in transcripts before they are stored or sent to a model.

Rules-based on purpose: predictable, testable, no extra model. Covers the
data a seller collects on a Polish insurance call: PESEL, phone numbers,
e-mail, IBAN, car registration plates, postal codes and the customer's name
(known from the CRM record), also in the spoken forms speech-to-text produces.
Free-form names of other people are NOT caught; see "Limitations" in the README.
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


# Speech-to-text output writes numbers and e-mails the way they were spoken, so a second set of
# rules catches the spoken forms: digit groups ("81 775 882 252"), very large numbers in words
# ("55 miliardów 242 miliony ..."), e-mails where the "@" was lost ("a.jablonska80.com").
SPOKEN_NUMBER = re.compile(r"\b\d{1,3} miliard\w*(?: \d{1,3} milion\w*)?(?: \d{1,3} tysi\w*)?(?: \d{1,3})?\b")
DIGIT_RUN = re.compile(r"(?<![\d,.])\d{1,4}(?:[ -]\d{1,4}){1,6}(?![\d,.])")
# initial + surname ("a.jablonska80.com", "B. Wieczorek45.com") or name with digits; plain sites ("kalinowa.pl") stay
EMAIL_NO_AT = re.compile(r"\b(?!www\b)(?:[A-Za-z]{1,2}\. ?[A-Za-zÀ-ž]+\d*|[A-Za-zÀ-ž]+\d+)\.(?:com|pl|net|eu|org)\b")


def _digit_run(m: re.Match) -> str | None:
    digits = re.sub(r"\D", "", m.group(0))
    if len(digits) == 11 and not digits.startswith("48"):
        return "PESEL"
    if len(digits) == 9 or (len(digits) == 11 and digits.startswith("48")):
        return "PHONE"
    if len(digits) == 26:
        return "IBAN"
    return None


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

    def run(m):
        label = _digit_run(m)
        if not label:
            return m.group(0)
        found.append((label, m.group(0)))
        return f"[{label}]"

    patterns = dict(PATTERNS)
    for label in ("EMAIL", "IBAN"):  # written forms with fixed structure first
        text = patterns[label].sub(repl(label), text)
    text = SPOKEN_NUMBER.sub(repl("PESEL"), text)
    text = DIGIT_RUN.sub(run, text)  # whole digit groups before the 9-digit phone rule can split them
    for label in ("PESEL", "PHONE", "POSTCODE", "PLATE"):
        text = patterns[label].sub(repl(label), text)
    text = EMAIL_NO_AT.sub(repl("EMAIL"), text)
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
