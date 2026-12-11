# Evaluation results

Models: `whisper-large-v3-turbo` + `openai/gpt-oss-120b`. Scored 2026-12-11 20:00 IST. Action-item F1: **0.94**.

| Meeting | Audio | Time | Items (pred / expected) | Precision | Recall | Owner acc. | Due-date acc. | Decisions | Follow-up | Quotes verified |
|---|---|---|---|---|---|---|---|---|---|---|
| 01_sprint_sync | 6.06 min | 12 s | 8 / 5 | 83% | 100% | 40% | 100% | 2/3 | ✅ | 100% |
| 02_series_a_prep | 6.54 min | 13 s | 8 / 6 | 86% | 100% | 50% | 83% | 3/3 | ✅ | 100% |
| 03_outage_escalation | 5.56 min | 20 s | 6 / 5 | 83% | 100% | 40% | 100% | 2/2 | ✅ | 100% |
| 04_campaign_planning | 5.13 min | 21 s | 6 / 6 | 100% | 100% | 17% | 50% | 2/2 | ❌ | 75% |
| 05_q1_roadmap | 10.26 min | 16 s | 11 / 10 | 100% | 90% | 11% | 89% | 3/3 | ✅ | 100% |
| **All (5)** | 33.5 min | | 39 / 32 | **91%** | **97%** | **29%** | **84%** | 12/13 | 4/5 | 96% |

How it is scored: see the docstring of `eval/score.py`.

## Errors per meeting

### 01_sprint_sync
- extra: Tag the address properly for FreshMart count reporting (no owner, no date)
- owner: "Check the analytics dashboard numbers" expected Rahul, got None
- owner: "Share the demo build with the FreshMart client" expected Arjun, got None
- owner: "Send the updated onboarding designs to Arjun" expected Priya, got Meree
- decision missed: Keep supporting Android 9 for now

### 02_series_a_prep
- extra: Create folder per customer with contract and order form (Sneha, 2026-11-25)
- owner: "Get the cap table reviewed by the lawyer" expected Vikram, got None
- due: "Get the cap table reviewed by the lawyer" expected 2026-12-04, got 2026-11-30
- owner: "Update the financial model with October actuals" expected Vikram, got None
- owner: "Send the deck to Mehta at Blume" expected Ananya, got None

### 03_outage_escalation
- extra: Freeze all deploys to the order service until Friday (no owner, 2026-12-04)
- owner: "Share the list of affected customers with finance" expected Meera, got None
- owner: "Add database connection pool alerts" expected Rohan, got None
- owner: "Run a load test on the order service" expected Aditya, got None

### 04_campaign_planning
- owner: "Design the hero banner with two options" expected Arjun, got None
- due: "Design the hero banner with two options" expected 2026-12-14, got 2026-12-12
- owner: "Share the Diwali campaign numbers with Kavya" expected Ishaan, got Ishan
- owner: "Set up the Meta ads budget split" expected Ishaan, got None
- due: "Set up the Meta ads budget split" expected 2026-12-11, got 2026-12-09
- owner: "Get budget approval from the founders" expected Kavya, got None
- owner: "Write ten Instagram captions" expected Pooja, got None
- due: "Write ten Instagram captions" expected 2026-12-10, got 2026-12-15
- follow-up: expected {'needed': True, 'datetime': '2026-12-11T11:00:00+05:30'}, got {'needed': True, 'datetime': '2026-12-09T11:00:00+05:30'}

### 05_q1_roadmap
- missed: Update the API docs for the webhook changes (no owner, no date)
- owner: "Run five user interviews with merchants who dropped off" expected Tanvi, got None
- owner: "Estimate the effort for the KYC migration" expected Sameer, got None
- owner: "Talk to the RBI compliance consultant about mandate rules" expected Nikhil, got None
- owner: "Set up automated regression tests for the payment flows" expected Fatima, got None
- owner: "Send the Q1 roadmap to the board" expected Riya, got None
- owner: "Tell sales the credit card feature is postponed to Q2" expected Riya, got Rhea
- owner: "Write the PRD for UPI autopay" expected Riya, got None
- owner: "Share wireframes for the new onboarding flow" expected Tanvi, got None
- due: "Share wireframes for the new onboarding flow" expected 2026-12-09, got 2026-12-07
