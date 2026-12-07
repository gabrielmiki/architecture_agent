"""The names of the files the ingestion steps write under data/ingest/<chapter>/.

Steps and the review page find each other's outputs by these names.
"""

RAW = "01_raw.json"
CLEAN = "02_clean.json"
SECTIONS = "03_sections.json"
FIGURES = "04_figures.json"
SECTIONS_WITHOUT_CAPTIONS = "04_sections.json"
IMAGES = "images"  # a folder: one file per figure picture, never read back
CHECKLIST = "05_checklist.json"
QUESTIONS = "05_questions.json"
PASSAGES = "06_passages.json"
CARDS = "07_cards.json"  # style cards, as the model wrote them
VIEWTYPE_CARDS = "07_viewtype_cards.json"
CONCEPTS = "07_concepts.json"
DROPPED_CONCEPTS = "07_dropped_concepts.json"  # their quote does not name the term
CHECKED_CARDS = "08_checked_cards.json"  # each field marked passed or failed
CHECKED_VIEWTYPE_CARDS = "08_checked_viewtype_cards.json"
CHECKED_CONCEPTS = "08_checked_concepts.json"
