from modules._template.logic import example_calculation


def test_example_calculation():
    assert example_calculation(2.0) == 4.0
