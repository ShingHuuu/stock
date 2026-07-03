from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt
from typing import Any, Optional


@dataclass
class ShortTermProfile:
    """适配“持有 2-3 天就卖”的短线风格配置。"""

    name: str = "2-3天短线基金风格"
    holding_days: tuple[int, int] = (2, 3)
    risk_level: str = "aggressive_short_term"
    max_single_loss_pct: float = -2.2
    take_profit_pct: float = 2.0
    avoid_chasing_3day_pct: float = 5.0
    consecutive_up_warning_days: int = 6
    consecutive_up_danger_days: int = 10
    min_momentum_score_to_buy: int = 62


@dataclass
class PricePoint:
    date: str
    value: float
    change_pct: Optional[float] = None
    volume: Optional[float] = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class RecentStats:
    recent: list[PricePoint]
    last: Optional[PricePoint]
    previous: Optional[PricePoint]
    changes: list[float]
    cumulative_pct: float
    last3_sum: float
    last5_sum: float
    up_days: int
    down_days: int
    consecutive_up_days: int
    volatility: float


@dataclass
class Decision:
    action: str
    score: int
    stats: RecentStats
    explanation: list[str]
    reasons: list[str]
    risks: list[str]
    plan: list[str]
    profile: ShortTermProfile


def to_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace("%", "").strip())
    except ValueError:
        return None


def pct_change(current: Any, previous: Any) -> Optional[float]:
    c = to_float(current)
    p = to_float(previous)
    if c is None or p is None or p == 0:
        return None
    return (c - p) / p * 100


def enrich_series(raw_series: list[dict[str, Any]]) -> list[PricePoint]:
    points: list[PricePoint] = []
    for item in raw_series:
        value = to_float(item.get("value"))
        if not item.get("date") or value is None:
            continue
        points.append(
            PricePoint(
                date=str(item["date"]),
                value=value,
                change_pct=to_float(item.get("change_pct")),
                volume=to_float(item.get("volume")),
                raw=item,
            )
        )

    points.sort(key=lambda x: x.date)
    for index, point in enumerate(points):
        if point.change_pct is None and index > 0:
            point.change_pct = pct_change(point.value, points[index - 1].value)
    return points


def recent_stats(series: list[PricePoint], days: int = 7) -> RecentStats:
    if days <= 0:
        raise ValueError("days 必须大于 0")
    if not series:
        raise ValueError("没有可分析的行情数据")

    recent = series[-days:]
    consecutive_up_days = count_trailing_up_days(series)
    changes = [p.change_pct for p in recent if p.change_pct is not None]
    cumulative = sum(changes)
    avg = cumulative / len(changes) if changes else 0.0
    volatility = sqrt(sum((x - avg) ** 2 for x in changes) / len(changes)) if changes else 0.0
    last3_sum = sum(p.change_pct or 0 for p in recent[-3:])
    last5_sum = sum(p.change_pct or 0 for p in recent[-5:])

    return RecentStats(
        recent=recent,
        last=recent[-1],
        previous=recent[-2] if len(recent) >= 2 else None,
        changes=changes,
        cumulative_pct=cumulative,
        last3_sum=last3_sum,
        last5_sum=last5_sum,
        up_days=sum(1 for x in changes if x > 0),
        down_days=sum(1 for x in changes if x < 0),
        consecutive_up_days=consecutive_up_days,
        volatility=volatility,
    )


def score_for_short_term(
    series: list[PricePoint],
    days: int = 7,
    profile: Optional[ShortTermProfile] = None,
) -> Decision:
    profile = profile or ShortTermProfile()
    stats = recent_stats(series, days)
    last_change = stats.last.change_pct if stats.last.change_pct is not None else 0.0
    prev_change = stats.previous.change_pct if stats.previous and stats.previous.change_pct is not None else 0.0

    score = 50
    reasons: list[str] = []
    risks: list[str] = []

    if last_change > 0 and prev_change > 0:
        score += 14
        reasons.append("最近两日连续上涨，短线动量较强")
    elif last_change > 0 and prev_change <= 0:
        score += 9
        reasons.append("最新交易日由弱转强，存在短线反弹信号")
    elif last_change < 0 and prev_change < 0:
        score -= 14
        risks.append("最近两日连续下跌，短线仍偏弱")

    if 0.8 < stats.last3_sum <= profile.avoid_chasing_3day_pct:
        score += 16
        reasons.append(f"近3日累计{stats.last3_sum:.2f}%，趋势向上且未明显过热")
    elif stats.last3_sum > profile.avoid_chasing_3day_pct:
        score -= 16
        risks.append(f"近3日累计{stats.last3_sum:.2f}%，短线追高风险较大")
    elif stats.last3_sum < -2.5:
        score -= 10
        risks.append(f"近3日累计{stats.last3_sum:.2f}%，弱势回撤尚未企稳")

    if stats.up_days >= 4:
        score += 8
        reasons.append("近几日上涨天数占优")
    if stats.down_days >= 4:
        score -= 8
        risks.append("近几日下跌天数偏多")

    if stats.consecutive_up_days >= profile.consecutive_up_danger_days:
        score -= 18
        risks.append(f"已连续上涨{stats.consecutive_up_days}天，短线获利盘积累较多，追高风险明显")
    elif stats.consecutive_up_days >= profile.consecutive_up_warning_days:
        score -= 8
        risks.append(f"已连续上涨{stats.consecutive_up_days}天，短线不宜继续重仓追涨")

    if stats.volatility > 2.5:
        score -= 8
        risks.append(f"波动率约{stats.volatility:.2f}%，2-3天持有容易被震出")
    elif 0 < stats.volatility <= 1.6:
        score += 5
        reasons.append("近期波动相对可控，适合小仓位短线试错")

    if last_change <= profile.max_single_loss_pct:
        score -= 12
        risks.append(f"单日跌幅{last_change:.2f}%，触及短线风控警戒")

    score = max(0, min(100, round(score)))
    action = "WATCH"
    if score >= profile.min_momentum_score_to_buy:
        action = "BUY_SMALL"
    if score >= 76:
        action = "BUY"
    if score <= 42:
        action = "AVOID"
    if stats.last3_sum >= profile.take_profit_pct and last_change < 0:
        action = "TAKE_PROFIT_OR_REDUCE"

    return Decision(
        action=action,
        score=score,
        stats=stats,
        explanation=build_decision_explanation(action, score, stats, profile),
        reasons=reasons,
        risks=risks,
        plan=build_trading_plan(action, stats, profile),
        profile=profile,
    )


