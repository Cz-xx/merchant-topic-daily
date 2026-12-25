#!/usr/bin/env python3
"""商家竞品监控 + 选题日报 / Merchant competitor watch + daily topic report.

只抓公开网页搜索结果，不登录任何平台、不爬私密数据、不刷量。
Public web search only. No logins, no private data, no engagement farming.

搜索后端（按顺序自动选择）/ Search backends (auto-selected in order):
  1. Keenable 连接器 helper（环境变量 KEENABLE_HELPER 指向 keenable.py，
     key 由连接器安全存储管理，绝不写进代码或仓库）
  2. DuckDuckGo 公开 HTML 搜索（无 key 兜底）
任一关键词搜索失败都会如实写进日报，不编造数据。
"""
import argparse
import collections
import datetime
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

UA = {"User-Agent": "merchant-topic-daily/1.0 (public search monitor)"}

# 标题套路分类 / Title-pattern classifiers
TITLE_PATTERNS = [
    ("数字清单型", re.compile(r"\d+\s*(个|件|款|招|步|种|条|样)")),
    ("避坑警告型", re.compile(r"(避坑|别买|不要|后悔|踩雷|智商税|千万别)")),
    ("疑问型", re.compile(r"(怎么|如何|为什么|吗[？?]?$|[？?])")),
    ("人群场景型", re.compile(r"(小户型|租房|宿舍|宝妈|新房|独居|打工人|学生党)")),
    ("对比测评型", re.compile(r"(测评|对比|vs|VS|哪个好|红黑榜)")),
    ("省钱平价型", re.compile(r"(平价|省钱|便宜|低至|元|块钱|性价比)")),
    ("改造前后型", re.compile(r"(改造|前后|变身|扩容|翻倍|秒变)")),
]

TOPIC_TEMPLATES = [
    "「{term}」避坑清单：买之前先看这 {n} 点",
    "小户型{term}怎么选？{n} 个不踩雷的思路",
    "{n} 件{term}好物，租房党也能直接抄作业",
    "{term}改造前后对比：台面终于空出来了",
    "别再乱买{term}了，先搞懂这 {n} 个尺寸",
]


def search_keenable(helper, query, max_results):
    out = subprocess.run(
        [sys.executable, helper, "search", query, "--max-results", str(max_results)],
        capture_output=True, text=True, timeout=60,
    )
    if out.returncode != 0:
        raise RuntimeError(f"keenable helper exit {out.returncode}: {out.stderr.strip()[:200]}")
    data = json.loads(out.stdout)
    if data.get("status") != 200:
        raise RuntimeError(f"keenable status {data.get('status')}")
    return [
        {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("snippet", "")}
        for r in data.get("result", {}).get("results", [])
    ]


def search_ddg(query, max_results):
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as resp:
        page = resp.read().decode("utf-8", "ignore")
    results = []
    for m in re.finditer(
        r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>',
        page, re.S,
    ):
        href, title, snippet = m.groups()
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(html.unescape(href)).query)
        real = qs.get("uddg", [href])[0]
        clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
        results.append({"title": clean(title), "url": real, "snippet": clean(snippet)})
        if len(results) >= max_results:
            break
    return results


def search(query, max_results, helper):
    """返回 (results, backend_name)；失败抛异常，由调用方如实记录。"""
    errors = []
    if helper and os.path.isfile(helper):
        try:
            return search_keenable(helper, query, max_results), "keenable"
        except Exception as e:  # noqa: BLE001 - 记录后兜底
            errors.append(f"keenable: {e}")
    try:
        return search_ddg(query, max_results), "duckduckgo-html"
    except Exception as e:  # noqa: BLE001
        errors.append(f"duckduckgo: {e}")
    raise RuntimeError("; ".join(errors))


def domain_of(url):
    try:
        return urllib.parse.urlparse(url).netloc or "(unknown)"
    except Exception:  # noqa: BLE001
        return "(unknown)"


