**Context.** The handoff's "dm-only aliases/secrets" in LV-CHK-005 cannot be expressed: the schema has no per-alias visibility. The draft treated every incident entity missing from an observation's `about` as withheld, flagging PCs and entities the party already knew (RT-10, RT-12).

**Decision.** An entity incident on E (or in the `about` of E's dm observations) is withheld from observer O at session k when O has no observation on a live edge citing it in `about` at `known_from_session <= k`. A withheld entity's full name or alias in a `party` or `public` projection is a `warn`. Matching is `str.casefold` on both sides with `(?<!\w)`/`(?!\w)` around `re.escape(term)`; partial names never match.

**Consequences.** Already-cited entities are never flagged; a never-cited PC is, until cited once. A secret alias of an already-cited entity is not detected, and `docs/checks.md` says so (deviation V5). Source: mission v030 §2 D8, §5.10 R59, R61.
