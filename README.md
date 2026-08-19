# wx-content-rss

每天读取你选定的微信公众号 RSS，只把未推送过的最新文章发送到飞书群。

这个项目有意不直接实现微信爬虫。微信公众号列表与正文采集需要登录态，并持续受到风控策略影响；这里把成熟项目生成的 RSS 当作稳定边界，专注于可靠的消费、去重和通知。

## 运行链路

```text
we-mp-rss / WeRSS / Wechat2RSS / 其他 RSS
                 ↓
         拉取并解析 RSS/Atom
                 ↓
       时间窗口过滤 + SQLite 去重
                 ↓
      分批生成飞书交互式消息卡片
                 ↓
      成功后记录状态，失败不吞文章
```

## 参考项目与取舍

- [rachelos/we-mp-rss](https://github.com/rachelos/we-mp-rss)：首选开源上游；提供 Web 管理、多个采集模式、定时更新和标准 RSS，适合自托管。
- [letuswerss/werss](https://github.com/letuswerss/werss)：参考了其“采集任务与通知任务解耦”的结构。
- [ttttmr/Wechat2RSS](https://github.com/ttttmr/Wechat2RSS)：服务维护活跃并提供标准 feed API，但核心采集镜像需要授权，不作为本仓库依赖。

本仓库没有复制上述项目代码，只通过标准 RSS/Atom 协议与它们集成。

## 1. 准备公众号 RSS

推荐自托管 `we-mp-rss`：

```bash
docker run -d --name we-mp-rss -p 8001:8001 \
  -v "$(pwd)/werss-data:/app/data" \
  ghcr.io/rachelos/we-mp-rss:latest
```

访问 `http://localhost:8001`，按上游界面完成微信授权并添加公众号，然后复制各公众号的 RSS 地址。也可以直接使用已有的 Wechat2RSS 或其他服务生成的 feed URL。

> 微信授权、Cookie 与风控由上游采集服务负责。本脚本不会读取你的微信凭证。

## 2. 配置飞书机器人

在目标飞书群的“群机器人”中添加自定义机器人，复制 Webhook。建议开启签名校验。

```bash
cp .env.example .env
cp config.example.yaml config.yaml
```

把真实 Webhook 和可选签名密钥写入 `.env`：

```dotenv
FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/你的值
FEISHU_SECRET=你的签名密钥
```

编辑 `config.yaml`，每个公众号填写一个 RSS 地址并设置 `enabled: true`：

```yaml
sources:
  - id: account-a
    name: 公众号 A
    feed_url: http://你的-we-mp-rss:8001/rss/该公众号的-feed-id
    enabled: true
```

`id` 一旦投入使用就不要随意修改，因为它参与文章去重标识计算。

## 3. 本地验证

需要 Python 3.11+：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

wx-content-rss --config config.yaml check
wx-content-rss --config config.yaml run --dry-run
wx-content-rss --config config.yaml run
```

`--dry-run` 只在终端列出文章，不发送飞书，也不写入去重状态。正式首次运行最多发送每个公众号最近 36 小时内的 8 篇文章，这两个值可在配置中调整。

## 4. 每天定时运行

### Docker 常驻调度

`config.yaml` 中的 `schedule.time` 默认是北京时间 `08:30`：

```bash
docker compose up -d --build
docker compose logs -f
```

`.data/state.sqlite3` 会持久保存已经推送的文章。

### GitHub Actions

1. 将仓库推送到 GitHub，并提交真实的 `config.yaml`（其中不要写密码）。
2. 在仓库 `Settings → Secrets and variables → Actions` 添加 `FEISHU_WEBHOOK_URL` 和可选的 `FEISHU_SECRET`。
3. 启用 Actions；工作流默认每天北京时间 08:30 执行，也支持手动触发。

工作流通过 Actions Cache 保存 SQLite 去重状态。Cache 被清理时，时间窗口仍会限制补发范围，但可能发生一次重复推送。对“绝不重复”有硬要求时，应优先使用 Docker/cron 的持久卷方案。

### 系统 cron

也可每天直接调用一次：

```cron
30 8 * * * cd /absolute/path/wx_content_rss && .venv/bin/wx-content-rss --config config.yaml run >> .data/cron.log 2>&1
```

## 配置说明

- `max_age_hours`：只考虑最近多少小时的文章，默认 36，给每日任务留出延迟余量。
- `max_articles_per_source`：每个公众号单次最多纳入多少篇。
- `max_articles_per_message`：单张飞书卡片最多放多少篇，超出后自动分批。
- `state_retention_days`：已推送记录保留天数。
- `headers`：RSS 需要鉴权时可添加请求头；值支持 `${ENV_NAME}` 引用环境变量。
- 单个 RSS 失败不会阻止其他公众号推送；进程最终返回非零状态，并可额外发送异常卡片。

## 安全与合规

- `.env`、微信 Cookie、RSS token 都不要提交到 Git。
- 只采集你有权访问的内容，遵守公众号平台条款和内容版权要求。
- 建议只推送标题、摘要和原文链接；本项目不转存、重新发布文章全文或图片。

## 测试

```bash
pytest
ruff check .
```
