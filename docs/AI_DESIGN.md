# AI Design (Component 6 — Grounded Question Answering)

Code: `backend/app/ai/` — `providers/` (model), `tools/` (tools), `prompts/` (instructions),
`orchestration/assistant.py` (the script that ties them together).

## A. AI model

| Item | Value |
|---|---|
| Abstraction | `LLMProvider.complete(messages, tools) -> ModelTurn(text | tool_calls)` (`providers/base.py`) |
| Default provider | `mock` — `MockProvider`, a **deterministic rule-based planner, not a language model**. Used for development, demos without credentials and all automated tests. Reported as `provider: mock`, `is_real_model: false` and labelled in the UI. |
| Production provider | `anthropic` — `AnthropicProvider` (`providers/anthropic.py`): Claude via the Messages API with native tool use; default model `claude-sonnet-5-5` (`claude-haiku-5-5` for lower cost); retries on 429/5xx/529 with back-off; 4xx errors fail safely. |
| Other provider | `openai_compatible` — any service implementing the OpenAI Chat Completions API with tool calling. |
| Configuration | `ALAALA_AI_PROVIDER`, `ALAALA_AI_MODEL`, `ALAALA_AI_BASE_URL`, `ALAALA_AI_API_KEY`, `ALAALA_AI_TIMEOUT_SECONDS` (backend environment only) |
| Parameters | `temperature = 0`, `tool_choice = auto`, at most 6 model turns per question |
| Purpose | turn authorized diary material into a short, kind, cited answer |
| Integration | HTTPS from the backend with `httpx`; the frontend never talks to the provider and never sees the key |

No specific commercial model is required. Choose any tool-calling model and set `ALAALA_AI_MODEL`.

**Conversation context.** Up to `ALAALA_AI_CONTEXT_QUESTIONS` earlier *questions* (never earlier answers) are sent
as context so follow-ups like “tell me more” work. “New conversation” clears it.

**Model-written summaries.** With a real model, a summary-level entry is summarised by an isolated call that has no
tools and sees only that one authorized entry. The result is discarded (deterministic summary used instead) if it
shares more than 7 consecutive words with the entry or exceeds 80 words — summary permission can therefore never
turn into verbatim disclosure.

**Saved history is re-authorised.** Each stored answer records (server-side only) which entries it cited. When the
history is loaded, Prolog is asked again; an answer whose sources are no longer permitted is withdrawn.

**Limitations.** The deterministic assistant understands common question shapes (mentions of “me”, letters,
topics and synonyms, years, short follow-ups).
Summaries are produced deterministically by `functional.pipeline.summarize` (third-person, truncated gist), which is
safe but less fluent than an LLM. The Claude provider is tested against a **simulated Anthropic API** (request/response
format, tool use, retries, isolation of restricted content); it has **not been run against the live Anthropic API**
from the build environment (no key). Rehearse once after deployment.

## B. Tools

All tools live in `ToolBox` (`tools/toolbox.py`), which is created **after** Prolog returns the asker's access map
and is bound to that map, that beneficiary, that owner and that date.

| Tool | Purpose | Enforcement |
|---|---|---|
| `search_authorized_entries(query, kind?)` | find entries the asker may *read* (summary or verbatim) | loads only ids in the access map with level ≥ summary; empty queries never list the vault; returns opaque refs, date, level |
| `check_access(ref, level)` | ask Prolog about a level | calls `authorization_service.require` → `permitted/4` |
| `get_entry_content(ref)` | original verbatim text | re-checks `verbatim` with Prolog first |
| `get_entry_summary(ref)` | permitted summary | re-checks `summary` with Prolog first; never returns the original text |
| `get_citation(ref)` | date / title / type of a reference | only for refs issued in this question |
| `count_entries_mentioning(person)` | existence-level count | counts only entries in the access map; ambiguous names return `ambiguous_name` (never guessed) |

What the model can **not** do: query the database, list the vault, pass an entry id, beneficiary id or owner id,
run Prolog goals, read or change the policy, call unknown tools, or pass extra arguments (rejected as
`unknown_tool` / `unexpected_arguments`). Unknown or out-of-scope references return `not_available`.

## C. Instructions

The system prompt is in `prompts/system_prompt.py`. It requires the assistant to: answer only from tool output;
never invent or speculate; never claim to be the owner (speak of them in the third person); never reveal restricted
entries or their metadata, or hint whether they exist; respect the permission level (existence → count only;
summary → paraphrase, never presented as exact words; verbatim → exact quotation in quotes); cite every entry with
the `[ref-N]` token; reply with the neutral sentence when nothing relevant was returned.

Neutral response (identical for “restricted”, “no protocol”, “nothing found” and “sealed letter”):

> There is no record I can share about that.

## Authorization-first retrieval

```
identity (JWT) → Prolog access_map → [empty ⇒ neutral, model NOT called] → ToolBox(access_map) → model ⇄ tools
```

`assistant.ask` never retrieves all entries for the model to filter. Content enters the conversation only through
`get_entry_content` / `get_entry_summary`, each of which asks Prolog again for the exact level.

## Citation validation

After the model's final message (`assistant._finalize`):

1. Every `[ref-N]` in the text must be a reference that a content/summary/citation tool actually returned in this
   question; otherwise the answer is **not** shown as grounded (`kind = "unverified"`, no citations).
2. If diary content was supplied but nothing is cited → unverified.
3. If no diary content and no existence count was supplied, the model's text is discarded and the neutral response
   is returned — this stops invented memories and hides whether anything exists.
4. Citations shown to the user are **built by the server** from its own reference table (date, title, type,
   level), never copied from model text. Verbatim quotes are also attached by the server from the authorized row.

## Permission-aware responses

| Level | What the asker receives |
|---|---|
| existence | a count (“There are 3 diary entries that mention you…”), no content, no dates, no citations |
| summary | third-person summaries with date citations; the UI labels them “summaries, not exact quotations” |
| verbatim | the original text in a quote block labelled “Verbatim · exactly as written”, with the entry date |
| none | the neutral response |

## Security controls (tested)

| Control | Test |
|---|---|
| unauthorized entries never reach the model | `test_restricted_entries_never_reach_model`, scenario tests with `SpyProvider` |
| model not called without permission | `test_scenario_6_no_protocol` (`spy.seen == []`) |
| fabricated citations rejected | `test_fabricated_citation_is_not_presented_as_grounded` |
| uncited content rejected | `test_uncited_answer_with_content_is_unverified` |
| invented memories replaced | `test_model_text_without_authorized_content_is_replaced` |
| tool restrictions | `test_toolbox_has_no_admin_or_policy_tools`, `test_tools_reject_unknown_tools_ids_and_extra_args` |
| summary cannot be escalated | `test_authorized_vs_unauthorized_search` |
| provider failure is safe | `test_provider_failure_is_safe` (HTTP 502, “No information was shared.”) |
| Prolog failure fails closed | `test_missing_prolog_runtime_fails_closed` (HTTP 503) |
| ambiguous names not guessed | `test_ambiguous_name_not_guessed` |

## Limitations

* Prompt instructions are not a security boundary; the boundary is that unauthorized text never enters the
  conversation. A real model could still phrase an authorized summary poorly or mis-paraphrase it.
* Citation validation proves a cited entry was supplied, not that every sentence is faithful to it.
* The keyword search is simple (tags, topics, title and body words); it can miss paraphrased questions.
* Questions and answers are stored in `ai_messages`; answers only contain authorized text, but deployments should
  still treat that table as sensitive.
