Record ids follow ^[a-z][a-z0-9_]*:[A-Za-z0-9_.:\-]+$: a lowercase prefix by convention (npc:, pc:, faction:, location:, item:, quest:, concept:, evt:), not an enum, and an ASCII rest without /, \, whitespace or control characters.

Why: later versions write files and terminal output derived from ids (v0.5.0 exports, Markdown recaps), so path separators and control characters are excluded at the source. The prefix stays open because v0.4.0 emits provisional ids whose prefix the handoff does not fix.
