from scc.pii import mask, mask_call


def test_masks_common_polish_personal_data():
    text = ("PESEL 85010212345, telefon 999 123 456, mail j.kowalska27@example.com, "
            "konto PL61 1090 1014 0000 0712 1981 2874, kod 50-123, auto DW 4821K.")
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
