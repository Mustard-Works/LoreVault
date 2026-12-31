**Context.** The observer path filtered on `known_from_session` and the canon path on `session_recorded`, so the dm and party views disagreed at one session when an observation was back-dated (RT-05).

**Decision.** `as_of_session` means "recorded and known by then": every read path requires `hyperedges.session_recorded <= as_of_session`, and the observer path also requires the winning observation's `known_from_session <= as_of_session`. Filtering on `session_recorded` is allowed on the observer path; returning it on a non-dm row is not. Status still has no session axis (a later retraction changes past answers), which `docs/queries.md` states on its first screen.

**Consequences.** A retcon recorded at session 15 is invisible to every view before 15, so a recap regenerated for session 5 matches the one written then (except for status changes). Source: mission v020 §5.5, §5.10 R32, R42.
