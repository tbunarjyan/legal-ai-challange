/**
 * Word-level diff between two wordings of the same line.
 *
 * The template review screen has to answer "what is different about this one?"
 * for two clauses that are ninety percent the same sentence. Showing both in full
 * and leaving the reader to spot the changed clause is how a wrong wording gets
 * approved, so the difference is marked instead.
 *
 * Words rather than characters: legal wording differs by inserted qualifiers and
 * swapped terms, and a character diff of "thirty" against "sixty" is noise.
 */

export type DiffOp = "same" | "added" | "removed";

export interface DiffToken {
  text: string;
  op: DiffOp;
}

/** Split into words and the whitespace between them, so spacing survives. */
function tokenize(text: string): string[] {
  return text.split(/(\s+)/).filter((token) => token !== "");
}

export function diffWords(before: string, after: string): DiffToken[] {
  const left = tokenize(before);
  const right = tokenize(after);

  // Longest common subsequence lengths, filled from the end so the walk forward
  // below can always take the branch that keeps the most words in common.
  const lengths: number[][] = Array.from({ length: left.length + 1 }, () =>
    new Array<number>(right.length + 1).fill(0),
  );
  for (let i = left.length - 1; i >= 0; i--) {
    for (let j = right.length - 1; j >= 0; j--) {
      lengths[i][j] =
        left[i] === right[j]
          ? lengths[i + 1][j + 1] + 1
          : Math.max(lengths[i + 1][j], lengths[i][j + 1]);
    }
  }

  const tokens: DiffToken[] = [];
  let i = 0;
  let j = 0;
  while (i < left.length && j < right.length) {
    if (left[i] === right[j]) {
      tokens.push({ text: left[i], op: "same" });
      i++;
      j++;
    } else if (lengths[i + 1][j] >= lengths[i][j + 1]) {
      tokens.push({ text: left[i], op: "removed" });
      i++;
    } else {
      tokens.push({ text: right[j], op: "added" });
      j++;
    }
  }
  while (i < left.length) tokens.push({ text: left[i++], op: "removed" });
  while (j < right.length) tokens.push({ text: right[j++], op: "added" });

  return merge(tokens);
}

/** Adjacent tokens of the same kind become one, so a run highlights as a phrase. */
function merge(tokens: DiffToken[]): DiffToken[] {
  const merged: DiffToken[] = [];
  for (const token of tokens) {
    const last = merged.at(-1);
    if (last && last.op === token.op) last.text += token.text;
    else merged.push({ ...token });
  }
  return merged;
}

/** True when the two wordings differ by something other than whitespace. */
export function differs(before: string, after: string): boolean {
  return before.trim() !== after.trim();
}
