"""Names the induced variables and writes the drafting instructions.

All language judgement: naming a positionally detected date `hire_date`, typing
it, choosing which observed phrasing is canonical, saying what a section's prose
must contain. It cannot change structure or support counts.
"""

from __future__ import annotations

from lps.induction import Induction
from lps.induction.variables import POSITIONAL_NAME
from lps.schemas import SynthesisResult
from lps.templating import synthesis_payload
from lps.agents.context import AgentContext


def synthesize(ctx: AgentContext, induction: Induction) -> SynthesisResult:
    return ctx.call("synthesizer", synthesis_payload(induction), SynthesisResult, _named_everything(induction))


def _named_everything(induction: Induction):
    """Insist on the one thing the prompt asks for that the schema cannot require.

    Roughly one call in four, the cheapest OpenAI tier returns a well-formed
    `SynthesisResult` with `variable_names` missing every positionally detected
    variable. Nothing downstream fails; the template simply ships fields called
    `factual_background_01__date_1` and an intake form asks a lawyer to fill them.
    Naming is the whole reason this agent is called, so an answer without it goes
    back for repair rather than through.
    """

    def check(result: SynthesisResult) -> str:
        unnamed = sorted(
            name
            for name in induction.variables
            if POSITIONAL_NAME.search(name) and not result.variable_names.get(name)
        )
        if not unnamed:
            return ""
        return (
            f"`variable_names` is missing {len(unnamed)} of the induced variables. "
            f"Every induced_name in the input must appear as a key, including: "
            f"{', '.join(unnamed[:8])}."
        )

    return check
