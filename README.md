# 基金/股票短线推荐系统

这是一个 Python 命令行工具，用于基于公开行情数据做基金、股票的短线交易辅助分析，并支持每日基金板块推荐。

系统当前定位是 **2-3 天短线风格**：重点判断最近几个交易日是否有短线动量、是否过热、波动是否可控、是否触发止损或追高风险。

> 本工具只做规则模型研究辅助，不构成投资建议。

## 功能

- 输入基金代码，输出是否适合短线买入、观望、减仓或暂不买入
- 输入股票代码，输出同样的短线评分和交易计划
- 每日推荐可关注的基金板块
- 输出结论解释、支持理由、风险提示和执行计划
- 可选发送报告到企业微信机器人
- 支持离线样例模式，便于无网络时测试

## 环境要求

- Python 3.10+
- 无第三方依赖，使用 Python 标准库
- 实时分析需要访问东方财富等公开行情接口

## 快速开始

### 分析单只基金

```bash
python3 fund_agent_cli.py fund 011120 --days 7
```

### 分析单只股票

```bash
python3 fund_agent_cli.py stock 600519 --days 10
```

### 每日基金板块推荐

```bash
python3 fund_agent_cli.py sectors --days 7
```

### 发送到企业微信机器人

推荐用环境变量保存 Webhook，避免把密钥写进代码或命令历史：

```bash
export WECOM_WEBHOOK_URL="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"
python3 fund_agent_cli.py sectors --days 7 --robot
```

也可以直接传入 Webhook：

```bash
python3 fund_agent_cli.py sectors --days 7 --robot-webhook "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"
```

`sectors --robot` 发送到企业微信时会使用精简晨报格式；终端仍输出完整报告。

### 离线演示

```bash
python3 fund_agent_cli.py fund 161725 --offline
python3 fund_agent_cli.py sectors --offline --top 3
```

## 参数说明

```text
type                 分析类型：fund / stock / sectors
code                 基金或股票代码；sectors 模式不需要
--days               分析最近多少个交易日，默认 7
--top                sectors 模式最多输出多少个板块，默认输出全部
--offline            使用内置样例，不访问网络
--loss               短线止损百分比，默认 2.2
--take-profit        短线止盈百分比，默认 2.0
--wecom / --robot    发送报告到企业微信机器人，默认读取 WECOM_WEBHOOK_URL
--wecom-webhook / --robot-webhook
                     企业微信机器人 Webhook URL
--wecom-env          保存 Webhook 的环境变量名，默认 WECOM_WEBHOOK_URL
```

示例：

```bash
python3 fund_agent_cli.py fund 011120 --days 7 --loss 2.5 --take-profit 3
```

## 评分原理

系统从 50 分基础分开始，根据短线信号加减分。

加分项包括：

- 最近两日连续上涨
- 最新交易日由弱转强
- 近 3 日累计上涨且未明显过热
- 最近窗口内上涨天数占优
- 波动率相对可控

减分项包括：

- 最近两日连续下跌
- 近 3 日累计跌幅较大
- 近 3 日涨幅过高，存在追高风险
- 下跌天数偏多
- 波动率过高
- 最新交易日跌幅触及止损警戒
- 连续上涨过久，获利盘积累较多

默认连续上涨风控：

```text
连续上涨 >= 6 天：扣 8 分
连续上涨 >= 10 天：扣 18 分
```

## 操作建议规则

默认阈值：

```text
评分 >= 76：建议买入
评分 >= 62：小仓位试探
评分 <= 42：暂不买入
其他：观望等待
```

如果近 3 日已有短线盈利，但最新交易日转弱，系统会倾向于输出止盈或减仓建议。

## 板块推荐逻辑

`sectors` 模式会用内置的板块代表基金逐个运行同一套短线评分，然后按推荐动作、评分、近 3 日表现排序输出。每个板块都会给出评价和原因解释，而不是只展示可以买入的板块。

当前内置板块包括：

```text
白酒消费
半导体芯片
新能源车
光伏新能源
医疗医药
证券券商
军工国防
人工智能
机器人
港股科技
港股创新药
高端制造
```

注意：板块推荐是基于代表基金的短线价格行为，不代表整个行业基本面。

## 输出说明

单基金/股票分析会输出：

- 最近涨跌
- 动量评分
- 操作建议
- 近 3 日累计、近 5 日累计、连续上涨天数、波动率
- 结论解释
- 支持理由
- 风险提示
- 执行计划

板块推荐会输出：

- 全部候选板块的排序评价
- 代表基金
- 操作建议
- 评分
- 近 3 日/近 5 日表现
- 连续上涨天数
- 波动率
- 盘中估值
- 结论解释、支持理由和风险提示

## 数据来源

- 基金历史净值：东方财富基金历史净值接口
- 基金盘中估值：天天基金估值接口
- 股票日 K：东方财富股票 K 线接口

公开接口可能变动、限流或临时不可用；如果联网失败，可以先使用 `--offline` 验证本地逻辑。

## 验证

语法检查：

```bash
PYTHONPYCACHEPREFIX=.pycache python3 -m compileall fund_agent fund_agent_cli.py
```

运行示例：

```bash
python3 fund_agent_cli.py fund 011120 --days 7
python3 fund_agent_cli.py sectors --days 7
```

## 免责声明

本工具仅基于公开行情和规则模型做研究辅助，不构成任何投资建议。基金净值通常存在滞后，盘中估值也可能与最终净值偏离。短线交易风险较高，请自行判断并承担风险。
