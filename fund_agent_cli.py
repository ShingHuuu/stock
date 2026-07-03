#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os

from fund_agent.agent import analyze_instrument, render_report
from fund_agent.notify import send_wecom_text
from fund_agent.recommend import recommend_fund_sectors, render_sector_recommendation, render_sector_wecom_summary
from fund_agent.strategy import ShortTermProfile


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="国内短线基金/股票 Agentic 推荐系统（Python 版）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
例子：
  python fund_agent_cli.py fund 011120 --days 7
  python fund_agent_cli.py stock 600519 --days 10
  python fund_agent_cli.py fund 161725 --offline
  python fund_agent_cli.py sectors --days 7
  WECOM_WEBHOOK_URL=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx python fund_agent_cli.py sectors --days 7 --robot

说明：结果不是投资建议，只是辅助研究。
""",
    )
    parser.add_argument("type", choices=["fund", "stock", "sectors"], help="分析类型：fund=基金，stock=股票，sectors=基金板块推荐")
    parser.add_argument("code", nargs="?", help="基金或股票代码，例如 011120 / 600519；sectors 模式不需要")
    parser.add_argument("--days", type=int, default=7, help="分析最近多少个交易日，默认 7")
    parser.add_argument("--top", type=int, default=None, help="sectors 模式最多输出多少个板块，默认输出全部")
    parser.add_argument("--offline", action="store_true", help="使用内置样例，不访问网络")
    parser.add_argument("--loss", type=float, default=2.2, help="短线止损百分比，默认 2.2")
    parser.add_argument("--take-profit", type=float, default=2.0, help="短线止盈百分比，默认 2.0")
    parser.add_argument("--wecom", "--robot", action="store_true", dest="wecom", help="将报告发送到企业微信机器人，Webhook 默认读取 WECOM_WEBHOOK_URL")
    parser.add_argument("--wecom-webhook", "--robot-webhook", default=None, dest="wecom_webhook", help="企业微信机器人 Webhook URL；优先级高于环境变量")
    parser.add_argument("--wecom-env", default="WECOM_WEBHOOK_URL", help="保存企业微信机器人 Webhook 的环境变量名，默认 WECOM_WEBHOOK_URL")
    return parser


def maybe_send_wecom(args: argparse.Namespace, report: str) -> None:
    if not args.wecom and not args.wecom_webhook:
        return

    webhook_url = args.wecom_webhook or os.environ.get(args.wecom_env)
    if not webhook_url:
        raise ValueError(f"未找到企业微信机器人 Webhook，请传 --wecom-webhook 或设置环境变量 {args.wecom_env}")

    send_wecom_text(webhook_url, report)
    print("\n已发送到企业微信机器人。")


def main() -> int:
    args = build_parser().parse_args()
    profile = ShortTermProfile(
        max_single_loss_pct=-abs(args.loss),
        take_profit_pct=args.take_profit,
    )
    try:
        if args.type == "sectors":
            result = recommend_fund_sectors(
                days=args.days,
                top=args.top,
                offline=args.offline,
                profile=profile,
            )
            report = render_sector_recommendation(result)
            print(report)
            maybe_send_wecom(args, render_sector_wecom_summary(result))
            return 0

        if not args.code:
            raise ValueError("fund/stock 模式必须输入代码，例如：python fund_agent_cli.py fund 011120")

        result = analyze_instrument(
            instrument_type=args.type,
            code=args.code,
            days=args.days,
            offline=args.offline,
            profile=profile,
        )
        report = render_report(result)
        print(report)
        maybe_send_wecom(args, report)
        return 0
    except Exception as exc:
        print(f"\n分析失败：{exc}")
        print("可先运行离线演示：python fund_agent_cli.py fund 161725 --offline")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
