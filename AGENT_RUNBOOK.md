# Antigravity / AI Agent 自动更新操作手册

本仓库支持直接由 **Antigravity（本地或云端 Remote Agents）**、Codex、WorkBuddy 等 Agent 完成新闻抓取、中文翻译、自动分类与网站发布，**完全无需独立 `GEMINI_API_KEY`**。

## 标准 4 步更新流程（Agent 执行指令）

1. **同步最新代码并导出未处理的原始新闻**：
   ```bash
   git pull --rebase
   python scripts/agent_bridge.py export --limit 15
   ```
   该命令会抓取 `config.json` 中所有已启用的多平台 RSS / 推特源，自动过滤已发布过的新闻，并把新抓到的原始条目输出到 `tmp/pending_news.json`。

2. **由 Agent 阅读 `tmp/pending_news.json` 并生成 `tmp/processed_news.json`**：
   - 过滤掉纯广告、无意义水帖（可设 `"keep": false` 或直接省略）。
   - 对每条保留的新闻输出包含以下字段的 JSON 对象数组：
     - `id`: 原样保留 `pending_news.json` 中的 `id`
     - `title_zh`: 简洁有力的中文新闻标题（25 字以内）
     - `summary_zh`: 2~3 句客观清晰的中文核心摘要（提炼事实与影响，适合作为公众号写作素材）
     - `category`: 必须严格等于 `config.json` 中 `categories` 的某一项（**凡是涉及大模型/Agent 免费送 Token、送 API 额度、限免、折扣优惠或额度重置的活动，一律归入 `福利优惠`**）
     - `pinned`: 布尔值，若属于 `福利优惠`（送额度/优惠活动）或重大头条（如 Tibo 宣布 Codex 额度重置）则设为 `true`，自动展示在网站最顶部显眼专区
     - `importance`: 1~5 整数（5=行业重磅/重大突发，4=值得关注，3=常规资讯，1-2=次要）
     - `tags`: 2~4 个简短关键词数组

3. **合并入库并刷新 RSS**：
   ```bash
   python scripts/agent_bridge.py import tmp/processed_news.json
   ```

4. **推送到 GitHub（自动触发 GitHub Pages 更新）**：
   ```bash
   git add docs/data/news.json docs/rss.xml
   git commit -m "chore: update news via Antigravity"
   git push
   ```
