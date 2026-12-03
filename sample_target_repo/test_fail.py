# COMUN - test failure

def test_intentional_failure():
    expected = 90
    actual = 100
    assert actual == expected, f"Expected {expected}, got {actual}"