def build_decision_explanation(
    action: str,
    score: int,
    stats: RecentStats,
    profile: ShortTermProfile,
) -> list[str]:
    last_change = stats.last.change_pct if stats.last.change_pct is not None else 0.0
    lines: list[str] = []

    if action == "AVOID":
        lines.append(
            f"不支持买入的核心原因是短线评分只有 {score}/100，低于买入阈值 "
            f"{profile.min_momentum_score_to_buy}/100，当前信号优先按防守处理。"
        )
        if stats.last3_sum < 0 or stats.last5_sum < 0:
            lines.append(
                f"最近收益没有形成有效转强：近3日累计 {format_pct(stats.last3_sum)}，"
                f"近5日累计 {format_pct(stats.last5_sum)}。"
            )
        if last_change <= profile.max_single_loss_pct:
            lines.append(
                f"最新交易日跌幅 {format_pct(last_change)}，已经超过短线止损警戒线 "
                f"-{abs(profile.max_single_loss_pct):.2f}%。"
            )
        if stats.volatility > 2.5:
            lines.append(
                f"近{len(stats.recent)}个交易日波动率约 {stats.volatility:.2f}%，"
                "对2-3天短线持有不友好，容易买入后立即承受较大回撤。"
            )
        if stats.down_days >= stats.up_days:
            lines.append(f"下跌天数不少于上涨天数，说明短线资金承接还不够稳定。")
        if stats.consecutive_up_days >= profile.consecutive_up_warning_days:
            lines.append(
                f"同时已经连续上涨 {stats.consecutive_up_days} 天，虽然趋势强，但短线赔率下降，"
                "更容易出现获利回吐。"
            )
        return lines

    if action == "TAKE_PROFIT_OR_REDUCE":
        return [
            "不建议继续追买：前期已有短线涨幅，但最新交易日转弱，优先保护已产生的利润。",
            f"近3日累计 {format_pct(stats.last3_sum)}，最新涨跌 {format_pct(last_change)}，"
            "走势从进攻转为防守。",
        ]

    if action in {"BUY", "BUY_SMALL"}:
        lines.append(
            f"支持买入的原因是短线评分 {score}/100 已达到买入阈值 "
            f"{profile.min_momentum_score_to_buy}/100，动量信号占优。"
        )
        lines.append(
            f"近3日累计 {format_pct(stats.last3_sum)}，近5日累计 {format_pct(stats.last5_sum)}，"
            "趋势向上且暂未触发追高过滤。"
        )
        if stats.volatility <= 1.6:
            lines.append(f"近期波动率约 {stats.volatility:.2f}%，短线试错成本相对可控。")
        if stats.consecutive_up_days >= profile.consecutive_up_warning_days:
            lines.append(
                f"不过已经连续上涨 {stats.consecutive_up_days} 天，评分已做追高扣分，"
                "只适合降低仓位或等待回踩后参与。"
            )
        if action == "BUY_SMALL":
            lines.append("但信号强度还不足以重仓，只适合小仓位试探并等待次日确认。")
        return lines

    return [
        f"暂不明确支持买入：短线评分 {score}/100，尚未达到更积极的买入条件。",
        "当前更适合等待近2日继续转强，或回调企稳后再重新评估。",
    ]


def build_trading_plan(action: str, stats: RecentStats, profile: ShortTermProfile) -> list[str]:
    latest_text = f"{stats.last.date} 最新涨跌 {format_pct(stats.last.change_pct)}"
    base = [
        latest_text,
        f"建议持有周期：{profile.holding_days[0]}-{profile.holding_days[1]}天，严格按短线纪律执行",
    ]

    if action == "BUY":
        return base + [
            "可考虑分批买入：首笔 30%-50% 计划仓位，次日继续强势再加，不满仓追涨。",
            f"止盈：累计盈利约 {profile.take_profit_pct}% 或出现冲高回落时兑现。",
            f"止损：买入后单日/累计亏损接近 {abs(profile.max_single_loss_pct)}% 时离场。",
        ]
    if action == "BUY_SMALL":
        return base + [
            "仅适合小仓位试探，等待次日确认；若高开过多不追。",
            f"止盈目标 {profile.take_profit_pct}% 左右，止损 {abs(profile.max_single_loss_pct)}% 左右。",
        ]
    if action == "TAKE_PROFIT_OR_REDUCE":
        return base + ["已有短线利润但最新走弱，优先止盈/减仓，避免利润回吐。"]
    if action == "AVOID":
        return base + ["不建议买入；等待连续止跌、重新站上短期动量后再看。"]
    return base + ["暂时观望；等近2日转强或回调到位后再小仓位参与。"]


def count_trailing_up_days(series: list[PricePoint]) -> int:
    count = 0
    for point in reversed(series):
        if point.change_pct is None:
            break
        if point.change_pct <= 0:
            break
        count += 1
    return count


def format_pct(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}%"
