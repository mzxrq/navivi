# services/localization/google_fonts.py

Notes moved out of `services/localization/google_fonts.py`, by the name they explain (first line numbers as of the move).

## module

Google Fonts for the font picker: a catalog per language, and a per-user install.

The catalog is Google Fonts' public metadata (no API key), cached a week. Installing
downloads the family's regular and bold TTFs through the css2 API (an old user agent
gets TTF instead of WOFF2) into the per-user font folder, registers them under HKCU
and announces them, so libass and the app see them without admin rights.
