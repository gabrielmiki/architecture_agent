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
CARDS = "07_cards.json"  # as the model wrote them
CHECKED_CARDS = "08_checked_cards.json"  # each field marked passed or failed
