"""Running an evaluation for one document type.

Learning happens against a throwaway database: an evaluation must not leave five
extra template versions behind, and it must not read a template a previous run
approved. Every number here is produced from the corpus in this run.
"""

from __future__ import annotations

import tempfile
from collections import Counter
from pathlib import Path

from lps.config import Config
from lps.parsing import load_doc_type
from lps.pipeline import generate, learn
from lps.provider import Cache
from lps.schemas import CaseFacts, Template
from lps.storage import NullCache, Store
from lps.evaluation.corruption import run_suite
from lps.evaluation.holdout import leave_one_out
from lps.evaluation.report import DocTypeReport


def evaluate_doc_type(
    doc_type: str,
    facts: CaseFacts | None,
    *,
    config: Config,
    cache: Cache | None = None,
) -> DocTypeReport:
    docs = load_doc_type(config.corpus_dir, doc_type)
    cache = cache or NullCache()

    with tempfile.TemporaryDirectory(prefix="lps-eval-") as tmp:
        store = Store(Path(tmp) / "eval.db")
        try:
            full = learn(docs, config=config, store=store, cache=cache)
            report = DocTypeReport(
                doc_type=doc_type,
                template_id=full.template.template_id,
                in_sample_coverage=full.qa.mean_coverage,
                holdouts=leave_one_out(docs, config=config, store=store, cache=cache),
            )
            if len(docs) < 3:
                report.skipped.append(
                    f"leave-one-out needs at least 3 documents; {doc_type} has {len(docs)}"
                )

            if facts is None:
                report.skipped.append("no case facts supplied, so no corruption suite was run")
            else:
                store.templates.activate(full.template.template_id, "eval")
                template = store.templates.get(full.template.template_id)
                assert template is not None
                clean, borrowed = complete_facts(template, facts)
                if borrowed:
                    report.notes.append(
                        f"{len(borrowed)} value(s) were taken from the corpus because this template "
                        f"names them differently from the example intake file: {', '.join(borrowed)}"
                    )
                generated = generate(template, clean, config=config, store=store, cache=cache)
                if generated.validation.blockers():
                    # Naming the blockers matters: a skipped suite otherwise reads as
                    # "no defects", which is the opposite of what happened.
                    detail = "; ".join(
                        f"{blocker.check}: {blocker.message}" for blocker in generated.validation.blockers()
                    )
                    report.skipped.append(
                        "the clean document did not pass validation, so corruption results would be "
                        f"ambiguous ({detail})"
                    )
                else:
                    report.corruptions = run_suite(template, clean, generated.rendered)
            return report
        finally:
            store.close()


def complete_facts(template: Template, facts: CaseFacts) -> tuple[CaseFacts, list[str]]:
    """Fill required variables the example intake file does not name.

    Variable names are written by the synthesiser, so a template learned on one
    backend asks for `direct_damages_subtotal` where another asks for
    `subtotal_amount_2`, and an intake file keyed to one of them leaves the other
    blocked on a missing value. The corruption suite needs a document that passes
    every check before it can break one thing in it, so the gaps are filled from
    the values the corpus itself supplied - preferring a single source document, so
    that dates stay in the order the corpus observed.
    """
    missing = [name for name in template.required_variables() if not facts.get(name)]
    specs = {name: template.variables[name] for name in missing if name in template.variables}
    if not specs:
        return facts, []

    # One vote per variable, not per example, so the chosen document is the one
    # that can fill the most of them rather than the most verbose.
    votes = Counter(
        doc_id for spec in specs.values() for doc_id in {example.doc_id for example in spec.examples}
    )
    preferred = votes.most_common(1)[0][0] if votes else ""

    filled: dict[str, str] = {}
    for name, spec in specs.items():
        value = next((example.value for example in spec.examples if example.doc_id == preferred), "")
        if not value and spec.examples:
            value = spec.examples[0].value
        if value:
            filled[name] = value

    if not filled:
        return facts, []
    return facts.with_values(filled), sorted(filled)
