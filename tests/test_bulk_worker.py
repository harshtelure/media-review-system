"""Tests for bulk review worker (CSV row validation with per-row user_id)."""
import pytest
from workers.bulk_review_worker import _validate_row

ROW = lambda **kw: {"user_id": "1", "media_id": "1", "rating": "5.0", "comment": "Good", **kw}


class TestValidateRow:
    def test_valid(self):
        user_id, media_id, rating, comment = _validate_row(ROW())
        assert user_id == 1
        assert media_id == 1
        assert rating == 5.0
        assert comment == "Good"

    def test_rating_boundary_low(self):
        _, _, rating, _ = _validate_row(ROW(rating="0"))
        assert rating == 0.0

    def test_rating_boundary_high(self):
        _, _, rating, _ = _validate_row(ROW(rating="10"))
        assert rating == 10.0

    def test_rating_too_high(self):
        with pytest.raises(ValueError, match="Rating must be"):
            _validate_row(ROW(rating="10.1"))

    def test_rating_too_low(self):
        with pytest.raises(ValueError, match="Rating must be"):
            _validate_row(ROW(rating="-1"))

    def test_invalid_media_id(self):
        with pytest.raises(ValueError, match="media_id must be a positive integer"):
            _validate_row(ROW(media_id="0"))

    def test_non_numeric_media_id(self):
        with pytest.raises(ValueError, match="media_id must be a positive integer"):
            _validate_row(ROW(media_id="abc"))

    def test_invalid_user_id(self):
        with pytest.raises(ValueError, match="user_id must be a positive integer"):
            _validate_row(ROW(user_id="0"))

    def test_non_numeric_user_id(self):
        with pytest.raises(ValueError, match="user_id must be a positive integer"):
            _validate_row(ROW(user_id="abc"))

    def test_comment_truncation(self):
        long_comment = "x" * 600
        _, _, _, comment = _validate_row(ROW(comment=long_comment))
        assert len(comment) <= 500

    def test_missing_comment(self):
        row = {"user_id": "1", "media_id": "1", "rating": "5"}
        _, _, _, comment = _validate_row(row)
        assert comment == ""
