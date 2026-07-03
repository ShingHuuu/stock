from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Optional

from .strategy import PricePoint, enrich_series

EASTMONEY_FUND_HISTORY = "https://api.fund.eastmoney.com/f10/lsjz"
FUND_GZ = "https://fundgz.1234567.com.cn/js"
EASTMONEY_KLINE = "https://push2his.eastmoney.com/api/qt/stock/kline/get"

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 fund-agent-python/0.1",
}


@dataclass
class Asset:
    code: str
    name: str
    type: str
    source: str
    series: list[PricePoint]
    realtime: Optional[dict] = None


def offline_fund_sample(code: str = "161725") -> Asset:
    return Asset(
        code=code,
        name="招商中证白酒指数(LOF)A" if code == "161725" else f"基金{code}离线样例",
        type="fund",
        source="offline_sample",
        series=enrich_series(
            [
                {"date": "2026-06-24", "value": 0.9131, "change_pct": -0.44},
                {"date": "2026-06-25", "value": 0.9212, "change_pct": 0.89},
                {"date": "2026-06-26", "value": 0.9297, "change_pct": 0.92},
                {"date": "2026-06-29", "value": 0.9355, "change_pct": 0.62},
                {"date": "2026-06-30", "value": 0.9432, "change_pct": 0.82},
                {"date": "2026-07-01", "value": 0.9394, "change_pct": -0.40},
                {"date": "2026-07-02", "value": 0.9488, "change_pct": 1.00},
            ]
        ),
    )


def fetch_json(url: str, headers: Optional[dict[str, str]] = None, timeout: int = 12) -> dict:
    req = urllib.request.Request(url, headers=headers or DEFAULT_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_text(url: str, headers: Optional[dict[str, str]] = None, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers=headers or DEFAULT_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8")


def fetch_fund(code: str, page_size: int = 30) -> Asset:
    assert_code(code)
    query = urllib.parse.urlencode(
        {
            "fundCode": code,
            "pageIndex": 1,
            "pageSize": page_size,
            "startDate": "",
            "endDate": "",
        }
    )
    data = fetch_json(
        f"{EASTMONEY_FUND_HISTORY}?{query}",
        headers={
            "Referer": "https://fundf10.eastmoney.com/",
            **DEFAULT_HEADERS,
        },
    )
    rows = data.get("Data", {}).get("LSJZList", [])
    if not rows:
        raise ValueError("未获取到基金历史净值，请检查基金代码或稍后再试")

    series = enrich_series(
        [
            {
                "date": row.get("FSRQ"),
                "value": row.get("DWJZ"),
                "change_pct": row.get("JZZZL"),
            }
            for row in rows
        ]
    )
    if not series:
        raise ValueError("基金历史净值为空或格式异常")

    realtime = None
    try:
        realtime = fetch_fund_estimate(code)
    except Exception:
        pass
    name = rows[0].get("SHORTNAME") or (realtime or {}).get("name") or f"基金{code}"

    return Asset(
        code=code,
        name=name,
        type="fund",
        source="eastmoney_fund",
        series=series,
        realtime=realtime,
    )


def fetch_fund_estimate(code: str) -> dict:
    text = fetch_text(f"{FUND_GZ}/{code}.js?rt=1")
    match = re.search(r"jsonpgz\((.*)\);?", text)
    if not match:
        raise ValueError("基金估值接口返回格式异常")
    data = json.loads(match.group(1))
    return {
        "name": data.get("name"),
        "code": data.get("fundcode"),
        "estimate_value": _safe_float(data.get("gsz")),
        "estimate_pct": _safe_float(data.get("gszzl")),
        "estimate_time": data.get("gztime"),
    }


def fetch_stock(code: str, page_size: int = 30) -> Asset:
    assert_code(code)
    secid = normalize_secid(code)
    query = urllib.parse.urlencode(
        {
            "secid": secid,
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "klt": "101",
            "fqt": "1",
            "end": "20500101",
            "lmt": page_size,
        }
    )
    data = fetch_json(
        f"{EASTMONEY_KLINE}?{query}",
        headers={
            "Referer": "https://quote.eastmoney.com/",
            **DEFAULT_HEADERS,
        },
    )
    stock_data = data.get("data") or {}
    klines = stock_data.get("klines") or []
    if not klines:
        raise ValueError("未获取到股票K线，请检查股票代码")

    raw_series = []
    for line in klines:
        parts = line.split(",")
        if len(parts) < 9:
            continue
        raw_series.append({"date": parts[0], "value": parts[2], "change_pct": parts[8], "volume": parts[5]})

    series = enrich_series(raw_series)
    if not series:
        raise ValueError("股票K线为空或格式异常")

    return Asset(
        code=code,
        name=stock_data.get("name") or f"股票{code}",
        type="stock",
        source="eastmoney_stock",
        series=series,
    )


def normalize_secid(code: str) -> str:
    if "." in code:
        return code
    if code.startswith(("6", "9")):
        return f"1.{code}"
    return f"0.{code}"


def assert_code(code: str) -> None:
    if not re.fullmatch(r"\d{5,6}(\.\d+)?", str(code)):
        raise ValueError("代码格式不正确：基金通常为6位数字，股票为6位数字")


def _safe_float(value: object) -> Optional[float]:
    if value in (None, ""):
        return None
    return float(str(value).replace("%", "").strip())
