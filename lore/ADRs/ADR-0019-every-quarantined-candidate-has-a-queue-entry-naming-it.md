**Context.** RT-09: a delta conflict can name another edge, or none can fire (a superseded candidate), so a held event could sit in the vault with no queue entry naming it.

**Decision.** If none of a quarantined candidate's queued conflicts has `event_id` equal to it, ingest queues `LV-ING-003` "<id> held: <reasons>", with reasons from a fixed vocabulary (low confidence, provisional mention, conflict on edges).

**Consequences.** The queue is a complete list of held events, which v0.5.0's export depends on. Source: mission v040 §5.3, §5.12 R79.
