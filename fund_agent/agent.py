from __future__ import annotations

from dataclasses import dataclass

from .data import Asset, fetch_fund, fetch_stock, offline_fund_sample
from .strategy import Decision, ShortTermProfile, format_pct, score_for_short_term

ACTION_TEXT = {
    "BUY": "建议买入",
    "BUY_SMALL": "小仓位试探",
    "WATCH": "观望等待",
    "AVOID": "暂不买入",
    "TAKE_PROFIT_OR_REDUCE": "止盈/减仓",
}


@dataclass
class AnalysisResult:
    asset: Asset
    decision: Decision
    days: int


def analyze_instrument(
    instrument_type: str,
    code: str,
    days: int = 7,
    offline: bool = False,
    profile: ShortTermProfile | None = None,
) -> AnalysisResult:
    if days <= 0:
        raise ValueError("--days 必须大于 0")

    if offline:
        asset = offline_fund_sample(code)
    elif instrument_type == "fund":
        asset = fetch_fund(code, page_size=max(days + 20, 30))
    elif instrument_type == "stock":
        asset = fetch_stock(code, page_size=max(days + 20, 30))
    else:
        raise ValueError("分析类型必须是 fund 或 stock")

    decision = score_for_short_term(asset.series, days=days, profile=profile)
    return AnalysisResult(asset=asset, decision=decision, days=days)


def render_report(result: AnalysisResult) -> str:
    asset = result.asset
    decision = result.decision
    lines: list[str] = []

    title_type = "股票" if asset.type == "stock" else "基金"
    lines.append(f"\n{title_type}短线 Agent 分析：{asset.name} ({asset.code})")
    lines.append(f"数据源：{asset.source} | 分析窗口：近{result.days}个交易日 | 风格：{decision.profile.name}")

    if asset.realtime:
        lines.append(
            "盘中估值："
            f"{asset.realtime.get('estimate_time')} "
            f"{asset.realtime.get('estimate_value')} "
            f"({format_pct(asset.realtime.get('estimate_pct'))})"
        )

    lines.append("\n最近涨跌：")
    for item in decision.stats.recent:
        lines.append(f"  {item.date}  净值/收盘={item.value}  涨跌={format_pct(item.change_pct)}")

    lines.append("\nAgent 结论：")
    lines.append(f"  动量评分：{decision.score}/100")
    lines.append(f"  操作建议：{ACTION_TEXT.get(decision.action, decision.action)}")
    lines.append(
        f"  近3日累计：{format_pct(decision.stats.last3_sum)}"
        f" | 近5日累计：{format_pct(decision.stats.last5_sum)}"
        f" | 连涨：{decision.stats.consecutive_up_days}天"
        f" | 波动率：{decision.stats.volatility:.2f}%"
    )

    if decision.explanation:
        lines.append("\n结论解释：")
        for item in decision.explanation:
            lines.append(f"  - {item}")

    if decision.reasons:
        lines.append("\n支持理由：")
        for reason in decision.reasons:
            lines.append(f"  - {reason}")

    if decision.risks:
        lines.append("\n风险提示：")
        for risk in decision.risks:
            lines.append(f"  - {risk}")

    lines.append("\n执行计划：")
    for step in decision.plan:
        lines.append(f"  - {step}")

    lines.append("\n免责声明：本工具仅基于公开行情和规则模型做研究辅助，不构成投资建议；国内基金净值通常滞后，短线交易需自行承担风险。")
    return "\n".join(lines)
