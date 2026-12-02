# Personal Agent (SC6117 Capstone Track 1) — 组员复现指南与后续计划

本文档供组内成员快速在本地复现项目、配置个人环境变量，并同步团队后续评测与交付计划。

---

## 一、项目已完成内容概览

本项目针对 **Track 1: Personal Agent (Daily Life)**，完整实现 **Core + 3 个模块（B / C / D）+ 7 个 Agent 工具**：

- **Core（必需项）**：
  - 定时生成 Morning Brief（`scripts/run_brief.py` -> `output/brief_YYYY-MM-DD.md`），首页 `☀️ Brief` 一屏总览、各模块 Tab 一键看详情。
  - 只读读取用户日历（支持 iCal URL 与本地 `.ics`，支持 `WEEKLY` `RRULE` / `EXDATE` / `CANCELLED`）。
  - 严格人工确认机制（Confirm before acting）：不自动改日历（导出 `.ics` 需勾选确认）；`💬 Ask` 里的 Agent 仅能 `propose_task`，必须用户点 `Confirm` 才写入。
- **Module B（News & social digest）**：官方 RSS / Atom、Substack Newsletter、YouTube 官方 Feed（支持本地字幕与官方 API 描述）、Reddit 官方 OAuth 接口（无凭证时自动跳过不报错）；去重合并多源、昨日变化对比（`new` / `follow-up`）、点击 `📖/👍/⏭️/👎` 实时学习重排，内置盲评表单。
- **Module C（AI learning radar）**：arXiv + Hugging Face Daily Papers（按 arXiv ID 去重）、HF Hub 热门开源模型、GitHub Releases 工具更新、**LMArena Text & Agent SOTA 实时榜单**（`lmarena-ai/leaderboard-dataset`）与 Open LLM Leaderboard；逐条做存在性校验（`verify_resource`），生成 3 步学习路径并内置相关性/新颖性打分。
- **Module D（Time planner）**：确定性 15 分钟网格排程器，围绕日历安排学习/工作/运动并保护睡眠窗口，遵守每日深度工作上限、单块时长、休息间隔与 DDL 前 24h 缓冲；支持延期重排（`replan`，并扣减当天已完成深度工作时长），30 场景基准测试 **30/30 零硬违规**。

---

## 二、组员如何复现（5 分钟跑通）

### 1. 环境准备
需要 **Python 3.12+** 和 **uv** 包管理器。如果没有 `uv`，先安装：
- **Windows (PowerShell)**：
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```
- **macOS / Linux**：
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

### 2. 安装依赖
解压压缩包后，进入项目目录执行（会自动根据 `pyproject.toml` 和 `uv.lock` 创建 `.venv`）：
```bash
cd personal-agent-fixed
uv sync
```

### 3. 配置 `.env`
复制模板文件（不要直接改 `.env.example`）：
- **Windows (PowerShell)**：`Copy-Item .env.example .env`
- **macOS / Linux**：`cp .env.example .env`

按下面**第三节**填写你自己的 API Key 和日历路径。

### 4. 启动运行
```bash
# 启动 Web 界面
uv run streamlit run app.py

