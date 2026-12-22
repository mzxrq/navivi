# services/localization/fonts.py

Notes moved out of `services/localization/fonts.py`, by the name they explain (first line numbers as of the move).

## module

Installed font families, so a style never names a font libass would silently swap.

Reads the 'name' table of every font in the Windows system and per-user font
folders (fontTools, already a dependency). Both the English and localized
family names count, since libass/DirectWrite match either (Meiryo / メイリオ).

## _MAX_OTHER_LETTERS

A Latin font that isn't pan-European may still be made for another script (Thai, Arabic,
Javanese, Yi...): this many letters of another script, or symbols, rule it out.

## _language.(line 60: `if has(_CP_KOREAN) and not has(_CP_CHINESE):`)

Chinese fonts carry kana too but don't claim the Japanese code page; a Korean one
that does is left out unless it is pan-CJK (Chinese as well).

## _scan

(lower-cased name in any language -> display family,
lower-cased name -> [(file, face number, bold, italic)],
display family -> language, families installed per user, i.e. downloaded).

## font_file

(path, face index) of the installed face of `family` closest to regular
or bold weight, for drawing with PIL; None when it isn't installed.

## resolve_font_family

`name` if installed, else `fallback` (logged). Unknown when no font folder
can be read (non-Windows): trust the name rather than override it.

## _scan

Reading every installed font takes seconds, and each sidecar call is a new process, so the index is kept in the shared cache
(`font_index.json`) with a hash of the font files names, sizes and dates. Bump `_INDEX_VERSION` when `_read_fonts` changes.
