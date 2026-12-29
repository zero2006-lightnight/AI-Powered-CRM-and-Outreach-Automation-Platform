"""Offline unit tests for the BE-79 Remotive scraper."""

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from automation.scrapers.base import BaseScraper
from automation.scrapers.registry import (
    _SCRAPER_CLASS_MAP,
    is_source_approved,
    register_scraper,
)
from automation.scrapers.sources.remotive import RemotiveScraper


FIXTURE = Path(__file__).parent / "fixtures" / "remotive_sample.html"


@pytest.fixture()
def scraper():
    return RemotiveScraper()


@pytest.fixture()
def sample_html():
    return FIXTURE.read_text(encoding="utf-8")


def test_successful_job_extraction(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert len(jobs) == 3
    assert all(set(job) == {
        "organization_name",
        "title",
        "description",
        "experience_min",
        "experience_max",
        "salary_text",
        "location",
        "source_url",
        "source_name",
    } for job in jobs)


def test_organization_name(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert jobs[0]["organization_name"] == "Northstar Labs"
    assert jobs[1]["organization_name"] == "BrightHelp"


def test_job_title(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert jobs[0]["title"] == "Python Developer"
    assert jobs[1]["title"] == "Support Specialist"


def test_job_description(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert "maintainable Python APIs" in jobs[0]["description"]
    assert "resolve product questions" in jobs[1]["description"]


def test_experience_minimum_and_maximum(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert jobs[0]["experience_min"] == 2
    assert jobs[0]["experience_max"] == 4


def test_missing_optional_fields(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    support = jobs[1]
    ui_designer = jobs[2]
    assert support["salary_text"] is None
    assert support["experience_min"] is None
    assert ui_designer["description"] is None
    assert ui_designer["salary_text"] is None


def test_salary_information(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert jobs[0]["salary_text"] == "$70k - $95k / year"


def test_remote_location(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert all(job["location"] == "Remote" for job in jobs)


def test_source_url_is_absolute(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert jobs[0]["source_url"] == (
        "https://remotive.com/remote-jobs/software-development/"
        "python-developer-1001"
    )
    assert jobs[1]["source_url"].startswith("https://remotive.com/")


def test_source_name(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert all(job["source_name"] == "remotive" for job in jobs)


def test_malformed_html_is_handled(scraper):
    html = (
        "<article class='job-listing'><h2>"
        "<a href='/remote-jobs/engineering/qa-engineer-2001'>"
        "QA Engineer • Example Co<p>3-5 years experience"
    )
    jobs = scraper.parse(html)
    assert len(jobs) == 1
    assert jobs[0]["title"] == "QA Engineer"
    assert jobs[0]["organization_name"] == "Example Co"


def test_empty_html_returns_empty_list(scraper):
    assert scraper.parse("") == []
    assert scraper.parse("   \n ") == []


def test_duplicate_source_url_is_removed(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    urls = [job["source_url"] for job in jobs]
    assert len(urls) == len(set(urls))


def test_multiple_job_listings(scraper, sample_html):
    jobs = scraper.parse(sample_html)
    assert len(jobs) == 3


def test_scraper_subclasses_base_scraper():
    assert issubclass(RemotiveScraper, BaseScraper)


def test_registry_registration():
    assert is_source_approved("remotive")
    assert _SCRAPER_CLASS_MAP["remotive"] is RemotiveScraper


def test_register_scraper_rejects_non_scraper_class():
    with pytest.raises(TypeError, match="subclass of BaseScraper"):
        register_scraper("remotive", MagicMock())
