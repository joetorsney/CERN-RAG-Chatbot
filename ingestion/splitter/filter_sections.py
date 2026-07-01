SKIP_SECTIONS = {"references", "acknowledgements", "acknowledgments", "bibliography"}

def filter_sections(title, body):
    name = title.lower().lstrip("0123456789. ").strip()
    if name in SKIP_SECTIONS:
        return False
    if len(body) < 50:          # near-empty fragments
        return False
    return True
