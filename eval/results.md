# Evaluation results

Models: `whisper-large-v3-turbo` + `openai/gpt-oss-120b`. Scored 2026-12-11 20:14 IST. Action-item F1: **0.88**.

| Meeting | Audio | Time | Items (pred / expected) | Precision | Recall | Owner acc. (all) | Owner acc. (name said nearby) | Due-date acc. | Decisions | Follow-up | Quotes verified |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 01_sprint_sync | 6.06 min | 40 s | 11 / 5 | 83% | 100% | 60% | 50% | 100% | 2/3 | ✅ | 100% |
| 02_series_a_prep | 6.54 min | 10 s | 9 / 6 | 62% | 83% | 40% | 67% | 100% | 3/3 | ✅ | 100% |
| 03_outage_escalation | 5.56 min | 11 s | 6 / 5 | 100% | 100% | 40% | 100% | 100% | 2/2 | ✅ | 100% |
| 04_campaign_planning | 5.13 min | 9 s | 5 / 6 | 100% | 83% | 40% | 100% | 100% | 2/2 | ✅ | 100% |
| 05_q1_roadmap | 10.26 min | 20 s | 16 / 10 | 83% | 100% | 20% | 50% | 90% | 3/3 | ✅ | 100% |
| **All (5)** | 33.5 min | | 47 / 32 | **83%** | **94%** | **37%** | **73%** | **97%** | 12/13 | 5/5 | 100% |

How it is scored: see the docstring of `eval/score.py`.

## Errors per meeting

### 01_sprint_sync
- extra: Ship version 2 on Monday with the demo (no owner, 2026-12-14)
- owner: "Share the demo build with the FreshMart client" expected Arjun, got Meree
- owner: "Send the updated onboarding designs to Arjun" expected Priya, got Meree
- decision missed: Keep supporting Android 9 for now

### 02_series_a_prep
- missed: Put all signed customer contracts in the data room (Sneha, 2026-11-25)
- extra: Pull together customer contracts into separate folders per customer (Sneha, 2026-11-25)
- extra: Show only dashboard and mobile app in product demo (Kabir, no date)
- extra: Do a quick check-in on Thursday at 4 pm to review data room status (no owner, 2026-11-26)
- owner: "Get the cap table reviewed by the lawyer" expected Vikram, got None
- owner: "Update the financial model with October actuals" expected Vikram, got None
- owner: "Send the deck to Mehta at Blume" expected Ananya, got None

### 03_outage_escalation
- owner: "Share the list of affected customers with finance" expected Meera, got None
- owner: "Add database connection pool alerts" expected Rohan, got None
- owner: "Run a load test on the order service" expected Aditya, got None

### 04_campaign_planning
- missed: Set up the Meta ads budget split (Ishaan, 2026-12-11)
- owner: "Design the hero banner with two options" expected Arjun, got None
- owner: "Get budget approval from the founders" expected Kavya, got None
- owner: "Write ten Instagram captions" expected Pooja, got None

### 05_q1_roadmap
- extra: Include merchant list and edge cases in PRD (no owner, no date)
- extra: Do quick tests with support team for onboarding (no owner, 2026-12-09)
- owner: "Send the Q1 roadmap to the board" expected Riya, got None
- owner: "Talk to the RBI compliance consultant about mandate rules" expected Nikhil, got None
- owner: "Set up automated regression tests for the payment flows" expected Fatima, got None
- owner: "Share wireframes for the new onboarding flow" expected Tanvi, got None
- due: "Share wireframes for the new onboarding flow" expected 2026-12-09, got None
- owner: "Write the PRD for UPI autopay" expected Riya, got None
- owner: "Run five user interviews with merchants who dropped off" expected Tanvi, got None
- owner: "Tell sales the credit card feature is postponed to Q2" expected Riya, got Rhea
- owner: "Upgrade Postgres to version 16" expected Sameer, got None
