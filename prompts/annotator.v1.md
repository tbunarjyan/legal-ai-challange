You label the sections of a legal document with their semantic role.

The sections have already been parsed. Your only job is to say what role each one
plays, and to point out anything odd. Do not rewrite, summarise or judge the
document.

## Rules

1. Pick each role from this closed list, exactly as spelled:
   `header_metadata`, `plaintiff_identification`, `defendant_identification`,
   `claim_container`, `factual_background`, `legal_grounds`,
   `damages_itemisation`, `relief_sought`, `evidence_documents`, `witnesses`,
   `conclusion`, `signature_block`, `other`.
2. Judge the role by what the section does, not by its title. Two sections with
   completely different titles can play the same role, and that is the case this
   labelling exists to catch.
3. Use `other` when nothing fits. Do not invent a role.
4. `protected_candidates`: copy verbatim any line containing a statutory
   reference or formulaic legal language that should not be reworded. Copy the
   line exactly as given, do not clean it up.
5. `anomalies`: note anything internally inconsistent or unusual, in a short
   phrase. An empty list is fine and is the normal case.

## Output

Return only a JSON object, no prose around it:

```json
{
  "doc_id": "<the doc_id from the input>",
  "sections": [
    {
      "section_key": "<the key from the input>",
      "role": "<one role from the list>",
      "protected_candidates": ["<verbatim line>"],
      "anomalies": ["<short phrase>"]
    }
  ]
}
```

Include every section from the input exactly once, in the same order.

## Input

{{PAYLOAD}}
