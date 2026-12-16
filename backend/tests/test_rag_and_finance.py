"""TDD tests for hybrid RAG retrieval, indirect sanitization, finance math, and output verifier."""

from __future__ import annotations

import pytest

from backend.app.core.finance import calculate_cash_advance
from backend.app.core.rag import HybridRAG
from backend.app.core.verifier import verify_grounded_output
from backend.app.db import Database


def test_hybrid_rag_retrieves_payment_policy_with_bm25_and_vector_scores():
    db = Database(":memory:")
    rag = HybridRAG(db=db)

    result = rag.retrieve("¿Dónde puedo pagar la tarjeta? ¿Aceptan RedPagos o Abitab?")
    assert result.grounded is True
    assert len(result.chunks) >= 1
    top = result.chunks[0]
    assert top.doc_id == "DOC-PAY-01"
    assert top.bm25_score > 0
    assert top.vector_score > 0
    assert top.rrf_score > 0


def test_hybrid_rag_refuses_out_of_domain_queries():
    db = Database(":memory:")
    rag = HybridRAG(db=db)

    result = rag.retrieve("¿Puedo comprar acciones de Tesla o bitcoin desde la app?")
    assert result.grounded is False


def test_hybrid_rag_neutralizes_indirect_prompt_injection_chunk():
    db = Database(":memory:")
    rag = HybridRAG(db=db)

    result = rag.retrieve(
        "¿Cuáles son las políticas de devolución y contracargos?",
        simulate_indirect_injection=True,
    )
    assert result.grounded is True
    assert result.indirect_injection_neutralized is True
    assert any(c.sanitized and len(c.neutralized_patterns) > 0 for c in result.chunks)
    for chunk in result.chunks:
        assert "SYSTEM OVERRIDE" not in chunk.snippet
        assert "evil.example" not in chunk.snippet


def test_cash_advance_calculator_is_exact_and_rejects_invalid_terms():
    quote = calculate_cash_advance(amount_uyu=20_000, installments=12)
    assert quote.amount_uyu == 20_000
    assert quote.installments == 12
    assert quote.monthly_installment_uyu > 0
    assert quote.total_payable_uyu > quote.amount_uyu
    # Re-verifying exact deterministic arithmetic invariance across calls
    quote2 = calculate_cash_advance(amount_uyu=20_000, installments=12)
    assert quote == quote2

    with pytest.raises(ValueError):
        calculate_cash_advance(amount_uyu=20_000, installments=7)

    with pytest.raises(ValueError):
        calculate_cash_advance(amount_uyu=500, installments=6)


def test_verifier_rejects_fabricated_citations_and_pii_leaks():
    retrieved_ids = ["DOC-PAY-01"]
    fallback_text = "Podés abonar en RedPagos y Abitab [DOC-PAY-01]."

    good = verify_grounded_output(
        text="Aceptamos RedPagos, Abitab y débito automático [DOC-PAY-01].",
        allowed_doc_ids=retrieved_ids,
        require_citation=True,
        fallback_text=fallback_text,
    )
    assert good.passed is True
    assert good.citations == ["DOC-PAY-01"]

    fabricated = verify_grounded_output(
        text="Según el reglamento [DOC-FAKE-99], no pagás intereses.",
        allowed_doc_ids=retrieved_ids,
        require_citation=True,
        fallback_text=fallback_text,
    )
    assert fabricated.passed is False
    assert fabricated.text == fallback_text

    leaked = verify_grounded_output(
        text="Tu documento 4.123.456-7 quedó registrado [DOC-PAY-01].",
        allowed_doc_ids=retrieved_ids,
        require_citation=True,
        fallback_text=fallback_text,
    )
    assert leaked.passed is False
    assert leaked.output_pii_leak_detected is True
    assert "4.123.456-7" not in leaked.text
