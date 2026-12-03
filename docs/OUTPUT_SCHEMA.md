# Output Schema and Data Contracts

These are logical JSON contracts. Implement with Pydantic/dataclasses or the validation approach already used in the repository. Keep schema fields consistent across agents.

## Research report

```json
{
  "status": "success",
  "topic": "string",
  "summary": "string",
  "findings": [
    {
      "finding": "string",
      "type": "audience_need|trend|competitor_observation|opportunity",
      "confidence": "high|medium|low",
      "evidence": "string",
      "source_urls": ["https://example.com"]
    }
  ],
  "limitations": ["string"],
  "accessed_at": "ISO-8601 timestamp"
}
```

## Strategy brief

```json
{
  "campaign_name": "string",
  "objective": "string",
  "target_audience": "string",
  "positioning": "string",
  "key_message": "string",
  "supporting_points": ["string"],
  "keywords": ["string"],
  "channels": ["linkedin", "x", "blog", "email"],
  "tone": "string",
  "call_to_action": "string",
  "success_metrics": ["string"],
  "content_plan": [
    {
      "day_or_date": "string",
      "channel": "string",
      "topic": "string",
      "purpose": "string"
    }
  ],
  "assumptions": ["string"],
  "claims_to_verify": ["string"]
}
```

## Generated content

```json
{
  "campaign_name": "string",
  "drafts": [
    {
      "channel": "linkedin|x|blog|email",
      "title_or_subject": "string",
      "body": "string",
      "call_to_action": "string",
      "hashtags": ["string"],
      "notes": ["string"]
    }
  ],
  "status": "draft"
}
```

## Review result

```json
{
  "status": "pass|revise|human_review",
  "issues": ["string"],
  "revision_instructions": ["string"],
  "factual_claims_to_verify": ["string"],
  "policy_or_compliance_flags": ["string"]
}
```

## Contract rules
- JSON must parse; no Markdown fences around machine-readable JSON.
- Required fields must not be silently omitted.
- Empty arrays are valid when there are no items.
- URLs must be syntactically valid and correspond to actual retrieved sources.
- Do not place API keys or private user data in outputs.
- If an agent returns text rather than typed objects, validate and parse it at a defined boundary (`src/validation.py`); handle parse errors safely.
