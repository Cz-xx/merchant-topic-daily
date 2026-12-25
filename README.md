# merchant-topic-daily 商家竞品监控 + 选题日报

每天自动搜一遍家居收纳类公开内容，生成一份选题日报 Markdown：热门关键词、标题套路、3-5 个可做选题、竞品观察（来源域名分布 + 竞品词公开结果）。

A daily monitor that searches public home-storage content and writes a Markdown topic report: hot keywords, title patterns, 3–5 ready-to-use topic ideas, and competitor observations.

## 合规边界 / Compliance

- 只抓公开网页搜索结果，不登录小红书/闲鱼等平台，不爬私密数据，不刷量、不自动互动。
- Public web search only. No platform logins, no private data, no engagement farming.
- 搜索失败如实写进日报，不编造数据。Failures are reported as-is, never fabricated.

## 用法 / Usage

```bash
# 方式一：Keenable 连接器 helper（key 由连接器安全存储管理，不进代码）
KEENABLE_HELPER=/path/to/keenable.py python3 daily_report.py
# 方式二：无 key，自动兜底 DuckDuckGo 公开 HTML 搜索
python3 daily_report.py
# 指定输出路径
python3 daily_report.py --out examples/sample-report.md
```

日报默认写到 `reports/<日期>.md`。关键词、竞品词、监控词都在 `config.json` 里改，配置驱动。
Reports go to `reports/<date>.md`. Keywords are config-driven via `config.json`.

定时跑：见 `crontab.example`（每日 08:00）。Scheduling: see `crontab.example`.

## 示例 / Example

`examples/sample-report.md` 是 2026-12-25 用真实公开搜索实跑生成的日报。
`examples/sample-report.md` was generated from a real run on 2026-12-25.

## 依赖 / Dependencies

Python 3.10+ 标准库，无第三方包。Standard library only.

## License

MIT
