"""Tests for centralised validators."""
import pytest
from models.validators import (
    validate_rating,
    validate_release_year,
    validate_positive_int,
    validate_non_empty_string,
    validate_comment,
)
from models.enums import RATING_MIN, RATING_MAX, YEAR_MIN, YEAR_MAX


class TestValidateRating:
    def test_valid_boundaries(self):
        assert validate_rating(RATING_MIN) == RATING_MIN
        assert validate_rating(RATING_MAX) == RATING_MAX

    def test_valid_middle(self):
        assert validate_rating(5.0) == 5.0

    def test_string_number(self):
        assert validate_rating("7.5") == 7.5

    def test_too_low(self):
        with pytest.raises(ValueError, match="Rating must be between"):
            validate_rating(-0.1)

    def test_too_high(self):
        with pytest.raises(ValueError, match="Rating must be between"):
            validate_rating(10.1)

    def test_non_numeric(self):
        with pytest.raises(ValueError, match="Rating must be a number"):
            validate_rating("abc")

    def test_none(self):
        with pytest.raises(ValueError, match="Rating must be a number"):
            validate_rating(None)


class TestValidateReleaseYear:
    def test_none_allowed(self):
        assert validate_release_year(None) is None

    def test_valid_boundaries(self):
        assert validate_release_year(YEAR_MIN) == YEAR_MIN
        assert validate_release_year(YEAR_MAX) == YEAR_MAX

    def test_too_low(self):
        with pytest.raises(ValueError, match="release_year must be"):
            validate_release_year(YEAR_MIN - 1)

    def test_too_high(self):
        with pytest.raises(ValueError, match="release_year must be"):
            validate_release_year(YEAR_MAX + 1)

    def test_non_numeric(self):
        with pytest.raises(ValueError, match="release_year must be an integer"):
            validate_release_year("abc")


class TestValidatePositiveInt:
    def test_valid(self):
        assert validate_positive_int(1) == 1
        assert validate_positive_int(100) == 100

    def test_string_number(self):
        assert validate_positive_int("42") == 42

    def test_zero(self):
        with pytest.raises(ValueError, match="must be a positive integer"):
            validate_positive_int(0)

    def test_negative(self):
        with pytest.raises(ValueError, match="must be a positive integer"):
            validate_positive_int(-5)

    def test_non_numeric(self):
        with pytest.raises(ValueError, match="must be a positive integer"):
            validate_positive_int("abc")


class TestValidateNonEmptyString:
    def test_valid(self):
        assert validate_non_empty_string("hello", "field") == "hello"

    def test_strips_whitespace(self):
        assert validate_non_empty_string("  hello  ", "field") == "hello"

    def test_empty(self):
        with pytest.raises(ValueError, match="must be a non-empty string"):
            validate_non_empty_string("", "field")

    def test_whitespace_only(self):
        with pytest.raises(ValueError, match="must be a non-empty string"):
            validate_non_empty_string("   ", "field")

    def test_max_length(self):
        result = validate_non_empty_string("abcdef", "field", max_length=3)
        assert result == "abc"

    def test_non_string(self):
        with pytest.raises(ValueError, match="must be a non-empty string"):
            validate_non_empty_string(123, "field")


class TestValidateComment:
    def test_none_returns_empty(self):
        assert validate_comment(None) == ""

    def test_normal(self):
        assert validate_comment("Great movie!") == "Great movie!"

    def test_strips(self):
        assert validate_comment("  hello  ") == "hello"

    def test_truncates_at_500(self):
        long_comment = "x" * 600
        assert len(validate_comment(long_comment)) == 500

    def test_non_string_raises(self):
        with pytest.raises(ValueError, match="Comment must be a string"):
            validate_comment(123)
