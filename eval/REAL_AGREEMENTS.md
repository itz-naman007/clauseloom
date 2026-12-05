# Real-agreement check

The labeled corpus in `labeled_clauses.jsonl` is synthetic. To see how the rules behave on real drafting, three
publicly posted Indian agreement templates were run through the full pipeline (contract type: auto-detect).
The documents are not stored in this repository; download them from the sources below to repeat the check.

| Document | Source | Type detected |
|---|---|---|
| Leave and License Agreement (Law Department, Andhra Pradesh) | [Startup India template](https://www.startupindia.gov.in/content/dam/invest-india/Templates/public/Tools_templates/internal_templates/in_english/Leave%20and%20License%20Agreement.pdf) | rental |
| Independent Contractor Agreement (India) | [FitSmallBusiness template](https://cdn.fitsmallbusiness.com/Independent-Contractor-Agreement-India-Template-1.docx-54193da3.pdf) | freelance |
| Service Agreement (Template) | [EU India IP SME Helpdesk](https://intellectual-property-helpdesk.ec.europa.eu/ip-management-and-resources/publications/service-agreement-template-india_en) | freelance |

## Rule results (checked 2026-11-28)

| Document | Before fixes | After fixes |
|---|---|---|
| Leave and License | 0 flags. Missed "licensee shall pay all outgoing expenses … including for repairs". | `major_repairs` (high) |
| Independent Contractor | `exclusivity` false positive on "exclusively a contract for service"; true `perpetual_confidentiality`. | False positive removed. |
| Service Agreement | `exclusivity` false positive on "Courts … shall have exclusive jurisdiction". Missed IP "assigned … upon creation" and a one-sided "any and all losses" indemnity. | `ip_before_payment` and `unlimited_liability` (high) added; false positive removed. |

Fixes made:

- Rental rules accept leave-and-licence and lease wording (licensee/licensor, lessee/lessor), which is common in India.
- `exclusivity` requires a restriction on other work; exclusive jurisdiction is not exclusivity.
- `ip_before_payment` catches assignment "upon creation" wherever the word "rights" appears.
- `unlimited_liability` allows a longer indemnity phrase and ignores mutual indemnities for each party's own acts.
- The jurisdiction key term prefers real forum clauses over incidental uses of the word.

Each fix has a paraphrased positive and contrast case in `scripts/create_corpus.py`.

## Earlier local model results (Service Agreement, 22 clauses, CPU, Ollama; local inference has since been removed)

| Model | Clauses passing the grounding check | Time per clause |
|---|---:|---:|
| qwen2.5:3b | 20 / 22 | 2.3 s |
| llama3.1:8b | 22 / 22 | 7.4 s |

This counts explanations that passed the app's checks (schema, exact source quote, no new numbers) after its
repair attempt, so it is higher than the raw first-attempt rates in `RESULTS.md`. A manual read of the IP and
indemnity clauses found both models correct; llama3.1:8b kept qualifiers such as "unless agreed otherwise in
writing", while qwen2.5:3b added a small inference ("without needing to pay first"). One document is not enough to
rank models; repeat on more agreements before switching.

## Groq free tier, live (2026-11-28)

`LLM_PROVIDER=openai_compatible`, flagged clauses only, redaction on, run with `scripts/check_hosted.py`.
Free-tier limits reported by Groq's headers: 8,000 tokens per minute and 1,000 requests per day, per model.

Tokens per explanation (one deposit clause, strict JSON schema):

| Model | Tokens per call |
|---|---:|
| openai/gpt-oss-20b | 1,045 (688 with `reasoning_effort: low`) |
| openai/gpt-oss-120b, `reasoning_effort: low` | 743 |
| qwen/qwen3.8-27b | 462 |

With `qwen/qwen3.8-27b`, one request at a time:

| Document | Flagged | Explained | Time |
|---|---:|---:|---:|
| Rental sample (English) | 9 | 9 | 4.2 s |
| Rental sample (Hindi) | 9 | 9 | 15.1 s |
| Freelance sample | 10 | 9 | 8.6 s |
| EU service agreement (run straight after the freelance sample) | 4 | 2 | 17.4 s |

Clauses that are not explained fall back to the rules-only text; nothing failed. Documents analysed in the
same minute share the token budget, so a busy site will see more rules-only fallbacks.

Fixes found by this run: strict schemas now set `additionalProperties: false` on every object (Groq rejected
the warm-up schema, which would have shown the model as offline), the client waits briefly for short rate-limit
resets and pauses before the token budget runs out, and the `damages` rule ignores template drafting notes.

Manual review: explanations were accurate and plain for nearly all clauses, including Hindi. Two weaknesses:
a clause with two findings (renewal and exclusivity) was explained for renewal only, and one question used
"your" where the reader is the one asking.

## Known limits seen in this check

- The Service Agreement's `damages` flag matched a drafting note ("quantified liquidated damages can also be
  incorporated"), not an operative clause. Templates with notes will produce such matches.
- Rules key on "client" for freelance termination and payment terms. Agreements that say "Company" or "Customer"
  can be missed; the Service Agreement's immediate-termination clause was not flagged for this reason.
- Template blanks (`Rs. ----`, `<<Name>>`) leave key terms empty, as expected.