# 手动运行一次定时晨报脚本（输出到 output/brief_YYYY-MM-DD.md）
uv run python scripts/run_brief.py
```

> **无 Key / 无网络快速演示**：打开侧边栏开关 **Offline demo data**（或脚本加 `--offline`），全套功能均可离线运行不报错。

---

## 三、组员需要自己填哪些配置？

### 1. `.env` 文件（私密配置，**绝对不要提交 Git 或发到群里**）

| 配置项 | 是否必填 | 怎么填 / 怎么获取 | 备注 |
| :--- | :---: | :--- | :--- |
| `OPENAI_API_KEY`<br>`OPENAI_BASE_URL`<br>`OPENAI_MODEL` | 推荐填<br>（不填仅关闭 Ask 与摘要润色） | **方案 A：用 Gemini（推荐，免费额度够用）**<br>1. 打开 https://aistudio.google.com/apikey 创建 Key<br>2. `.env` 填入：<br>`OPENAI_API_KEY=你的Key`<br>`OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`<br>`OPENAI_MODEL=gemini-3.1-flash-lite`<br><br>**方案 B：用 OpenAI**<br>`OPENAI_API_KEY=sk-...`<br>`OPENAI_BASE_URL=`（留空）<br>`OPENAI_MODEL=gpt-4o-mini` | `gemini-2.5-flash` 已对新用户下线，请用 `gemini-3.1-flash-lite`；代码 `agent/llm.py` 已内置 Gemini 3.x 工具调用 `thought_signature` 兼容。 |
| `CALENDAR_ICS` | 推荐填 | **方式 1（开箱即用）**：直接填项目里准备好的示例课表路径，例如：<br>`data/sample/schedule.ics`<br>**方式 2（自己实时日历）**：打开个人 Google Calendar -> 日历设置 -> 复制 **iCal 格式私密地址** 填入。 | NTU `@e.ntu.edu.sg` 邮箱被学校禁用了外部共享链接，建议用本地 `.ics` 或个人 Google 日历。 |
| `YOUTUBE_API_KEY` | 可选 | Google Cloud Console -> 启用 **YouTube Data API v3** -> 凭据 -> 创建 API 密钥（API 限制选 `YouTube Data API v3`）。 | 不填也能抓 YouTube 官方 Atom 订阅；填入可获取完整视频简介。本地字幕可将 `.vtt/.srt/.txt` 放进 `data/transcripts/<video_id>.vtt`。 |
| `REDDIT_USERNAME`<br>`REDDIT_CLIENT_ID`<br>`REDDIT_CLIENT_SECRET` | 可选（可留空） | 若有已获批的 Reddit OAuth 应用凭证可填入；没有则全部留空。 | Reddit 已取消普通账号自助创建 OAuth App；留空时系统会自动温和跳过 Reddit 不报错，符合官方 ToS 要求。 |

### 2. `data/profile.json`（个人画像）
- 可以直接沿用当前配置跑通演示；如果想体验个性化效果，可按需修改 `name`、`interests`、`known_topics`、`level`、`planning`（清醒时间、每日深度工作上限、运动窗口等）。
- **注意**：Track 1 明确要求范围是 **One user (a team member)**，所以最终 5 天连续评测请**固定由 1 名主测试成员**完成，避免不同人的打分混在一个 CSV 里。

---

## 四、项目总体下一步计划方案与分工建议

从当前“代码跑通”到“高分提交”，还剩 **4 个核心阶段**（核心瓶颈是 Module B 至少连续 **5 天** 打卡评测，请立刻启动）：

### 阶段 1：锁定主评测用户 + 配好定时晨报（Day 1，今天完成）
- **目标**：满足 Core 的“真实单用户 + 定时生成 Morning Brief”要求。
- **动作**：
  1. 选定 1 位主测试同学，在其电脑上配置好 `.env` 与真实本周作业任务（在 `Week plan (D)` 中编辑保存）。
  2. 配置系统定时任务每天早上自动跑 `scripts/run_brief.py`：
     - **Windows**：任务计划程序（Task Scheduler）每天 `07:30` 运行程序 `uv`，参数 `run python scripts/run_brief.py`，起始于项目目录。
     - **macOS / Linux**：`crontab -e` 添加 `30 7 * * * cd /path/to/personal-agent-fixed && /path/to/uv run python scripts/run_brief.py`。
  3. 保留连续多天自动生成的 `output/brief_YYYY-MM-DD.md` 和定时任务配置截图。

### 阶段 2：连续 ≥ 5 天真实使用与 B/C 人工评测（Day 1 – Day 5）
- **负责人**：主测试同学（每天 3 分钟）。
- **Module B（News 盲评）**：
  - 每天在 `📰 News (B)` 点击几条 `📖 Open / 👍 / ⏭️ / 👎`（积累个性化权重日志 `data/state/feedback.jsonl`）。
  - 每天完成底部 **Daily blind rating**（对比 Digest X vs Digest Y 并记录遗漏的重要新闻），点击 `Save today's rating` -> 写入 `eval/data/digest_ratings.csv`（至少满 **5 天**）。
