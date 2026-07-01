import pytest
from splitter.filter_sections import filter_sections

BODY = "A" * 100  # a body long enough to pass the length check


# --- sections that should be kept ---


@pytest.mark.parametrize(
    "title",
    [
        "1 Introduction",
        "3 Event Selection",
        "4.1 Sample Composition",
        "Abstract",
        "PREAMBLE",
        "High Statistics Maps of Stopping Locations",
    ],
)
def test_keeps_normal_sections(title):
    assert filter_sections(title, BODY) is True


# --- skip-listed section names ---


@pytest.mark.parametrize(
    "title",
    [
        "References",
        "Acknowledgements",
        "Acknowledgments",
        "Bibliography",
        # case-insensitive
        "references",
        "ACKNOWLEDGEMENTS",
        # with a leading section number
        "9 References",
        "12 Acknowledgements",
        "3.1 Bibliography",
    ],
)
def test_skips_boilerplate_sections(title):
    assert filter_sections(title, BODY) is False


# --- near-empty fragments ---


@pytest.mark.parametrize(
    "body",
    [
        "",
        "Too short.",
        "A" * 49,
    ],
)
def test_skips_short_bodies(body):
    assert filter_sections("1 Introduction", body) is False


def test_keeps_body_at_threshold():
    assert filter_sections("1 Introduction", "A" * 50) is True
