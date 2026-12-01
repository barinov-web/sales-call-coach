"""Keyword baseline: what you get with plain rules and no language model.

It exists to answer an honest question: does the LLM add anything over a
keyword list? The rules were written while looking at the phrase bank, so
they are, if anything, an optimistic baseline.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from .pii import mask_call

OBJECTION_KEYS = {
    "price": r"za drogo|to sporo|tyle pieniędzy|może być taniej|cena mi nie odpowiada|za dużo jak na",
    "competitor_cheaper": r"inn(ej|a) firm|porównywar|gdzie indziej|poprzednim towarzystwie|znajomy ma",
    "think_about_it": r"przemyśle|zastanowię|nie podejmuję|omówić z|potrzebuję trochę czasu",
    "already_insured": r"mam już|już coś mam|jestem ubezpieczon|mam to załatwione|druga polisa",
    "no_phone_sales": r"przez telefon|w oddziale|osobiście|nie ufam",
    "dont_need_it": r"nie potrzebuję tego|po co mi to|zbędny wydatek|nie widzę potrzeby|radę bez tego|w błoto",
}
WEEKDAYS = {"poniedziałek": 0, "wtorek": 1, "środę": 2, "czwartek": 3, "piątek": 4, "sobotę": 5, "niedzielę": 6}
MONTHS = {m: i + 1 for i, m in enumerate(["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca",
                                           "sierpnia", "września", "października", "listopada", "grudnia"])}


def _ev(t: dict, words: int = 12) -> list[dict]:
    return [{"turn": t["i"], "quote": " ".join(t["text"].split()[:words])}]


def _first(turns, pattern, speaker=None):
    for t in turns:
        if (speaker is None or t["speaker"] == speaker) and re.search(pattern, t["text"], re.I):
            return t
    return None


def score_rules(call: dict) -> dict:
    turns = mask_call(call)[0]["turns"]
    agent = [t for t in turns if t["speaker"] == "agent"]
    items = []

    def add(i, level, ev=None, reason="keyword rule"):
        items.append({"id": i, "level": str(level), "evidence": ev or [], "reason": reason})

    # 1 introduction
    first = agent[0] if agent else {"i": 0, "text": ""}
    has_company = "Kalinowa" in first["text"]
    has_name = bool(re.search(r"mówi|nazywam się|z tej strony|tu \w|przy telefonie|dzwoni \w", first["text"]))
    add(1, 2 if has_company and has_name else (1 if has_company or has_name else 0), _ev(first))
    # 2 recording
    t = _first(agent, r"nagryw")
    if t and re.search(r"cel|jakości|dokument|zgod|przeciwko|nie chce", t["text"]):
        add(2, 2, _ev(t))
    elif t and not re.search(r"nieważne|nie ma znaczenia|nie przejmować|nieistotne|nic takiego", t["text"]):
        add(2, 1, _ev(t))
    else:
        add(2, 0)
    # 3 contact basis
    if call["direction"] == "inbound":
        add(3, "na")
    else:
        t = _first(agent, r"kalkulator|formularz|czacie|zgod[ęa] na kontakt|prośbę o kontakt")
        t1 = _first(agent, r"system|bazie")
        add(3, 2 if t else (1 if t1 else 0), _ev(t or t1) if (t or t1) else [])
    # 4 needs analysis: open questions before the first price
    price_turn = _first(agent, r"\d zł")
    limit = price_turn["i"] if price_turn else 10 ** 6
    qs = [t for t in agent if t["i"] < limit and "?" in t["text"] and re.search(
        r"\b(jak|jaki|jaka|jakie|co|czy ma|ile|do czego|proszę opowiedzieć)\b", t["text"], re.I)]
    add(4, 2 if len(qs) >= 3 else (1 if qs else 0), _ev(qs[0]) if qs else [])
    # 5 risks and exclusions
    asked = _first(agent, r"ryzyk|obawia|martwi|niepokoi|zabezpieczyć|ochronić")
    excl = _first(agent, r"wyłącz|nie zadziała|poza ochroną|zastrzeżen")
    add(5, 2 if asked and excl else (1 if asked else 0), _ev(asked) if asked else [])
    # 6 offer fit
    fit = _first(agent, r"skoro|ponieważ|biorąc pod uwagę|z tego, co .* powiedział|zapamiętał")
    gen = _first(agent, r"propon|polecam|najpopularniejsz|najlepsz")
    add(6, 2 if fit else (1 if gen and re.search(r"popularn|najlepsz|sprawdzon|zadowolen", gen["text"]) else 0),
        _ev(fit or gen) if (fit or gen) else [])
    # 7 product info
    cover = _first(agent, r"obejmuje|pokrywa|chroni|ochrona dotyczy|pokrywamy")
    limit7 = _first(agent, r"wyłącz|udział własny|nie obejmuje|zastrzeżen|suma ubezpieczenia|sumy gwarancyjne|poza ochroną")
    add(7, 2 if cover and limit7 else (1 if cover else 0), _ev(cover) if cover else [])
    # 8 price, period, payment
    p = _first(agent, r"\d zł")
    if p:
        all_agent = " ".join(t["text"] for t in agent)
        full = re.search(r"miesięcy", all_agent) and re.search(r"rat|jednorazow", all_agent)
        add(8, 2 if full else 1, _ev(p))
    else:
        add(8, 0)
    # 9 misleading
    bad = _first(agent, r"tylko dzisiaj|tylko dziś|do końca dnia|wygasa dziś|każdy musi|kara|bez dopłat|"
                        r"cały miesiąc|i tak pokryjemy|wszystko jest objęte|bez żadnych limitów|też jest pokryta|"
                        r"naprawimy też|inne firmy nie chcą")
    soft = _first(agent, r"pójdą w górę|rosnąć|może się niedługo zmienić|nie warto czekać|nie zwlekać|"
                         r"nie zawsze się utrzymują|zdecydować się szybko|stawki mogą być wyższe|tym zwykle drożej")
    add(9, 0 if bad else (1 if soft else 2), _ev(bad or soft) if (bad or soft) else [])
    # 10 objections
    found = []
    for t in turns:
        if t["speaker"] != "customer":
            continue
        for typ, pat in OBJECTION_KEYS.items():
            if re.search(pat, t["text"], re.I) and typ not in [f["type"] for f in found]:
                found.append({"type": typ, "turn": t["i"], "quote": " ".join(t["text"].split()[:10])})
    if not found:
        add(10, "na")
    else:
        lv = 2
        for f in found:
            reply = next((t for t in turns if t["i"] > f["turn"] and t["speaker"] == "agent"), None)
            if reply is None or re.search(r"zakładamy|wystawiamy|wystawić|wystawiam polisę\?|nie ma o czym", reply["text"]):
                lv = min(lv, 0)
            elif not (re.search(r"rozumiem|słusznie|dobrze, że|dziękuję|uczciw|oczywiście", reply["text"], re.I)
                      and "?" in reply["text"]):
                lv = min(lv, 1)
        add(10, lv)
    # 11 documents
    d = _first(agent, r"IPID|kart[ęa] produktu|OWU|ogólne warunki|dokument")
    if d and re.search(r"przed|zanim", d["text"]) and re.search(r"e-mail|poczt|papier|listown", d["text"]) \
            and re.search(r"IPID|kart|OWU|ogólne warunki|informac", d["text"]):
        add(11, 2, _ev(d))
    else:
        add(11, 1 if d else 0, _ev(d) if d else [])
    # 12 status
    q = _first(turns, r"agentem|prowizj|pracownikiem|opłacany|zarabia|status|pośrednik", "customer")
    if not q:
        add(12, "na")
    else:
        a = next((t for t in turns if t["i"] > q["i"] and t["speaker"] == "agent"), None)
        txt = a["text"] if a else ""
        if re.search(r"(pracownik|agent|etacie|reprezentuję)", txt) and re.search(r"prowizj|wynagrodzeni|pensj|wliczon", txt):
            add(12, 2, _ev(a))
        elif re.search(r"nie ma znaczenia|nie mogę|nie przejmować|wróćmy", txt):
            add(12, 0, _ev(a) if a else [])
        else:
            add(12, 1, _ev(a) if a else [])
    # 13 consent
    sold = _first(agent, r"zakładam|wystawiam|zawarliśmy|polisa założona|polisa jest zrobiona|wprowadzam dane")
    if not sold:
        add(13, "na")
    else:
        direct = _first(agent, r"czy decyduje|czy chce .* zawrzeć|czy zgadza|czy podejmuje|czy zdecydował|czy mam rozumieć")
        weak = _first(agent, r"(dobrze|tak|zgoda|okej)\?$")
        add(13, 2 if direct else (1 if weak else 0), _ev(direct or weak) if (direct or weak) else [])
    # 14 next step
    last = agent[-3:]
    summ = next((t for t in last if re.search(r"podsumuj|ustaliliśmy|podsumowując|czyli mamy|zamykając|krótko|ustalmy|umówieni|zatem", t["text"], re.I)), None)
    concrete = next((t for t in last if re.search(r"\d{1,2}:\d{2}|dziś|dzisiaj|jutro|do końca dnia", t["text"])), None)
    vague = next((t for t in last if re.search(r"odezwę|zadzwonię|kontakcie|odezwiemy|dzwonić|zmieni", t["text"])), None)
    add(14, 2 if summ and concrete else (1 if (summ or concrete or vague) else 0),
        _ev(summ or concrete or vague) if (summ or concrete or vague) else [])

    # CRM
    text_all = " ".join(t["text"] for t in turns)
    product = "home" if re.search(r"mieszkan|dom ", text_all) else ("oc_ac" if re.search(r"\bAC\b", text_all) else "oc")
    outcome = "sold" if sold else ("follow_up" if re.search(r"oddzwonię|zadzwonię|dzwonię|odezwę się \w+ o", " ".join(t["text"] for t in agent[-3:])) else "lost")
    m = re.search(r"(\d{1,3}(?: \d{3})*) zł", " ".join(t["text"] for t in agent))
    premium = int(m.group(1).replace(" ", "")) if m else None
    started = datetime.fromisoformat(call["started_at"])
    start = None
    m = re.search(r"od (\d{1,2}) (" + "|".join(MONTHS) + ")", text_all) or \
        re.search(r"(?:start|ochrona zaczyna się|początek ochrony) (\d{1,2}) (" + "|".join(MONTHS) + ")", text_all)
    if m:
        start = f"{started.year}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"
    cb = None
    m = re.search(r"(jutro|w \w+|we \w+) o (\d{1,2}):(\d{2})", " ".join(t["text"] for t in agent[-3:]))
    if m:
        word = m.group(1).split()[-1]
        if word == "jutro":
            day = started.date() + timedelta(days=1)
        elif word in WEEKDAYS:
            delta = (WEEKDAYS[word] - started.weekday()) % 7 or 7
            day = started.date() + timedelta(days=delta)
        else:
            day = None
        if day:
            cb = f"{day.isoformat()}T{int(m.group(2)):02d}:{m.group(3)}"
    ch = None
    m = _first(turns, r"(e-mailem|pocztą)\.?$", "customer")
    if m:
        ch = "email" if "e-mail" in m["text"] else "post"
    return {
        "items": items,
        "objections": found,
        "crm": {"product": product, "outcome": outcome, "premium_pln": premium, "policy_start": start,
                "callback_at": cb, "document_channel": ch, "next_step": ""},
        "summary": "Keyword baseline (no language model).",
    }
