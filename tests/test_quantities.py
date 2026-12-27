import pytest

from submittal_review.quantities import compare


@pytest.mark.parametrize(
    ("required", "rule", "submitted", "expected"),
    [
        ("0.09 cfm/ft2", "max", "0.14 cfm/sf", False),
        ("0.09 cfm per sq. ft.", "max", "0.05 cfm/sf", True),
        ("20.7 MPa", "min", "3000 psi", True),  # the same strength, rounded
        ("4000 psi", "min", "3,000 psi", False),
        ("1/2 inch", "equal", "12.7 mm", True),
        ('5/8"', "min", '1/2"', False),
        ("1-1/2 inches", "equal", "1.5 in.", True),
        ("60 mil", "equal", "0.060 inch", True),
        ("0.70", "min", "0.75", True),
        ("0.70 NRC", "min", "NRC 0.55", False),
        ("35", "min", "CAC 38", True),
        ("50,000 hours", "min", "60000 hrs", True),
        ("120 degF", "max", "49 degC", True),
        ("4000 K", "equal", "5000K", False),
        ("5 years", "min", "12 months", False),
        ("85%", "min", "85 percent", True),
        ("160 psi", "min", "160 psig", True),
        ("1.28 gpf", "max", "4.8 lpf", True),
        ("3000 to 4000 psi", "range", "3500 psi", True),
        ("3000 to 4000 psi", "range", "4500 psi", False),
        ("25", "max", "10", True),
        ("5:1", "min", "4:1", False),
        ("5 to 1", "min", "10:1", True),
        ("20 gauge", "min", "18 ga", True),  # a lower gauge number is thicker metal
        ("20 gauge", "min", "22 gauge", False),
        ("18 gauge", "equal", "18 ga.", True),
    ],
)
def test_code_can_settle_it(required, rule, submitted, expected):
    assert compare(required, rule, submitted) is expected


@pytest.mark.parametrize(
    ("required", "rule", "submitted"),
    [
        ("5 cfm", "max", "0.14 cfm/sf"),  # a flow is not a flow per area
        ("60 psf", "min", "60"),  # one side has a unit and the other does not
        ("3500 psi", "min", "3000 to 4000 psi"),  # part of the range passes and part fails
        ("Class A", "equal", "Class A"),
        ("stainless steel", "equal", "aluminum"),
        ("0.70", "min", ""),
        ("2 x 4 ft", "equal", "2 x 2 ft"),  # more than one number and no rule for them
        ("10 widgets", "min", "12 widgets"),
        ("4000 psi at 28 days", "min", "3000 psi at 7 days"),
        ("-40 degF", "max", "40 degF"),  # a minus is easy to lose, so code leaves it to the readers
        ("40 degF", "min", "\u221240 degF"),
        ("-20 to 40 degF", "range", "30 degF"),
        ("5 psi", "min", "<5 psi"),  # a bound is not a value
        ("5 psi", "min", "\u2264 5 psi"),
        ("0.5 inch", "equal", "\u00b10.5 inch"),
    ],
)
def test_code_does_not_guess(required, rule, submitted):
    assert compare(required, rule, submitted) is None


def test_a_whole_range_on_one_side_of_the_limit_is_settled():
    assert compare("2500 psi", "min", "3000 to 4000 psi") is True
    assert compare("5000 psi", "min", "3000 to 4000 psi") is False


def test_pressure_per_square_inch_and_per_square_foot_are_converted():
    assert compare("60 psf", "min", "1 psi") is True  # 144 psf
    assert compare("60 psi", "min", "60 psf") is False
