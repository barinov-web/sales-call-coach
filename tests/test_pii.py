from scc.pii import mask, mask_call


def test_masks_common_polish_personal_data():
    text = ("PESEL 85010212345, telefon 999 123 456, mail j.kowalska27@example.com, "
            "konto PL60 1090 1014 0000 0712 1981 2874, kod 50-123, auto DW 4821K.")
    out, found = mask(text, ["Anna Kowalska"])
    for raw in ["85010212345", "999 123 456", "j.kowalska27@example.com", "50-123", "DW 4821K", "1090 1014"]:
        assert raw not in out
    assert {"PESEL", "PHONE", "EMAIL", "IBAN", "POSTCODE", "PLATE"} <= {k for k, _ in found}


def test_masks_customer_name_in_polish_cases():
    out, _ = mask("Rozmawiam z panią Kowalską, pani Kowalskiej wyślę ofertę.", ["Anna Kowalska"])
    assert "Kowalsk" not in out


def test_money_is_not_mistaken_for_a_phone_number():
    out, _ = mask("Składka 1 240 zł, suma 250 000 zł, 4 raty po 316 zł.")
    assert out == "Składka 1 240 zł, suma 250 000 zł, 4 raty po 316 zł."


def test_generated_pii_is_always_masked(dataset):
    calls, truths = dataset
    for c in calls:
        masked, _ = mask_call(c)
        text = " ".join(t["text"] for t in masked["turns"])
        for value in truths[c["call_id"]]["pii"]:
            assert value not in text


def test_spoken_forms_from_speech_to_text():
    # what Whisper wrote for planted values in the voiced calls
    heard = ["81 775 882 252", "55 miliardów 242 miliony 66 tysięcy 709", "a.jablonska80.com",
             "B. Wieczorek45.com", "DW9773P", "999 649 791"]
    for h in heard:
        masked, found = mask(h)
        assert not any(ch.isdigit() for ch in masked) and found, (h, masked)


def test_spoken_rules_leave_prices_and_dates():
    text = "Składka to 2 140 zł za 12 miesięcy, w 4 ratach po 547 zł, ochrona od 14 grudnia 2026, auto z 2016 roku."
    assert mask(text)[0] == text


def test_spoken_iban_and_websites():
    assert mask("Konto 12 3456 7890 1234 5678 9012 3456")[0] == "Konto [IBAN]"
    for site in ("Szczegóły są na stronie kalinowa.pl.", "na www.kalinowa.pl"):
        assert mask(site)[0] == site
