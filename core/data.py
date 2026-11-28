"""
core/data.py  —  P1 (SỞ HỮU)
Tầng dữ liệu duy nhất của hệ thống. Không file nào khác được gọi yfinance.
"""

from __future__ import annotations

from typing import List, Optional

import numpy as np
import pandas as pd

from core.cache import cached_download
from core.contracts import MarketData
from core.fixtures import FACTOR_TICKERS, load_sample


def _raw_download(tickers: List[str], start: str, end: Optional[str] = None) -> pd.DataFrame:
    """Lớp mỏng bọc yfinance. Hỗ trợ thêm ngày kết thúc (end)."""
    import yfinance as yf

    kwargs = {"start": start, "auto_adjust": True, "progress": False}
    if end:
        kwargs["end"] = end

    df = yf.download(tickers, **kwargs)["Close"]
    
    if isinstance(df, pd.Series):
        df = df.to_frame(name=tickers[0])
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna(how="all")


def load_market_data(
    tickers: List[str],
    start: str = "2023-01-01",
    end: Optional[str] = None, # THÊM THAM SỐ END
    use_sample: bool = False,
    force_offline: bool = False,
) -> MarketData:
    """
    Hàm vào duy nhất của tầng dữ liệu.
    Tự động nhận diện mã Việt Nam (thêm đuôi .VN nếu cần).
    """
    if use_sample:
        return load_sample(tickers)

    # ==========================================
    # SỬA TẠI ĐÂY: Chỉ thêm .VN nếu là mã Việt Nam thực sự
    # ==========================================
    from core.vn_market import VN_UNIVERSE

    formatted_tickers = []
    is_vn = False
    for t in tickers:
        # Chỉ thêm .VN nếu mã nằm trong danh sách VN
        if t in VN_UNIVERSE and not t.endswith(".VN"):
            formatted_tickers.append(f"{t}.VN")
            is_vn = True
        else:
            formatted_tickers.append(t)

    # Tải dữ liệu giá (Truyền thêm biến end)
    prices, src = cached_download(
        formatted_tickers, start, _raw_download, tag="px", force_offline=force_offline, end=end
    )
    
    # ==========================================
    # XỬ LÝ BENCHMARK THEO THỊ TRƯỜNG
    # ==========================================
    if is_vn:
        bench_tickers = ["E1VFVN30.VN"]
        factors, _ = cached_download(
            bench_tickers, start, _raw_download, tag="factors_vn", force_offline=force_offline, end=end
        )
        benchmark = factors["E1VFVN30.VN"]
    else:
        factors, _ = cached_download(
            FACTOR_TICKERS, start, _raw_download, tag="factors", force_offline=force_offline, end=end
        )
        benchmark = factors["SPY"]

    prices = prices.dropna(how="all")
    factors = factors.dropna(how="all")

    return MarketData(
        prices=prices,
        benchmark=benchmark,
        factors=factors,
        tickers=list(prices.columns),
        source=src,
        start=pd.Timestamp(start),
    )


def health_check(md: MarketData) -> dict:
    """Kiểm tra chất lượng dữ liệu — hiện ở sidebar để giám khảo thấy."""
    return {
        "rows": len(md.prices),
        "tickers": len(md.tickers),
        "nan_pct": float(md.prices.isna().mean().mean() * 100),
        "from": str(md.prices.index[0].date()),
        "to": str(md.prices.index[-1].date()),
        "source": md.source,
    }