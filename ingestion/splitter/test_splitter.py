import pytest
from splitter.splitter import is_header

# --- should match ---


@pytest.mark.parametrize(
    "line, expected",
    [
        # numbered sections
        ("1 Introduction", "1 Introduction"),
        ("3 Systematic uncertainties", "3 Systematic uncertainties"),
        ("10 Results", "10 Results"),
        # subsections
        ("4.1 Sample Composition", "4.1 Sample Composition"),
        ("3.2 Background Estimation", "3.2 Background Estimation"),
        # unnumbered specials
        ("Abstract", "Abstract"),
        ("References", "References"),
        ("Acknowledgements", "Acknowledgements"),
        # appendix-style (single letter + title)
        ("A PDF Shape Parameters", "PDF Shape Parameters"),
        ("B Additional Information", "Additional Information"),
        # leading/trailing whitespace is fine
        ("  2 Event Selection  ", "2 Event Selection"),
    ],
)
def test_valid_headers(line, expected):
    assert is_header(line) == expected


# --- should NOT match ---


@pytest.mark.parametrize(
    "line",
    [
        # ordinary body text
        "The trigger efficiency is high because there are two leptons.",
        "We present results for the muon charge asymmetry.",
        # running headers that end in a page number
        "5.1 Fit Validation 7",
        "3 Event Selection 12",
        # sentence fragments starting with a number (GeV labels, etc.)
        "3 GeV. The trigger efficiency is quite high",
        "10 GeV/c and muons with pT > 5 GeV/c are considered",
        "14 TeV [4]. The PYTHIA event generation is based on leading order",
        # axis / histogram bin labels (section number starts with 0)
        "0.35 QCD (PYTHIA)",
        "0.5 Z+jets from double parton scattering",
        # large numbers (histogram y-axis counts, not section numbers)
        "180 BB Bkg",
        "300 CMS Preliminary",
        "1000 CMS Preliminary",
        # physics operator characters in title
        "3 Event Selection and Results for GeV/c",
        "5 Sensitivity to ET < 100 GeV",
        # formula / equation lines
        "E 1 cos phi 1",  # comma-free version is fine to allow; comma version must be blocked
        # comma in title
        "3 Results for mH = 120, 130 GeV",
        # ALL-CAPS table cell
        "NTOTAL NTOTAL",
        # very short appendix match (p_T axis label extracted as "P T")
        "P T",
        # empty / whitespace only
        "",
        "   ",
    ],
)
def test_invalid_headers(line):
    assert is_header(line) is None