- **Module C（Learn 相关性与新颖性打分）**：
  - 每天在 `🧠 Learn (C)` 对 3 条推荐勾选 `Relevant` / `New to me` 并保存 -> 写入 `eval/data/radar_ratings.csv`（5 天累计约 **15 条**，同时展示 `verified` 校验率）。

### 阶段 3：完成 C / D 的 Baseline 对比实验（Day 2 – Day 5，可并行）
- **负责人**：其他组员分工执行（无需等 5 天结束，随时可做）。
- **Module C Baseline（对比纯 LLM 幻觉率）**：
  1. 用普通 ChatGPT / Gemini 网页版新对话，按 `eval/check_links.py` 头部提示词索取 10 篇近期论文/模型/工具及链接。
  2. 将链接逐行存入 `eval/data/baseline_refs.txt`，运行：
     ```bash
     uv run python eval/check_links.py eval/data/baseline_refs.txt
     ```
  3. 对比“纯 LLM 的不存在/幻觉链接数” vs “我们 Agent 100% 校验真实率”。
- **Module D Baseline（对比纯 LLM 排程约束违规率）**：
  1. 运行我方评测：`uv run python eval/eval_planner.py`（当前已达 **30/30 零硬违规**、6/6 不可行周预警，结果输出至 `eval/results/planner_ours.csv`）。
  2. 导出对比题：`uv run python eval/eval_planner.py --export`（生成 `eval/baseline_prompts/*.txt`）。
  3. 将题目（可全跑 30 题，或每类抽样至少 2–3 题共 10–15 题并注明）发给纯 ChatGPT / Gemini，把返回的 JSON 存为 `eval/baseline_plans/<id>.json`。
  4. 运行统一规则检验：`uv run python eval/eval_planner.py --baseline eval/baseline_plans`，得到同一套 `check_plan()` 下的违规数对比表（`overloaded_day`、`after_deadline`、`exercise_skipped`、`overlap_event` 等）。

### 阶段 4：汇总报告、Demo 排练与最终提交（Day 6 – 截止日）
- **数据汇总**：运行 `uv run python eval/report_bc.py`，将 B、C、D 三份量化表格与案例截图整合进报告。
- **报告亮点与边界说明（务必写入）**：
  - **为什么用“代码排程 + 校验 + LLM 只做短文本与对话”**：零幻觉链接、零日期算术错、30/30 零硬约束违规。
  - **Human-in-the-loop 安全边界**：只读日历 + 勾选确认导出 `.ics` + Ask 仅提议任务需 Confirm。
  - **诚实记录 Failure Modes / Limitations**：Reddit 关闭自助 OAuth App（严格遵守 ToS 未违规爬虫）、NTU 邮箱禁用外部共享日历（采用标准 `.ics` 方案）、YouTube Data API v3 限制第三方频道字幕下载（区分 `[Transcript]` 与 `[Video description]`）。
- **Demo 流程排练（3–5 分钟）**：
  1. 展示 `☀️ Brief` 一屏晨报 + 定时生成的 `.md` 文件；
  2. 在 `📰 News (B)` 点击 `👍 / ⏭️` 现场演示排序实时变化；
  3. 在 `🧠 Learn (C)` 展示 LMArena 实时 SOTA 榜单、`✅ verified` 校验与 3 步学习路径；
  4. 在 `📅 Week plan (D)` 演示延期重排（`Re-plan`）与勾选确认导出 `.ics`；
  5. 在 `💬 Ask` 让 Agent 提议一个新任务，展示 `Confirm / Discard` 人工确认机制。
- **提交前安全自查**：打包前确认**不包含** `.env`、`.venv/`、`__pycache__/`；确认**包含** `eval/data/`、`eval/results/` 和演示报告所需素材。
