# 我的推特新闻情报站（专属分类新闻网站）

完全属于你自己的推特/科技新闻聚合网站：**零服务器费用、不经过任何国内第三方推送平台、零 Antigravity 后续额度消耗**。

## 核心功能
- **云端定时抓取**：通过 GitHub Actions 按设定频率自动运行（默认每天早 8 点、晚 8 点，可改为每小时）。
- **Gemini API 智能处理**：自动过滤水帖、翻译成中文标题与摘要、按你的自定义类别自动分类（`AI 前沿`、`科技产品`、`财经市场`、`国际热点`、`学术科研`、`其他`），并打 1~5 星重要度评分。
- **专属分类网站（GitHub Pages 免费托管）**：手机/电脑随时访问，支持分类筛选、关键词搜索、时间筛选、重点新闻过滤、深浅色主题切换。
- **为公众号写作而生**：内置 **「公众号选题素材篮」**，勾选多条新闻后可一键复制 Markdown 素材或直接生成发给 Gemini 的公众号写作 Prompt。
- **零第三方主动提醒（可选）**：
  - 自动生成 `rss.xml`，可用开源 RSS 阅读器直连订阅；
  - 支持直接通过 SMTP 发邮件到你自己的邮箱（**巧用 QQ 邮箱 + 微信原生「QQ邮箱提醒」**，无需第三方也能在微信收到提醒）。

---

## 目录结构
```text
twitter-news-hub/
├── config.json                        # 网站标题、新闻分类、推特/RSS 数据源配置
├── requirements.txt                   # Python 依赖
├── .env.example                       # 本地测试环境变量模板
├── scripts/
│   ├── update_news.py                 # 主调度脚本（抓取 -> Gemini 处理 -> 生成 JSON & RSS -> 邮件）
│   ├── fetcher.py                     # 支持 RSS（如 RSSHub/RSS.app）与第三方 X API
│   ├── gemini_processor.py            # 调用 Gemini API 自动翻译、摘要、分类与评分
│   └── notify_email.py                # 可选：SMTP 直发邮件提醒
├── docs/                              # GitHub Pages 静态网站目录
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   ├── data/news.json                 # 自动更新的新闻数据
│   └── rss.xml                        # 自动生成的个人 RSS 源
└── .github/workflows/update-news.yml  # GitHub Actions 定时任务
```

---

## 5 分钟上线到你自己的专属网址（GitHub Pages）

### 第 1 步：推送到你的 GitHub 仓库
在 GitHub 上新建一个仓库（如 `twitter-news-hub`，公开仓库可免费使用 GitHub Pages 和无限 GitHub Actions 时长），然后将本目录代码推送上去：
```bash
cd twitter-news-hub
git init
git add .
git commit -m "init twitter news hub"
git branch -M main
git remote add origin https://github.com/你的用户名/twitter-news-hub.git
git push -u origin main
```

### 第 2 步：开启 GitHub Pages（1 次点击）
1. 打开你的 GitHub 仓库 → **Settings** → **Pages**。
2. 在 **Build and deployment → Source** 选择 **Deploy from a branch**。
3. Branch 选择 **`main`**，文件夹选择 **`/docs`**，点击 **Save**。
4. 等待 1 分钟，页面顶部就会出现你的专属网址：`https://你的用户名.github.io/twitter-news-hub/`。

### 第 3 步：配置 Gemini API Key（不消耗 Antigravity 额度）
1. 前往 [Google AI Studio](https://aistudio.google.com/apikey) 免费创建一个 `GEMINI_API_KEY`。
2. 打开你的 GitHub 仓库 → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**：
   - Name 填：`GEMINI_API_KEY`
   - Secret 填：你刚复制的 Key
3. 进入仓库的 **Actions** 标签页 → 选择 **Update Categorized Twitter News** → 点击 **Run workflow** 即可立即手动触发一次更新！

---

## 如何接入你想关注的推特账号？

打开 `config.json` 修改 `sources` 即可：

1. **方式 A：RSS 源（最推荐、最省钱）**
   - 用 RSSHub（自建或公共实例）或 RSS.app 把你关注的推特账号 / Twitter List 转成 RSS 链接；
   - 加到 `config.json` 的 `sources.rss_feeds` 列表里，把 `"enabled"` 设为 `true`。
2. **方式 B：第三方 X 数据 API（适合精准抓指定博主）**
   - 将 `sources.twitter_api.enabled` 改为 `true`，在 `usernames` 中填入你想盯的推特用户名（不带 `@`）；
   - 在 GitHub Secrets 中添加 `TWITTER_API_KEY`。

---

## 可选：开启“零第三方”邮件 / 微信提醒

如果你想在有 4★ 以上重点新闻时收到主动提醒：
1. 将 `config.json` 中的 `email_notification.enabled` 改为 `true`，并把 `site_url` 改成你的 GitHub Pages 网址。
2. 在 GitHub Secrets 中添加：
   - `SMTP_HOST`（QQ 邮箱填 `smtp.qq.com`，Gmail 填 `smtp.gmail.com`）
   - `SMTP_PORT`（填 `465`）
   - `SMTP_USER`（你的发信邮箱）
   - `SMTP_PASS`（QQ 邮箱授权码 / Gmail 应用专用密码）
   - `EMAIL_TO`（你的收信邮箱）
3. 如果填的是 QQ 邮箱，在个人微信的 **设置 → 通用 → 辅助功能 → QQ 邮箱提醒** 里开启提醒，新邮件到达时微信会自动弹窗。

---

## 本地调试
```bash
pip install -r requirements.txt

# 1. 生成演示数据（或去掉 --demo 直接抓取 config.json 中启用的源）
python scripts/update_news.py --demo

# 2. 启动本地静态服务器预览网站
python -m http.server 8000 --directory docs
# 浏览器打开 http://localhost:8000
```
