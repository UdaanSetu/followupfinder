# Database (`followupfinder`)

MongoDB schema definitions, indexes, and idempotent seed scripts for FollowUpFinder.

## Collections

1. `users`: Application accounts (`email` unique, `password_hash`, `is_active`, timestamps).
2. `contacts`: People and organizations linked via `user_id`.
3. `followups`: Main transactional records linking `user_id` and `contact_id`, with embedded `event`, `followup`, and `source` objects (`event.status` and `followup.status` kept strictly separate).
4. `activities`: Audit log for follow-up and contact lifecycle events.
5. `extraction_logs`: AI extraction evaluation logs comparing `ai_output` vs user-approved `final_output` (`Qwen3-0.6B` + `LoRA Round3`).

## Setup

Ensure `MONGODB_URI` and `MONGODB_DATABASE=followupfinder` are set in `.env`, then run from the repository root:

```bash
python -m database.init_db
```

To also insert sample development data:

```bash
python -m database.init_db --seed
```
