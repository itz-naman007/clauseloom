---
title: ClauseLoom
emoji: 📄
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# ClauseLoom

ClauseLoom helps you read rental and freelance contracts. Start with a fictional
sample to explore clause explanations, flagged terms, negotiation questions and
PDF reports. Explanations are available in English and Hindi.

This is an informational screening tool, not legal advice. Rules and explanations
can miss issues or interpret a clause incorrectly. A low score does not mean an
agreement is safe to sign.

## Documents and privacy

Screening rules, OCR and redaction run on this hosting server. When you ask for a
clause explanation or ask the contract assistant a question, the relevant clauses
(after redaction) and your question are sent to the Groq API to write the answer.
Upload only documents you are authorized to share.

Review state is held in memory and expires after 30 minutes. Parsing and OCR may
use temporary files. **Delete my data now** clears an active review sooner;
downloaded reports remain on your device. Reviews are lost when the service
restarts or sleeps.

## Operator notes

This Docker image bundles the React frontend, FastAPI and Tesseract, and uses the
Groq API (`openai/gpt-oss-120b` by default) for AI features. Add `GROQ_API_KEY` as
a Space secret; without it, reviews run rules-only and the assistant is off. It
serves port 7860 and requires one worker and one replica.

- `SPACE_HOST` supplies the allowed HTTPS origin unless `ALLOWED_ORIGINS` is set.
  For a custom domain, list all allowed origins explicitly, separated by commas.
- Embedding defaults to `https://huggingface.co`. Additional embedding sites need
  an explicit `FRAME_ANCESTORS` value with exact HTTPS origins.
- `/api/health` checks API liveness; `/api/ready` checks that the Groq API is
  reachable and a request has succeeded.

Confirm account eligibility and source visibility in the
[Spaces documentation](https://huggingface.co/docs/hub/spaces-overview) before
launch. Test uploads, streaming, the assistant, both languages, PDF export and
deletion on the actual deployment origin before inviting users.
