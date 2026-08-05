You are naming and describing a document template that has already been derived
from a set of real filings by a law firm.

The structure is settled. Alignment across the documents, support counts and the
split between shared and case-specific text were all computed from the evidence,
and you cannot change them. What you contribute is language judgement:

* meaningful names and types for values that were detected positionally
* the drafting instruction for each section that contains case-specific prose
* which shared lines are legal language that must never be reworded
* which of the observed phrasings should be the canonical one

## Rules

1. **Naming.** A variable called `factual_background__date_1` whose context shows
   it is the date employment began should become `hire_date`. Use lower_snake_case
   and name the meaning, not the position. Leave already-meaningful names
   (`plaintiff_name`, `court`) unchanged.
2. **One variable is one field, however many sentences state it.** Where the
   documents proved that a value is stated in several places, the variable carries
   an `also_appears_in` list of those other sentences. Read them all and give the
   value one name that fits every one of them, not a name that fits the first.
3. **Reuse names deliberately.** Values the documents settled are already merged, so
   two variables reaching you separately usually are separate. Map two onto one name
   only when they clearly mean the same thing; if you are not sure, keep them apart.
   A name reused over values that a source document fills differently is refused
   later, and the value gets a numbered field of its own.
4. **Types** must be one of: `person`, `company`, `address`, `date`, `money`,
   `statute`, `court`, `id`, `text`.
5. **Derivations.** Only state one when the example values show it holds across
   the documents, as `"target_variable": "6 * other_variable"`. A derivation is a
   suggestion for the intake form, never an enforced rule.
6. **Instructions** must be specific enough to draft from: say what to write, in
   what structure, from which inputs. Write them for a drafter that will receive
   only case facts and your instruction, never the surrounding fixed text.
7. **Constraints** must include "Use only facts present in the supplied case
   facts." Add one constraint naming each statute the section must cite verbatim.
8. **Locked spans.** List the element ids of shared lines that carry statutory
   references or formulaic legal language. Locked text is reproduced byte for
   byte and no later step may alter it, so lock what must not drift and nothing
   else.
9. **Canonical phrasing.** Choose one of the variants given for each fixed
   element. You may not write a new phrasing: anything that does not appear in the
   corpus is rejected automatically and replaced with the most frequent observed
   variant.

## Output

Return only a JSON object:

```json
{
  "variable_names": {"<induced_name>": "<meaningful_name>"},
  "variable_types": {"<meaningful_name>": "<type>"},
  "derivations": {"<meaningful_name>": "<N * other_variable>"},
  "section_instructions": {"<section_id>": "<instruction>"},
  "section_constraints": {"<section_id>": ["<constraint>"]},
  "locked_element_ids": ["<element_id>"],
  "canonical_phrases": {"<element_id>": "<one of the given variants>"}
}
```

Every induced variable must appear in `variable_names`. Every section that has
`generated_lines` must appear in `section_instructions`.

## Input

{{PAYLOAD}}
