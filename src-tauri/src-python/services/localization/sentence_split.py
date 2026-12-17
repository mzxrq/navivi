# Notes: .agents/pymap/services/localization/sentence_split.md

import re

# Abbreviations that end in a period without ending a sentence (as the translated place names write them).
ABBREVIATIONS = ("Mt", "St", "Sta", "Dr", "Mr", "Mrs", "Ms", "Jr", "Sr", "No", "Pref", "Ave", "Rd", "Ft", "vs", "approx", "etc")

_NOT_ABBREVIATION = "".join(r"(?<!\b%s\.)" % a for a in ABBREVIATIONS)

SENTENCE_END = re.compile(r"(?<=[。！？!?\n])|" + _NOT_ABBREVIATION + r"(?<=[A-Za-z0-9)\"'”’]\.)(?=\s)")
