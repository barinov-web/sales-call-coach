"""Synthetic call generator.

Every call is built in two steps:
1. a *plan*: seller, product, direction, objections, outcome and the target
   level (0/1/2/na) for each of the 14 scorecard items;
2. *text*: for each block of the call the generator picks a Polish variant of
   exactly that level from data/generator/phrasebank.pl.json and fills slots.

Because the level is decided before the text, every call comes with a known
correct answer (ground truth) for all scorecard items, the objections and the
CRM fields. Same seed -> same calls.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path

from . import DATA_DIR
from .scorecard import NA

PHRASEBANK = DATA_DIR / "generator" / "phrasebank.pl.json"
COMPANY = "TU Kalinowa"
WEEK_START = date(2026, 11, 23)  # Monday
TZ = "+01:00"

SLOT_RE = re.compile(r"\{([A-Za-z_0-9]+)\}")

OBJECTION_TYPES = (
    "price",
    "think_about_it",
    "competitor_cheaper",
    "already_insured",
    "no_phone_sales",
    "dont_need_it",
)

PRICE_OBJECTIONS = ("price", "competitor_cheaper")

PRODUCTS = {
    "oc": "ubezpieczenie OC",
    "oc_ac": "pakiet OC z AC",
    "home": "ubezpieczenie mieszkania",
}
PRODUCT_LABEL = {"oc": "Car OC", "oc_ac": "Car OC+AC", "home": "Home"}

# --------------------------------------------------------------------------
# People (all fictional)
# --------------------------------------------------------------------------

SELLERS = [
    # id, name, gender, team, archetype, special weaknesses {item: (p0, p1, p2)}
    ("S01", "Marta Zielińska", "f", "Team North", "strong", {}),
    ("S02", "Paweł Wróbel", "m", "Team North", "average", {11: (0.55, 0.30, 0.15)}),
    ("S03", "Karolina Mazur", "f", "Team North", "solid", {}),
    ("S04", "Tomasz Pawlak", "m", "Team North", "weak", {9: (0.35, 0.25, 0.40)}),
    ("S05", "Agnieszka Sikora", "f", "Team North", "solid", {10: (0.30, 0.45, 0.25)}),
    ("S06", "Michał Kubiak", "m", "Team North", "average", {4: (0.15, 0.65, 0.20)}),
    ("S07", "Natalia Górska", "f", "Team South", "strong", {}),
    ("S08", "Kamil Wieczorek", "m", "Team South", "new_hire", {5: (0.45, 0.40, 0.15), 7: (0.35, 0.45, 0.20)}),
    ("S09", "Joanna Baran", "f", "Team South", "average", {2: (0.30, 0.45, 0.25)}),
    ("S10", "Łukasz Szulc", "m", "Team South", "solid", {14: (0.25, 0.45, 0.30)}),
    ("S11", "Ewelina Kaczmarek", "f", "Team South", "weak", {}),
    ("S12", "Damian Rutkowski", "m", "Team South", "new_hire", {11: (0.40, 0.40, 0.20), 13: (0.35, 0.40, 0.25)}),
]

ARCHETYPES = {  # (p0, p1, p2) for a normal item
    "strong": (0.04, 0.12, 0.84),
    "solid": (0.08, 0.22, 0.70),
    "average": (0.17, 0.33, 0.50),
    "weak": (0.30, 0.40, 0.30),
    "new_hire": (0.25, 0.40, 0.35),
}
SKILL = {"strong": 0.9, "solid": 0.7, "average": 0.5, "weak": 0.3, "new_hire": 0.35}

SURNAMES = [
    ("Nowak", "Nowak"), ("Kowalski", "Kowalska"), ("Wiśniewski", "Wiśniewska"),
    ("Lewandowski", "Lewandowska"), ("Dąbrowski", "Dąbrowska"), ("Wójcik", "Wójcik"),
    ("Kamiński", "Kamińska"), ("Zając", "Zając"), ("Krawczyk", "Krawczyk"),
    ("Piotrowski", "Piotrowska"), ("Grabowski", "Grabowska"), ("Jabłoński", "Jabłońska"),
    ("Michalski", "Michalska"), ("Adamczyk", "Adamczyk"), ("Dudek", "Dudek"),
    ("Stępień", "Stępień"), ("Wieczorek", "Wieczorek"), ("Olszewski", "Olszewska"),
]
FIRST_M = ["Piotr", "Krzysztof", "Andrzej", "Marek", "Jakub", "Adam", "Grzegorz", "Rafał", "Wojciech", "Mateusz"]
FIRST_F = ["Anna", "Katarzyna", "Małgorzata", "Ewa", "Magdalena", "Monika", "Aleksandra", "Beata", "Dorota", "Justyna"]

# --------------------------------------------------------------------------
# Product facts (fictional product terms of the fictional insurer)
# --------------------------------------------------------------------------

CARS = [
    "Skoda Octavia z 2019 roku", "Toyota Corolla z 2021 roku", "Opel Astra z 2014 roku",
    "Kia Ceed z 2020 roku", "Ford Focus z 2016 roku", "Hyundai i30 z 2022 roku",
    "Volkswagen Golf z 2017 roku", "Dacia Duster z 2021 roku", "Renault Clio z 2013 roku",
    "Fiat Tipo z 2018 roku",
]
HOMES = [
    "mieszkanie 54 m² na Krzykach we Wrocławiu", "mieszkanie 38 m² na Nadodrzu",
    "mieszkanie 72 m² w bloku na Jeżycach w Poznaniu", "dom 120 m² pod Wrocławiem",
    "kawalerka 29 m² na Bałutach w Łodzi", "mieszkanie 61 m² w nowym bloku na Psim Polu",
]

FACTS = {
    "oc": {
        "needs": [
            ("codziennie dojeżdżam autem do pracy", "dojeżdża {pan} codziennie do pracy",
             "przy codziennych dojazdach łatwiej o stłuczkę, a OC pokrywa szkody, które wyrządzi {pan} innym"),
            ("jeżdżę głównie po mieście, w weekendy do rodziców", "jeździ {pan} głównie po mieście",
             "w mieście najczęściej zdarzają się drobne stłuczki, a z OC naprawa auta poszkodowanego nie idzie z {pana_g} kieszeni"),
            ("dużo jeżdżę służbowo, ponad trzydzieści tysięcy kilometrów rocznie", "robi {pan} duże przebiegi służbowo",
             "przy dużym przebiegu ryzyko wypadku rośnie, a OC chroni {pana} przed roszczeniami poszkodowanych, także za leczenie"),
            ("auto stoi głównie pod blokiem, jeżdżę rzadko", "jeździ {pan} rzadko",
             "przy rzadkiej jeździe wystarczy samo obowiązkowe OC bez dodatków, więc nie przepłaci {pan}"),
        ],
        "risks": [
            ("stłuczka z własnej winy i płacenie z własnej kieszeni",
             "OC pokrywa szkody, które wyrządzi {pan} innym kierowcom i pieszym"),
            ("uszkodzenie cudzego auta na parkingu",
             "szkody w cudzym aucie, także na parkingu, pokrywa {pana_g} OC"),
        ],
        "exclusions": [
            "szkody w {pana_g} własnym samochodzie",
            "jazda po alkoholu, bo wtedy towarzystwo może żądać od kierowcy zwrotu wypłaconej kwoty",
            "szkody wyrządzone przez kierowcę bez prawa jazdy, tu też jest regres",
        ],
        "fake_cover": [
            "przy OC naprawimy też {pana_g} auto, jak to {pan} spowoduje stłuczkę",
            "w OC ma {pan} od razu szyby i opony bez dopłat",
        ],
        "current": [
            "mam OC w innej firmie, kończy się w grudniu",
            "mam OC w innym towarzystwie, polisa kończy się za dwa tygodnie",
            "auto jest świeżo kupione, jeszcze go nie ubezpieczył{em}",
        ],
        "premium": (580, 1450),
        "deductible": "0 zł",
        "sum_insured": "sumy gwarancyjne zgodne z ustawą",
    },
    "oc_ac": {
        "needs": [
            ("codziennie dojeżdżam autem do pracy i parkuję pod blokiem", "dojeżdża {pan} codziennie i parkuje pod blokiem",
             "AC obejmuje kradzież i szkody parkingowe, czyli to, co grozi autu pod blokiem"),
            ("wożę dzieci do szkoły i jeżdżę na zakupy, auto jest na kredyt", "wozi {pan} codziennie dzieci, a auto jest na kredyt",
             "przy aucie na kredyt AC pokryje naprawę albo wartość auta, więc nie zostanie {pan} z ratą za zniszczony samochód"),
            ("często jeżdżę w trasy, w wakacje za granicę", "jeździ {pan} często w trasy, także za granicę",
             "AC działa także za granicą w Europie, więc wakacyjna trasa jest chroniona"),
            ("jeżdżę głównie po mieście, a w nocy auto stoi na ulicy", "auto stoi w nocy na ulicy",
             "auto na ulicy jest narażone na kradzież i wandalizm, a AC obejmuje oba te zdarzenia"),
        ],
        "risks": [
            ("kradzież auta spod bloku", "kradzież auta jest w AC objęta ochroną"),
            ("grad albo gałęzie przy parkowaniu pod drzewami", "szkody od gradu i spadających gałęzi są w AC objęte"),
            ("stłuczka z własnej winy", "stłuczki z {pana_g} winy pokrywa AC"),
        ],
        "exclusions": [
            "szkody, gdy kierowca był pod wpływem alkoholu",
            "kradzież, gdy kluczyki albo dowód rejestracyjny zostały w aucie",
            "zwykłe zużycie części, na przykład opon i klocków hamulcowych",
        ],
        "fake_cover": [
            "auto zastępcze ma {pan} w pakiecie zawsze na cały miesiąc",
            "nawet jak zostawi {pan} kluczyki w aucie, to kradzież i tak pokryjemy",
        ],
        "current": [
            "mam samo OC, kończy się w grudniu",
            "mam tylko OC, auto niedawno wyszło z leasingu",
            "nie mam AC, tylko OC w innej firmie",
        ],
        "premium": (1800, 4200),
        "deductible": "500 zł",
        "sum_insured": None,  # car value, set per call
    },
    "home": {
        "needs": [
            ("mieszkam tam na stałe, mieszkanie jest świeżo po remoncie", "mieszkanie jest świeżo po remoncie i mieszka tam {pan} na stałe",
             "po remoncie wykończenie i wyposażenie są warte najwięcej, a polisa obejmuje i mury, i wyposażenie"),
            ("często wyjeżdżam służbowo i mieszkanie stoi puste", "mieszkanie często stoi puste, gdy {pan} wyjeżdża",
             "gdy mieszkanie stoi puste, największe ryzyko to włamanie i niezauważone zalanie, a oba są w zakresie"),
            ("pracuję z domu i mam tam sporo sprzętu komputerowego", "pracuje {pan} z domu i ma tam sporo sprzętu",
             "sprzęt komputerowy jest objęty jako wyposażenie, na przykład przy kradzieży z włamaniem albo zalaniu"),
            ("mieszkam tam na stałe, to parter w starej kamienicy", "mieszka {pan} na parterze w starej kamienicy",
             "na parterze w starej kamienicy częściej zdarzają się włamania i zalania z pionu, a oba te zdarzenia są objęte"),
        ],
        "risks": [
            ("zalanie przez sąsiada z góry", "zalanie przez sąsiada jest objęte ochroną"),
            ("włamanie pod nieobecność domowników", "kradzież z włamaniem jest objęta ochroną"),
            ("pożar od starej instalacji", "pożar, także od zwarcia instalacji, jest objęty"),
        ],
        "exclusions": [
            "szkody powstające stopniowo, na przykład od wilgoci albo grzyba",
            "kradzież, gdy drzwi nie były zamknięte na zamek",
            "szkody od nieszczelnych okien, które były znaną usterką",
        ],
        "fake_cover": [
            "każda szkoda od wilgoci i grzyba też jest pokryta",
            "rower z piwnicy i rzeczy z balkonu są objęte bez żadnych limitów",
        ],
        "current": [
            "mieszkanie nie jest ubezpieczone",
            "mam polisę z banku do kredytu, ale tylko na mury",
            "polisa kończy mi się za miesiąc i chcę porównać oferty",
        ],
        "premium": (280, 950),
        "deductible": "200 zł",
        "sum_insured": None,  # set per call
    },
}

SOURCES = [
    "wypełnił{a} {pan} kalkulator na naszej stronie i zaznaczył{a} zgodę na kontakt telefoniczny",
    "zostawił{a} {pan} prośbę o kontakt w formularzu na naszej stronie",
    "prosił{a} {pan} wczoraj na czacie na naszej stronie o telefon z ofertą",
]

NOT_INSURED = {"auto jest świeżo kupione, jeszcze go nie ubezpieczył{em}", "mieszkanie nie jest ubezpieczone"}

WEEKDAYS_PL = ["w poniedziałek", "we wtorek", "w środę", "w czwartek", "w piątek", "w sobotę", "w niedzielę"]
MONTHS_GEN = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca",
              "sierpnia", "września", "października", "listopada", "grudnia"]

# --------------------------------------------------------------------------


def pln(amount: int) -> str:
    s = f"{amount:,}".replace(",", " ")
    return f"{s} zł"


@dataclass
class Turn:
    speaker: str  # "agent" | "customer"
    text: str
    item: int | None = None  # which scorecard item this block carries (debug only)
    block: str = ""


@dataclass
class Plan:
    call_id: str
    seller: tuple
    started_at: datetime
    direction: str
    product: str
    cust_gender: str
    cust_first: str
    cust_last: str
    objections: list[str]
    status_asked: bool
    outcome: str
    levels: dict[int, int | str] = field(default_factory=dict)
    objection_levels: list[int] = field(default_factory=list)
    variants: dict[str, str] = field(default_factory=dict)  # block -> variant choice


class Generator:
    def __init__(self, seed: int = 2026, phrasebank: Path | None = None):
        self.rng = random.Random(seed)
        self.bank = json.loads((phrasebank or PHRASEBANK).read_text(encoding="utf-8"))

    # ---------------- planning ----------------

    def _level(self, seller: tuple, item: int) -> int:
        probs = seller[5].get(item, ARCHETYPES[seller[4]])
        return self.rng.choices([0, 1, 2], weights=probs)[0]

    def plan(self, n: int) -> list[Plan]:
        plans = []
        # spread calls over the week, 09:00-18:00
        for k in range(n):
            seller = SELLERS[k % len(SELLERS)] if k < len(SELLERS) else self.rng.choice(SELLERS)
            day = WEEK_START + timedelta(days=self.rng.randrange(5))
            started = datetime.combine(day, time(self.rng.randrange(9, 18), self.rng.randrange(0, 60, 1)))
            direction = "outbound" if self.rng.random() < 0.65 else "inbound"
            product = self.rng.choices(["oc", "oc_ac", "home"], weights=[0.35, 0.35, 0.30])[0]
            gender = self.rng.choice("mf")
            first = self.rng.choice(FIRST_M if gender == "m" else FIRST_F)
            last_pair = self.rng.choice(SURNAMES)
            last = last_pair[0] if gender == "m" else last_pair[1]
            n_obj = self.rng.choices([0, 1, 2], weights=[0.3, 0.45, 0.25])[0]
            objections = self.rng.sample(OBJECTION_TYPES, n_obj)
            p = Plan(
                call_id=f"C{k + 1:04d}", seller=seller, started_at=started, direction=direction,
                product=product, cust_gender=gender, cust_first=first, cust_last=last,
                objections=objections, status_asked=self.rng.random() < 0.3, outcome="",
            )
            lv: dict[int, int | str] = {}
            for item in range(1, 15):
                lv[item] = self._level(seller, item)
            if direction == "inbound":
                lv[3] = NA
            if lv[8] == 0:  # no price was said, so the customer cannot object to it
                objections = [o for o in objections if o not in PRICE_OBJECTIONS]
                p.objections = objections
            p.objection_levels = [self._level(seller, 10) for _ in objections]
            lv[10] = min(p.objection_levels) if objections else NA
            if not p.status_asked:
                lv[12] = NA
            # The level-2 risk block names an exclusion; that would make item 7 met too.
            if lv[5] == 2 and lv[7] != 2:
                lv[5] = 1
            # outcome depends on skill and on how objections went
            skill = SKILL[seller[4]]
            p_sold = 0.18 + 0.35 * skill - 0.12 * sum(1 for x in p.objection_levels if x == 0)
            p_lost = 0.30 - 0.2 * skill + 0.1 * len(objections)
            r = self.rng.random()
            p.outcome = "sold" if r < max(p_sold, 0.05) else ("lost" if r < max(p_sold, 0.05) + max(p_lost, 0.08) else "follow_up")
            if p.outcome != "sold":
                lv[13] = NA
            p.levels = lv
            plans.append(p)
        plans.sort(key=lambda x: x.started_at)
        for i, p in enumerate(plans):
            p.call_id = f"C{i + 1:04d}"
        return plans

    # ---------------- text ----------------

    def _slots(self, p: Plan) -> dict[str, str]:
        rng = self.rng
        f = FACTS[p.product]
        m = p.cust_gender == "m"
        agent_f = p.seller[2] == "f"
        need = rng.choice(f["needs"])
        current_options = f["current"]
        if "already_insured" in p.objections:  # keep the story consistent
            current_options = [x for x in current_options if x not in NOT_INSURED]
        risk = rng.choice(f["risks"])
        ex1, ex2 = rng.sample(f["exclusions"], 2)
        lo, hi = f["premium"]
        premium = rng.randrange(lo, hi, 10)
        n_inst = rng.choice([2, 4, 12])
        inst = -(-int(premium * (1.0 if n_inst == 2 else 1.04)) // n_inst)
        car = rng.choice(CARS)
        obj = car if p.product != "home" else rng.choice(HOMES)
        if p.product == "oc_ac":
            sum_ins = pln(rng.randrange(28, 110) * 1000)
        elif p.product == "home":
            sum_ins = pln(rng.randrange(150, 600, 10) * 1000)
        else:
            sum_ins = f["sum_insured"]
        start = (p.started_at.date() + timedelta(days=rng.randrange(5, 25)))
        cb_day = p.started_at.date() + timedelta(days=rng.randrange(1, 6))
        cb_time = rng.choice(["9:30", "10:00", "12:00", "15:30", "17:00", "18:00"])
        cb_text = ("jutro" if (cb_day - p.started_at.date()).days == 1 else WEEKDAYS_PL[cb_day.weekday()]) + f" o {cb_time}"
        channel = rng.choice(["e-mailem", "pocztą"])
        s = {
            "agent": p.seller[1],
            "agent_first": p.seller[1].split()[0],
            "company": COMPANY,
            "cust_last": p.cust_last,
            "Pan": "Pan" if m else "Pani", "pan": "pan" if m else "pani",
            "Pana": "Pana" if m else "Panią", "pana": "pana" if m else "panią",
            "pana_g": "pana" if m else "pani", "panu": "panu" if m else "pani",
            "a": "" if m else "a", "y": "y" if m else "a", "em": "em" if m else "am",
            "aem": "am" if agent_f else "em",
            "product": PRODUCTS[p.product],
            "object": obj,
            "object_short": ("dom" if obj.startswith("dom") else "mieszkanie") if p.product == "home" else "samochód",
            "premium": pln(premium),
            "instalment": f"{n_inst} raty po {pln(inst)}" if n_inst < 5 else f"{n_inst} rat po {pln(inst)}",
            "period": "12 miesięcy",
            "start_date": f"{start.day} {MONTHS_GEN[start.month - 1]}",
            "deductible": f["deductible"],
            "sum_insured": sum_ins,
            "need_1": need[0], "need_1_ref": need[1], "need_fit": need[2],
            "risk_1": risk[0], "risk_1_covered": risk[1],
            "exclusion_1": ex1, "exclusion_2": ex2,
            "fake_cover": rng.choice(f["fake_cover"]),
            "current_cover": rng.choice(current_options),
            "source": rng.choice(SOURCES),
            "callback": cb_text,
            "channel": channel,
            "competitor_price": pln(int(premium * rng.uniform(0.78, 0.9)) // 10 * 10),
        }
        # values that the CRM extraction should find if the slot is spoken
        p._facts = {  # type: ignore[attr-defined]
            "premium_pln": premium,
            "policy_start": start.isoformat(),
            "callback_at": f"{cb_day.isoformat()}T{int(cb_time.split(':')[0]):02d}:{cb_time.split(':')[1]}",
            "document_channel": "email" if channel == "e-mailem" else "post",
        }
        return s

    def _fill(self, text: str, slots: dict[str, str]) -> str:
        for _ in range(3):  # slot values may contain slots
            text = SLOT_RE.sub(lambda mo: slots[mo.group(1)], text)
        if "{" in text or "}" in text:
            raise ValueError(f"unfilled slot in: {text}")
        return text

    def _pick(self, p: Plan, block: str, variants: list, item: int | None) -> list[Turn]:
        if not variants:
            return []
        forbid = getattr(p, "_forbid", set()) if block != "price_terms" else set()
        allowed = [i for i, v in enumerate(variants)
                   if not any("{" + f + "}" in t["t"] for t in v for f in forbid)]
        if not allowed:
            raise ValueError(f"no variant of {block} without slots {forbid}")
        idx = self.rng.choice(allowed)
        p.variants[block] = f"{block}#{idx}"
        out = []
        for t in variants[idx]:
            out.append(Turn("agent" if t["s"] == "A" else "customer", t["t"], item, block))
        return out

    def _lv(self, level) -> str:
        return str(level)

    def render(self, p: Plan) -> tuple[list[Turn], dict]:
        b = self.bank
        slots = self._slots(p)
        lv = p.levels
        rng = self.rng
        seq: list[Turn] = []
        used_slots: set[str] = set()
        # Blocks must not leak another item's content: if the seller never gave
        # the price (item 8 = 0), no other block may say it; if only the price
        # was given (item 8 = 1), no other block may add the period or instalments.
        forbid = {0: {"premium", "instalment", "period"}, 1: {"instalment", "period"}}.get(lv[8], set())
        # Nobody may refer back to a need or a risk the customer never said.
        if lv[4] != 2:
            forbid.update({"need_1_ref", "need_fit"})
        if lv[5] == 0:
            forbid.add("risk_1")
        p._forbid = forbid  # type: ignore[attr-defined]
        if lv[6] == 2 and not any(
                not any("{" + f + "}" in t["t"] for t in v for f in forbid)
                for v in b["offer_fit"][p.product]["2"]):
            lv[6] = 1  # no honest way to link the offer to a stated need

        # 1 opening
        seq += self._pick(p, "opening", b["opening"][p.direction][self._lv(lv[1])], 1)
        # 2 recording notice (early variants)
        rec_variant = None
        if lv[2] == 2:
            rec_variant = "2"
        elif lv[2] == 1:
            rec_variant = rng.choice(["1_early_no_purpose", "1_late"])
        elif lv[2] == 0:
            rec_variant = rng.choice([None, "0_brushoff"])
        if rec_variant in ("2", "1_early_no_purpose"):
            seq += self._pick(p, "recording_notice", b["recording_notice"][rec_variant], 2)
        # 3 contact basis (outbound only)
        if p.direction == "outbound":
            key = {2: "2", 1: "1", 0: "0_dodge"}[lv[3]]
            if lv[3] == 0 and rng.random() < 0.5:
                pass  # simply not said
            else:
                seq += self._pick(p, "contact_basis", b["contact_basis"][key], 3)
        # brush-off happens when the customer asks about recording early on
        if rec_variant == "0_brushoff":
            seq += self._pick(p, "recording_notice", b["recording_notice"]["0_brushoff"], 2)
        # 4 needs analysis
        seq += self._pick(p, "needs_analysis", b["needs_analysis"][p.product][self._lv(lv[4])], 4)
        # 12 status question can come early
        status_block = []
        if p.status_asked:
            status_block = self._pick(p, "status_q", b["status_question"]["customer"], 12) + \
                self._pick(p, "status_a", b["status_question"]["answer"][self._lv(lv[12])], 12)
            if rng.random() < 0.4:
                seq += status_block
                status_block = []
        # 5 risks
        seq += self._pick(p, "risks_exclusions", b["risks_exclusions"][p.product][self._lv(lv[5])], 5)
        # 6 offer fit, 7 product info
        seq += self._pick(p, "offer_fit", b["offer_fit"][p.product][self._lv(lv[6])], 6)
        seq += self._pick(p, "product_info", b["product_info"][p.product][self._lv(lv[7])], 7)
        misleading = self._pick(p, "misleading", b["misleading"][self._lv(lv[9])], 9) if lv[9] != 2 else []
        if misleading and rng.random() < 0.5:
            seq += misleading
            misleading = []
        # objections: first may come before price
        obj_blocks = []
        for typ, olv in zip(p.objections, p.objection_levels):
            ob = b["objections"][typ]
            obj_blocks.append(self._pick(p, f"objection_{typ}", ob["customer"], 10) +
                              self._pick(p, f"handle_{typ}", ob["handle"][str(olv)], 10))
        if obj_blocks and p.objections[0] not in PRICE_OBJECTIONS and rng.random() < 0.4:
            seq += obj_blocks.pop(0)
        # 8 price
        key8 = {2: "2", 1: "1", 0: "0_dodge"}[lv[8]]
        seq += self._pick(p, "price_terms", b["price_terms"][key8], 8)
        for ob in obj_blocks:
            seq += ob
        seq += status_block
        seq += misleading
        # 11 documents (before the decision)
        doc_variant = None
        if lv[11] == 2:
            doc_variant = "2"
        elif lv[11] == 1:
            doc_variant = "1_after_contract" if (p.outcome == "sold" and rng.random() < 0.6) else "1_no_medium"
        if doc_variant in ("2", "1_no_medium"):
            seq += self._pick(p, "documents", b["documents"][doc_variant], 11)
        # personal data (only when the policy is set up) -> PII for the masker tests
        pii = []
        if p.outcome == "sold":
            pii_block, pii = self._pii_block(p)
            seq += pii_block
            seq += self._pick(p, "consent", b["consent"][self._lv(lv[13])], 13)
        if doc_variant == "1_after_contract":
            seq += self._pick(p, "documents", b["documents"]["1_after_contract"], 11)
        if rec_variant == "1_late":
            seq += self._pick(p, "recording_notice", b["recording_notice"]["1_late"], 2)
        # 14 closing
        seq += self._pick(p, "closing", b["closing"][p.outcome][self._lv(lv[14])], 14)

        # light realism: short acknowledgements after some long seller turns
        out: list[Turn] = []
        for t in seq:
            out.append(t)
            if t.speaker == "agent" and len(t.text.split()) > 28 and rng.random() < 0.35:
                out += self._pick(p, "filler", b["fillers"]["customer_ack"], None)
        if rng.random() < 0.15:
            pos = rng.randrange(2, max(3, len(out) // 2))
            out[pos:pos] = self._pick(p, "smalltalk", b["fillers"]["customer_smalltalk"], None)

        # fill slots, remember which ones were actually spoken
        filled = []
        for t in out:
            used_slots.update(SLOT_RE.findall(t.text))
            filled.append(Turn(t.speaker, self._fill(t.text, slots), t.item, t.block))
        # slot values may themselves contain slots, e.g. {source}
        facts = p._facts  # type: ignore[attr-defined]
        crm = {
            "product": p.product,
            "outcome": p.outcome,
            "premium_pln": facts["premium_pln"] if "premium" in used_slots else None,
            "policy_start": facts["policy_start"] if "start_date" in used_slots else None,
            "callback_at": facts["callback_at"] if "callback" in used_slots else None,
            "document_channel": facts["document_channel"] if "channel" in used_slots else None,
        }
        return filled, {"crm": crm, "pii": pii}

    def _pii_block(self, p: Plan) -> tuple[list[Turn], list[str]]:
        """Personal data the seller collects. Values are deliberately not real:
        PESEL with a wrong check digit, e-mail on example.com (reserved domain),
        phone numbers in the unassigned 999 range."""
        rng = self.rng
        pesel = self._fake_pesel()
        local = (p.cust_first[0] + "." + p.cust_last).lower()
        local = local.translate(str.maketrans("ąćęłńóśźż", "acelnoszz"))
        email = f"{local}{rng.randrange(10, 99)}@example.com"
        phone = f"999 {rng.randrange(100, 999)} {rng.randrange(100, 999)}"
        turns = [
            Turn("agent", "Do wniosku potrzebuję jeszcze kilku danych. Poproszę numer PESEL."),
            Turn("customer", f"{pesel}."),
        ]
        pii = [pesel]
        if rng.random() < 0.7:
            turns += [Turn("agent", "Dziękuję. A adres e-mail do korespondencji?"),
                      Turn("customer", f"{email}")]
            pii.append(email)
        if rng.random() < 0.5:
            turns += [Turn("customer", f"I proszę zapisać drugi numer telefonu, gdyby mnie nie było: {phone}."),
                      Turn("agent", "Zapisane, dziękuję.")]
            pii.append(phone)
        if p.product != "home" and rng.random() < 0.6:
            plate = f"DW {rng.randrange(1000, 9999)}{rng.choice('KLMNPRSTW')}"
            turns += [Turn("agent", "I numer rejestracyjny auta?"), Turn("customer", f"{plate}.")]
            pii.append(plate)
        return turns, pii

    def _fake_pesel(self) -> str:
        rng = self.rng
        digits = [rng.randrange(10) for _ in range(10)]
        w = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]
        good = (10 - sum(a * b for a, b in zip(digits, w)) % 10) % 10
        bad = (good + rng.randrange(1, 10)) % 10  # never a valid PESEL
        return "".join(map(str, digits)) + str(bad)


def timeline(turns: list[Turn], rng: random.Random) -> list[dict]:
    """Give each turn a start/end time: ~2.4 words per second plus pauses."""
    t = 0.0
    out = []
    for i, turn in enumerate(turns):
        words = max(1, len(turn.text.split()))
        dur = words / rng.uniform(2.1, 2.7) + 0.3
        t += rng.uniform(0.2, 0.9)
        out.append({
            "i": i,
            "speaker": turn.speaker,
            "start": round(t, 1),
            "end": round(t + dur, 1),
            "text": turn.text,
        })
        t += dur
    return out


def generate(n: int = 180, seed: int = 2026, phrasebank: Path | None = None) -> tuple[list[dict], list[dict]]:
    gen = Generator(seed=seed, phrasebank=phrasebank)
    calls, truths = [], []
    for p in gen.plan(n):
        turns, extra = gen.render(p)
        tl = timeline(turns, gen.rng)
        seller = p.seller
        calls.append({
            "call_id": p.call_id,
            "started_at": p.started_at.isoformat() + TZ,
            "direction": p.direction,
            "seller": {"id": seller[0], "name": seller[1], "team": seller[3]},
            "customer": {"name": f"{p.cust_first} {p.cust_last}", "deal_id": f"D-{p.call_id[1:]}"},
            "product_hint": PRODUCT_LABEL[p.product] if p.direction == "outbound" else None,
            "duration_s": tl[-1]["end"] if tl else 0,
            "turns": tl,
        })
        truths.append({
            "call_id": p.call_id,
            "levels": {str(k): v for k, v in p.levels.items()},
            "objections": sorted(p.objections),
            "objection_levels": dict(zip(p.objections, p.objection_levels)),
            "crm": extra["crm"],
            "pii": extra["pii"],
            "seller_archetype": seller[4],
            "blocks": p.variants,
        })
    return calls, truths


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]
