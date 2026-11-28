"""
api/routers/quantamental.py — Endpoint Quantamental AI Dual-RAG
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core.data import load_market_data
from core.portfolio import build_portfolio
from quantamental import generate_quantamental_report
from quantamental.models import QuantamentalReport

router = APIRouter(prefix="/api", tags=["Quantamental"])


class QuantamentalRequest(BaseModel):
    tickers: List[str] = Field(..., min_length=1)
    start: str = "2023-01-01"
    market: str = "us"          # "us" | "vn"
    method: str = "HRP"
    max_weight: float = 0.4
    robust: bool = True


def _serialize_report(report: QuantamentalReport) -> Dict[str, Any]:
    """Chuyển QuantamentalReport sang dict JSON-friendly."""
    signals = {}
    for ticker, sig in report.per_ticker.items():
        signals[ticker] = {
            "pattern_code": sig.pattern_code,
            "pattern_name": sig.pattern_name,
            "recommendation": sig.recommendation,
            "weight_action": sig.weight_action,
            "description": sig.description,
            "badge_color": sig.badge_color,
            "T": sig.T,
            "S": sig.S,
            "F": sig.F,
            "sentiment": {
                "score": round(sig.sentiment.score, 3),
                "flag": sig.sentiment.flag,
                "label": sig.sentiment.label,
                "reasoning": sig.sentiment.reasoning,
                "key_themes": sig.sentiment.key_themes,
                "news_count": len(sig.sentiment.news_items),
                "news_items": [
                    {
                        "title": n.title,
                        "link": n.link,
                        "source": n.source,
                        "pub_date": n.pub_date,
                    }
                    for n in sig.sentiment.news_items[:8]  # giới hạn để nhẹ
                ],
            },
            "fundamental": {
                "score": round(sig.fundamental.score, 3),
                "flag": sig.fundamental.flag,
                "label": sig.fundamental.label,
                "reasoning": sig.fundamental.reasoning,
                "criteria_passed": sig.fundamental.criteria_passed[:3],
                "criteria_failed": sig.fundamental.criteria_failed[:3],
                "metrics": {
                    "revenue": sig.fundamental.metrics.revenue,
                    "revenue_growth_yoy": sig.fundamental.metrics.revenue_growth_yoy,
                    "net_income": sig.fundamental.metrics.net_income,
                    "net_margin": sig.fundamental.metrics.net_margin,
                    "ocf": sig.fundamental.metrics.ocf,
                    "debt_to_equity": sig.fundamental.metrics.debt_to_equity,
                    "pe_ratio": sig.fundamental.metrics.pe_ratio,
                    "eps": sig.fundamental.metrics.eps,
                    "currency": sig.fundamental.metrics.currency,
                },
            },
        }

    return {
        "summary": report.summary_df.to_dict(orient="records"),
        "patterns_count": report.patterns_count,
        "signals": signals,
    }


@router.post("/quantamental", summary="Phân tích Quantamental AI [T,S,F]")
def run_quantamental(req: QuantamentalRequest):
    try:
        tickers = [t.strip().upper() for t in req.tickers if t.strip()]
        if not tickers:
            raise HTTPException(status_code=400, detail="Danh sách mã trống.")

        # Tải dữ liệu giá (dùng sample nếu lỗi mạng)
        try:
            md = load_market_data(tickers, req.start, use_sample=False)
        except Exception:
            md = load_market_data(tickers, req.start, use_sample=True)

        if md is None or md.prices.empty:
            raise HTTPException(status_code=400, detail="Không tải được dữ liệu giá.")

        # Tạo portfolio tạm (equal weight) để dùng trong A/B nếu cần
        n = len(md.tickers)
        weights = [1.0 / n] * n
        pf = build_portfolio(md, weights, cost_bps=10, rebalance="Quý")

        report = generate_quantamental_report(md, market=req.market)
        return _serialize_report(report)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi Quantamental: {type(e).__name__}: {e}")