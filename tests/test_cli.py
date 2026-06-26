"""Integration tests for the CLI entry point (media_review.py)."""
import subprocess
import sys
import pytest


def _run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "media_review.py", *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


class TestCLIHelp:
    def test_no_args_shows_help(self):
        result = _run_cli()
        assert result.returncode == 0
        assert "Media Review System" in result.stdout or "usage" in result.stdout.lower()

    def test_help_flag(self):
        result = _run_cli("--help")
        assert result.returncode == 0
        assert "--list" in result.stdout
        assert "--search" in result.stdout
        assert "--review" in result.stdout


class TestCLIList:
    def test_list_runs_without_error(self):
        result = _run_cli("--list")
        assert result.returncode == 0

    def test_list_with_type_filter(self):
        result = _run_cli("--list", "--type", "song")
        assert result.returncode == 0


class TestCLISearch:
    def test_search_runs(self):
        result = _run_cli("--search", "nonexistent_title_xyz")
        assert result.returncode == 0


class TestCLIErrors:
    def test_review_without_user_id_fails(self):
        result = _run_cli("--review", "1", "5.0", "test")
        assert result.returncode != 0

    def test_recommend_without_user_id_fails(self):
        result = _run_cli("--recommend")
        assert result.returncode != 0

    def test_notification_without_user_id_fails(self):
        """--notification (user scope) requires --user-id."""
        result = _run_cli("--notification")
        assert result.returncode != 0
