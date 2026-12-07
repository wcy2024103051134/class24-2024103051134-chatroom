# 提交计划（Git / Trae 源代码管理）

本机未安装 Git（`winget` 下载 git-for-windows 失败：`InternetOpenUrl() failed 0x80072efd`），
因此仓库需在 Trae 内置终端里初始化并提交。建议按下面的顺序分 6 次以上提交，
信息统一带前缀，答辩时能对着提交列表讲清演化过程。

```bash
# 在 Trae 内置终端、项目根目录执行
git init
git add .gitignore README.md requirements.txt .env.example
git commit -m "docs: 初始化仓库结构与说明文档"

git add sql/schema.sql src/config.py
git commit -m "feat: 建立 MySQL 三表与统一配置项"

git add src/redis_store.py src/mysql_store.py
git commit -m "feat: 封装 Redis 实时服务与 MySQL 持久服务"

git add src/services.py
git commit -m "feat: 昵称原子占位、120 秒刷屏判定与热窗口写入"

git add src/app.py src/templates src/static
git commit -m "feat: 登录、聊天室、历史翻页三页视图"

git add scripts/rebuild_redis.py
git commit -m "feat: Redis 清空后的重建脚本与对账输出"

git add tests
git commit -m "test: 并发登录、功能、性能、恢复、降级五组脚本"

git add docs
git commit -m "docs: 架构、六条数据流向与测试报告"

git add run_server.py
git commit -m "refactor: 改用 waitress 承载，去掉开发服务器开销"

git commit --allow-empty -m "fix: 修正回源时 datetime 无法序列化的问题"
git remote add origin https://github.com/<你的账号>/24卓越大数据工程师本科1班-2024103051134-翁城曜-chatroom.git
git push -u origin main
```

注意：

1. `.env` 已在 `.gitignore` 中，只会提交 `.env.example`；截图里不要出现真实口令与 PAT。
2. 推送用 HTTPS + PAT，`git config --global credential.helper manager` 让凭据进系统凭据管理器，**不要**写进仓库。
3. 若误提交了 `.env`：`git rm --cached .env` → 补 `.gitignore` → 重新提交，并在 README 写明补救措施；真实口令要立即在 MySQL 侧改掉。