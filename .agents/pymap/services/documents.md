# services/documents.py

Notes moved out of `services/documents.py`, by the name they explain (first line numbers as of the move).

## module

Plain text out of a document the user attached to the assistant (PDF, Word, text).

[NOTE] [Assistant] Everything is read on this PC. .docx needs no library (it is a zip of XML); .pdf uses pypdf.

## PROSE_MIN_CHARS

── Layout-aware PDF reading ──
[NOTE] [Assistant] pypdf's plain extract_text() returns text in the order the file stores it. A brochure or map sheet
stores its map labels first and the story column later, so a model reading it lists "Fujito Tunnel" and "Pay attention
to the fork" as places. Here every text fragment keeps its position: long lines that line up form columns of prose
(read top to bottom, left to right, indents start paragraphs); everything else (map labels, legends, captions) goes in
a separate section that says it is not in travel order.

## _course_times

A "Course Times" box (stop, minutes, stop, minutes...) drawn as columns: its text fragments are scattered in the
file, but their positions give the chain back. Returns (["A -> 15 min. -> B -> ..."], ids of the items used) or ([], set()).

## _column_paragraphs.members

short lines that start at the column's left edge inside its vertical span are its headings and bullets; a
label further right is on the map, even where the box would reach it
