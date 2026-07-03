from __future__ import annotations

from dataclasses import dataclass

from .agent import ACTION_TEXT, AnalysisResult, analyze_instrument
from .strategy import ShortTermProfile, format_pct


@dataclass(frozen=True)
class SectorWatchItem:
    sector: str
    code: str
    note: str


@dataclass
class SectorCandidate:
    item: SectorWatchItem
    result: AnalysisResult


@dataclass
class SectorRecommendationReport:
    days: int
    top: int | None
    candidates: list[SectorCandidate]
    skipped: list[tuple[SectorWatchItem, str]]
    offline: bool


DEFAULT_SECTOR_WATCHLIST = [
    SectorWatchItem("半导体芯片", "008888", "华夏国证半导体芯片ETF联接C"),
    SectorWatchItem("新能源车", "011512", "天弘中证新能源车A"),
    SectorWatchItem("光伏新能源", "011102", "天弘中证光伏产业A"),
    SectorWatchItem("医疗医药", "004851", "广发医疗保健股票A"),
    SectorWatchItem("军工国防", "001475", "易方达国防军工混合A"),
    SectorWatchItem("人工智能", "001986", "前海开源人工智能主题混合"),
    SectorWatchItem("机器人", "562500", "机器人ETF"),
    SectorWatchItem("卫星互联网", "159218", "卫星ETF招商"),
    SectorWatchItem("港股科技", "006327", "易方达中证海外中国互联网50ETF联接A"),
    SectorWatchItem("港股创新药", "520700", "港股通创新药ETF万家"),
    SectorWatchItem("高端制造", "004997", "广发高端制造股票A"),
]

RECOMMEND_ACTIONS = {"BUY", "BUY_SMALL"}


def recommend_fund_sectors(
    days: int = 7,
    top: int | None = None,
    offline: bool = False,
    profile: ShortTermProfile | None = None,
    watchlist: list[SectorWatchItem] | None = None,
) -> SectorRecommendationReport:
    if days <= 0:
        raise ValueError("--days 必须大于 0")
    if top is not None and top <= 0:
        raise ValueError("--top 必须大于 0")

    profile = profile or ShortTermProfile()
    candidates: list[SectorCandidate] = []
    skipped: list[tuple[SectorWatchItem, str]] = []

    for item in watchlist or DEFAULT_SECTOR_WATCHLIST:
        try:
            result = analyze_instrument(
                instrument_type="fund",
                code=item.code,
                days=days,
                offline=offline,
                profile=profile,
            )
            candidates.append(SectorCandidate(item=item, result=result))
        except Exception as exc:
            skipped.append((item, str(exc)))

    candidates.sort(
        key=lambda candidate: (
            _action_rank(candidate.result.decision.action),
            -candidate.result.decision.score,
            -candidate.result.decision.stats.last3_sum,
        )
    )

    return SectorRecommendationReport(
        days=days,
        top=top,
        candidates=candidates,
        skipped=skipped,
        offline=offline,
    )


def render_sector_recommendation(report: SectorRecommendationReport) -> str:
    lines: list[str] = []
    lines.append("\n每日基金板块短线推荐")
    lines.append(
        f"分析窗口：近{report.days}个交易日 | 候选板块：{len(report.candidates)}"
        f" | 数据模式：{'离线样例' if report.offline else '实时接口'}"
    )
    lines.append("排序逻辑：用每个板块代表基金跑同一套短线评分，按推荐动作、评分、近3日表现排序。")

    candidates = report.candidates[: report.top] if report.top is not None else report.candidates

    if candidates:
        lines.append("\n板块评价：")
        for index, candidate in enumerate(candidates, start=1):
            lines.extend(_render_candidate(index, candidate))
    else:
        lines.append("\n没有可评价的板块。")

    if report.skipped:
        lines.append("\n跳过的板块：")
        for item, error in report.skipped:
            lines.append(f"  - {item.sector}({item.code})：{error}")

    lines.append("\n免责声明：板块推荐只基于代表基金的短线价格行为，不代表整个行业基本面，也不构成投资建议。")
    return "\n".join(lines)