def build_report(cfg, helper):
    today = datetime.date.today().isoformat()
    max_results = int(cfg.get("max_results_per_keyword", 8))
    watch_terms = cfg.get("watch_terms", [])
    per_keyword, failures, backends = {}, [], set()
    all_results = []
    for kw in cfg.get("keywords", []):
        try:
            results, backend = search(kw, max_results, helper)
            backends.add(backend)
            per_keyword[kw] = results
            all_results.extend(results)
        except Exception as e:  # noqa: BLE001
            failures.append((kw, str(e)))
            per_keyword[kw] = []

    # 热门关键词：watch_terms 在标题+摘要中的出现次数
    term_counts = collections.Counter()
    for r in all_results:
        text = r["title"] + " " + r["snippet"]
        for term in watch_terms:
            term_counts[term] += text.count(term)
    hot_terms = [(t, c) for t, c in term_counts.most_common() if c > 0]

    # 标题套路统计 + 样例
    pattern_hits = collections.defaultdict(list)
    for r in all_results:
        for name, rx in TITLE_PATTERNS:
            if rx.search(r["title"]):
                pattern_hits[name].append(r["title"])

    # 竞品观察：来源域名分布 + 竞品词搜索结果
    domains = collections.Counter(domain_of(r["url"]) for r in all_results)
    competitor_rows = []
    for kw in cfg.get("competitor_keywords", []):
        try:
            results, backend = search(kw, max_results, helper)
            backends.add(backend)
            competitor_rows.append((kw, results))
        except Exception as e:  # noqa: BLE001
            failures.append((kw, str(e)))
            competitor_rows.append((kw, []))

    # 可做选题：用最热的词套模板（原创选题，不抄标题）
    topics = []
    seed_terms = [t for t, _ in hot_terms[:5]] or cfg.get("keywords", [])[:5]
    for i, term in enumerate(seed_terms[:5]):
        topics.append(TOPIC_TEMPLATES[i % len(TOPIC_TEMPLATES)].format(term=term, n=3 + i))

    lines = [
        f"# 商家选题日报 {today}",
        "",
        f"- 数据来源：公开网页搜索（后端：{', '.join(sorted(backends)) or '无'}），共 {len(all_results)} 条结果",
        "- 说明：只监控公开内容，不登录平台、不抓私密数据；选题为原创模板生成，需人工核对后再用。",
        "",
        "## 热门关键词",
        "",
    ]
    if hot_terms:
        lines += ["| 关键词 | 出现次数 |", "| --- | --- |"]
        lines += [f"| {t} | {c} |" for t, c in hot_terms[:15]]
    else:
        lines.append("（无数据）")
    lines += ["", "## 标题套路", ""]
    if pattern_hits:
        for name, titles in sorted(pattern_hits.items(), key=lambda kv: -len(kv[1])):
            lines.append(f"- **{name}**（{len(titles)} 条）例：{titles[0]}")
    else:
        lines.append("（无数据）")
    lines += ["", "## 可做选题（3-5 个）", ""]
    lines += [f"{i}. {t}" for i, t in enumerate(topics, 1)] or ["（无数据）"]
    lines += ["", "## 竞品观察", "", "### 内容来源域名分布（Top 10）", ""]
    lines += [f"- {d}：{c} 条" for d, c in domains.most_common(10)] or ["（无数据）"]
    for kw, results in competitor_rows:
        lines += ["", f"### 竞品词「{kw}」公开结果", ""]
        if results:
            lines += [f"- [{r['title']}]({r['url']})" for r in results[:5]]
        else:
            lines.append("（无结果或搜索失败，见下方失败记录）")
    lines += ["", "## 各关键词公开结果", ""]
    for kw, results in per_keyword.items():
        lines += [f"### {kw}", ""]
        if results:
            lines += [f"- [{r['title']}]({r['url']})" for r in results]
        else:
            lines.append("（无结果或搜索失败）")
        lines.append("")
    if failures:
        lines += ["## 搜索失败记录（如实记录，不编造）", ""]
        lines += [f"- 「{kw}」：{err}" for kw, err in failures]
        lines.append("")
    return "\n".join(lines), len(all_results), failures


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=os.path.join(os.path.dirname(__file__), "config.json"))
    ap.add_argument("--out", default=None, help="输出 markdown 路径，默认 reports/<日期>.md")
    args = ap.parse_args()
    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    helper = os.environ.get("KEENABLE_HELPER") or cfg.get("keenable_helper") or ""
    report, count, failures = build_report(cfg, helper)
    out = args.out or os.path.join(
        os.path.dirname(__file__), cfg.get("output_dir", "reports"),
        datetime.date.today().isoformat() + ".md",
    )
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"wrote {out} ({count} results, {len(failures)} failures)")
    return 0 if count else 1


if __name__ == "__main__":
    sys.exit(main())
