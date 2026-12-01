from scc.evals import weighted_kappa


def test_kappa_perfect_and_chance():
    assert weighted_kappa([0, 1, 2, 2], [0, 1, 2, 2]) == 1.0
    # always predicting the same class gives no information
    assert weighted_kappa([0, 1, 2, 2, 1, 0], [2, 2, 2, 2, 2, 2]) == 0.0


def test_kappa_quadratic_known_value():
    # checked by hand: num = 0.25, expected = 2.25, kappa = 1 - 0.25/2.25
    k = weighted_kappa([0, 0, 1, 1, 2, 2], [0, 0, 1, 2, 2, 2])
    assert round(k, 3) == 0.889
