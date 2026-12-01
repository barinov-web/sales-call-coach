# Phrase bank spec (`phrasebank.pl.json`)

The synthetic call generator builds each call from a **plan** (which product, which
objections, what level each scorecard item should get) and then picks Polish text
for every block from this phrase bank. Because the level of every block is chosen
first, every generated call has a known correct answer ("ground truth") for all 14
scorecard items. See `config/scorecard.json` for what each level means.

## Speakers and turns

A *variant* is a list of turns. A turn is `{"s": "A", "t": "..."}` where `s` is
`A` (agent / seller) or `C` (customer).

## Slots (filled by the generator)

Text may contain these slots. Anything else in `{}` is an error.

| Slot | Example (male / female customer) | Use |
|---|---|---|
| `{agent}` | Marta Zielińska | seller full name |
| `{agent_first}` | Marta | seller first name |
| `{company}` | Kalinowa Ubezpieczenia | company |
| `{cust_last}` | Nowak | customer surname |
| `{Pan}` / `{pan}` | Pan / Pani, pan / pani | nominative address ("Czy {pan} ma...") |
| `{Pana}` / `{pana}` | Pana / Panią — pana / panią | accusative ("Czy mogę {pana} zapytać") |
| `{pana_g}` | pana / pani | genitive ("dla {pana_g}", "u {pana_g}") |
| `{panu}` | panu / pani | dative ("Wyślę {panu}") |
| `{a}` | "" / "a" | 3rd-person past tense ending about the customer: "wspomniał{a}", "chciał{a}by" |
| `{y}` | y / a | adjective ending about the customer: "zainteresowan{y}" |
| `{em}` | em / am | customer speaking about self in past: "miał{em}", "jeździł{em}" |
| `{aem}` | em / am | seller speaking about self in past: "dzwonił{aem}" |
| `{product}` | ubezpieczenie OC / pakiet OC z AC / ubezpieczenie mieszkania | product name |
| `{object}` | Skoda Octavia z 2019 roku / mieszkanie 54 m² na Krzykach | insured object, long form |
| `{object_short}` | samochód / mieszkanie | short form |
| `{premium}` | 1 240 zł | yearly premium |
| `{instalment}` | 4 raty po 316 zł | instalment option |
| `{period}` | 12 miesięcy | policy period |
| `{start_date}` | 15 grudnia | cover start |
| `{deductible}` | 500 zł | own share / udział własny |
| `{sum_insured}` | 250 000 zł | sum insured (home) / car value (AC) |
| `{need_1}` | codziennie dojeżdżam do pracy / często wyjeżdżam na weekendy | customer's main need, said BY THE CUSTOMER in 1st person |
| `{need_1_ref}` | dojeżdża {pan} codziennie do pracy | the same need, said BACK by the seller |
| `{need_fit}` | AC obejmuje kradzież i szkody parkingowe, czyli to, co grozi autu pod blokiem | why the product answers that need |
| `{risk_1}` | kradzież auta spod bloku / zalanie przez sąsiada | risk the customer cares about |
| `{risk_1_covered}` | kradzież jest objęta ochroną w AC | seller's correct statement on that risk |
| `{exclusion_1}` | szkody spowodowane pod wpływem alkoholu | a real exclusion of the product |
| `{exclusion_2}` | kradzież, gdy kluczyki zostały w aucie | second exclusion |
| `{fake_cover}` | szyby i opony są w cenie bez dopłat | cover the product does NOT give (used only for item 9 level 0) |
| `{current_cover}` | mam OC w innej firmie, kończy się w grudniu | customer's current cover, 1st person |
| `{source}` | wypełnił{a} {pan} kalkulator OC na naszej stronie i zgodził{a} się na kontakt | basis for the outbound call |
| `{callback}` | w czwartek o 17:00 | agreed callback time |
| `{channel}` | e-mailem / pocztą | document channel the customer picks |
| `{competitor_price}` | 1 050 zł | competitor price the customer mentions |

Gender agreement matters: always use `{a}`, `{y}`, `{em}` for words that change
with the customer's gender, and the `{Pan}` family for address. Seller's own past
tense uses `{aem}`.

## Top-level structure

```json
{
  "opening":            {"outbound": {...levels...}, "inbound": {...levels...}},
  "recording_notice":   {"2": [...], "1_early_no_purpose": [...], "1_late": [...], "0_brushoff": [...]},
  "contact_basis":      {"2": [...], "1": [...], "0_dodge": [...]},
  "needs_analysis":     {"oc": {...}, "oc_ac": {...}, "home": {...}},
  "risks_exclusions":   {"oc": {...}, "oc_ac": {...}, "home": {...}},
  "offer_fit":          {"oc": {...}, "oc_ac": {...}, "home": {...}},
  "product_info":       {"oc": {...}, "oc_ac": {...}, "home": {...}},
  "price_terms":        {"2": [...], "1": [...], "0_dodge": [...]},
  "misleading":         {"1": [...], "0": [...]},
  "objections":         {"<type>": {"customer": [...], "handle": {"2": [...], "1": [...], "0": [...]}}},
  "status_question":    {"customer": [...], "answer": {"2": [...], "1": [...], "0": [...]}},
  "documents":          {"2": [...], "1_after_contract": [...], "1_no_medium": [...]},
  "consent":            {"2": [...], "1": [...], "0": [...]},
  "closing":            {"sold": {...levels...}, "follow_up": {...levels...}, "lost": {...levels...}},
  "fillers":            {"customer_ack": [...], "agent_ack": [...], "customer_smalltalk": [...]}
}
```

`{...levels...}` means `{"2": [variants], "1": [variants], "0": [variants]}`.
Level `0` lists may be empty when "not met" simply means the block is left out.

Objection types: `price`, `think_about_it`, `competitor_cheaper`, `already_insured`,
`no_phone_sales`, `dont_need_it`.

## Rules for writers

1. Natural spoken Polish of a phone sales call: short sentences, some "no", "dobrze",
   "mhm", "rozumiem"; no written-style bureaucratic language unless it is the point.
2. A variant of level X must satisfy level X of the scorecard and nothing better:
   a level-1 variant must not accidentally contain the missing part.
3. Each block must only carry its own item. Example: a `product_info` variant must not
   mention the recording, documents or the price.
4. Make the not-met and partly-met variants realistic and sometimes tricky, the way
   real weak sellers talk, e.g. the word "nagrywana" can appear in a level-0 brush-off,
   "dokumenty" can appear in a level-1 "after the contract" variant, and confirming
   "czyli chodzi o OC, tak?" is level 1 of the needs analysis, not 2.
5. At least: 5 variants for each level-2 list, 4 for each level-1 list, 3 for each
   non-empty level-0 list, 5 customer lines per objection type.
6. No real company names (no PZU, Warta, etc.); competitors are "inna firma",
   "w poprzednim towarzystwie", "w porównywarce".
7. No real people, phone numbers, PESEL, addresses with house numbers or e-mails;
   the PII masker is tested separately.
