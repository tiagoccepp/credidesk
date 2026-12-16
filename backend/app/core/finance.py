"""Pure deterministic financial calculations (never delegated to LLM inference)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

ALLOWED_INSTALLMENTS = frozenset({6, 9, 12})
MIN_ADVANCE_UYU = 2_000
MAX_ADVANCE_UYU = 120_000
REFERENCE_TEA = Decimal("0.58")
ADMIN_FEE_RATE = Decimal("0.025")


@dataclass(frozen=True, slots=True)
class CashAdvanceQuote:
    amount_uyu: int
    installments: int
    tea_pct: float
    monthly_rate_pct: float
    admin_fee_uyu: int
    financed_principal_uyu: int
    monthly_installment_uyu: int
    total_payable_uyu: int
    total_cost_uyu: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _round_uyu(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate_cash_advance(amount_uyu: int, installments: int) -> CashAdvanceQuote:
    if installments not in ALLOWED_INSTALLMENTS:
        raise ValueError(
            f"Plazo no habilitado ({installments}). Opciones válidas: 6, 9 o 12 cuotas."
        )
    if not (MIN_ADVANCE_UYU <= amount_uyu <= MAX_ADVANCE_UYU):
        raise ValueError(
            f"Monto fuera de rango ($U {MIN_ADVANCE_UYU:,} a $U {MAX_ADVANCE_UYU:,})."
        )

    principal = Decimal(amount_uyu)
    admin_fee = principal * ADMIN_FEE_RATE
    financed = principal + admin_fee

    # Convert effective annual rate (TEA) to effective monthly rate: (1 + TEA)^(1/12) - 1
    monthly_rate = Decimal(str((1.0 + float(REFERENCE_TEA)) ** (1.0 / 12.0) - 1.0))
    n = installments
    factor = (Decimal("1") + monthly_rate) ** n
    installment_exact = financed * (monthly_rate * factor) / (factor - Decimal("1"))

    monthly_uyu = _round_uyu(installment_exact)
    admin_fee_uyu = _round_uyu(admin_fee)
    financed_uyu = _round_uyu(financed)
    total_payable = monthly_uyu * n

    return CashAdvanceQuote(
        amount_uyu=amount_uyu,
        installments=n,
        tea_pct=float(REFERENCE_TEA * Decimal("100")),
        monthly_rate_pct=round(float(monthly_rate * Decimal("100")), 2),
        admin_fee_uyu=admin_fee_uyu,
        financed_principal_uyu=financed_uyu,
        monthly_installment_uyu=monthly_uyu,
        total_payable_uyu=total_payable,
        total_cost_uyu=total_payable - amount_uyu,
    )
