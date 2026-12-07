from decimal import Decimal

import pytest

from app.money import format_budget, format_money, format_price, per_million, usd


@pytest.mark.parametrize("value, text", [
    ("19.3", "$19.30"), ("0", "$0.00"), ("0.0012", "$0.0012"), ("0.000001", "$0.000001"),
    ("-0.19", "-$0.19"), ("1234.5", "$1234.50"), ("0.01", "$0.01"),
])
def test_money(value, text):
    assert format_money(usd(value)) == text


@pytest.mark.parametrize("value, text", [
    ("0.00000054", "$0.00000054"), ("0.000000536", "$0.00000054"), ("0.00001634", "$0.000016"),
    ("0.0000000042", "$0.0000000042"),
])
def test_money_below_a_hundredth_of_a_cent_keeps_two_significant_digits(value, text):
    # A smoke call on a small model records about $0.0000005: six fixed places showed it as $0.000000.
    assert format_money(usd(value)) == text


def test_money_none_is_a_dash():
    assert format_money(None) == "-"


@pytest.mark.parametrize("value, text", [("6", "$6"), ("2.5", "$2.50"), ("0", "$0"), ("0.1", "$0.10")])
def test_budget_format(value, text):
    assert format_budget(usd(value)) == text


def test_usd_takes_text_int_and_decimal():
    assert usd("0.0000000042") == Decimal("0.0000000042")
    assert usd(10) == Decimal(10)
    assert usd(Decimal("1.5")) == Decimal("1.5")


def test_usd_refuses_float():
    with pytest.raises(TypeError):
        usd(0.1)


def test_usd_refuses_bad_text():
    with pytest.raises(ValueError):
        usd("abc")


def test_per_million():
    assert per_million(usd("0.00000014")) == Decimal("0.14")
    assert per_million(usd("0.0000000042")) == Decimal("0.0042")


@pytest.mark.parametrize("per_token, text", [
    ("0.00000014", "$0.14"), ("0.00001425", "$14.25"), ("0.0000000042", "$0.0042"), ("0.000000285", "$0.285"),
    ("0.000002", "$2.00"), ("0.0000000185", "$0.0185"),
])
def test_price_per_million_as_the_mockups(per_token, text):
    assert format_price(usd(per_token)) == text