def render_sector_wecom_summary(report: SectorRecommendationReport, max_items_per_group: int = 4) -> str:
    lines: list[str] = []
    lines.append(f"基金板块短线晨报｜近{report.days}日")

    groups = [
        ("买入", {"BUY", "BUY_SMALL"}, "可关注"),
        ("观望", {"WATCH"}, "等确认"),
        ("减仓", {"TAKE_PROFIT_OR_REDUCE"}, "防回撤"),
        ("暂不买", {"AVOID"}, "先回避"),
    ]
    for title, actions, hint in groups:
        items = [candidate for candidate in report.candidates if candidate.result.decision.action in actions]
        if not items:
            continue
        lines.append("")
        lines.append(f"【{title}】{hint}")
        for candidate in items[:max_items_per_group]:
            lines.append(_compact_candidate_line(candidate))
        if len(items) > max_items_per_group:
            lines.append(f"- 其余 {len(items) - max_items_per_group} 个略")

    risk_items = [
        candidate
        for candidate in report.candidates
        if candidate.result.decision.risks and candidate.result.decision.action in {"BUY", "BUY_SMALL", "WATCH"}
    ][:3]
    if risk_items:
        lines.append("")
        lines.append("【风险提醒】")
        for candidate in risk_items:
            lines.append(f"- {candidate.item.sector}：{candidate.result.decision.risks[0]}")

    if report.skipped:
        skipped_names = "、".join(item.sector for item, _ in report.skipped[:3])
        suffix = "等" if len(report.skipped) > 3 else ""
        lines.append("")
        lines.append(f"跳过：{skipped_names}{suffix}")

    lines.append("")
    lines.append("仅供研究，不构成投资建议。")
    return "\n".join(lines)


def _render_candidate(index: int, candidate: SectorCandidate) -> list[str]:
    item = candidate.item
    result = candidate.result
    decision = result.decision
    stats = decision.stats
    realtime_pct = None
    if result.asset.realtime:
        realtime_pct = result.asset.realtime.get("estimate_pct")

    realtime_text = f" | 估值 {format_pct(realtime_pct)}" if realtime_pct is not None else ""
    lines = [
        f"  {index}. {item.sector} | {ACTION_TEXT.get(decision.action, decision.action)} | "
        f"评分 {decision.score}/100 | 代表基金 {result.asset.name}({item.code})",
        f"     近3日 {format_pct(stats.last3_sum)} | 近5日 {format_pct(stats.last5_sum)}"
        f" | 连涨 {stats.consecutive_up_days}天 | 波动率 {stats.volatility:.2f}%{realtime_text}",
    ]
    for explanation in decision.explanation[:3]:
        lines.append(f"     - {explanation}")
    if decision.reasons:
        lines.append(f"     支持：{'；'.join(decision.reasons[:2])}")
    if decision.risks:
        lines.append(f"     风险：{'；'.join(decision.risks[:2])}")
    return lines


def _compact_candidate_line(candidate: SectorCandidate) -> str:
    decision = candidate.result.decision
    stats = decision.stats
    realtime_pct = None
    if candidate.result.asset.realtime:
        realtime_pct = candidate.result.asset.realtime.get("estimate_pct")
    realtime_text = f"｜估{format_pct(realtime_pct)}" if realtime_pct is not None else ""
    return (
        f"- {candidate.item.sector}（{candidate.item.code}）"
        f"{decision.score}分｜3日{format_pct(stats.last3_sum)}｜5日{format_pct(stats.last5_sum)}{realtime_text}"
    )


def _action_rank(action: str) -> int:
    if action == "BUY":
        return 0
    if action == "BUY_SMALL":
        return 1
    if action == "WATCH":
        return 2
    if action == "TAKE_PROFIT_OR_REDUCE":
        return 3
    return 4
