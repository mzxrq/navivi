# services/cli/script_commands.py

Notes moved out of `services/cli/script_commands.py`, by the name they explain (first line numbers as of the move).

## module

Overview narration drafting: a tour-guide script built from the route itself
(services/localization/overview_script.build_tour_script).

## _length_report

How long `script` is when spoken, against what the overview aims at.
The voice's speed is the project's own (plan_budget), so the editor can
re-time a hand edit from `chars_per_second` without another call.

## test_overview_script

Drafts the overview narration: the way between stops told from the
route, each stop described from its own narration, with {start} / {n} /
{go} / {end} cues so the overview stops while a place is described. The
draft is written beside job_config.json (never over overview_narration:
the editor decides whether to take it); `use_llm=False` builds it from the
facts alone, with no model. `source_ids` is what narration_step stores as
overview_narration_source_ids for an auto script: the editor keeps it so
the pipeline can tell when the stops changed since.

## leg_scripts

Turn-by-turn arriving scripts and opening lines for every stop (course
style), from the route alone. Nothing is written: the editor applies them.

## overview_length

The length report for a script the user typed (no model, no files
written): lets the editor show "about 74 s (aim 90 s)" for a hand edit.
