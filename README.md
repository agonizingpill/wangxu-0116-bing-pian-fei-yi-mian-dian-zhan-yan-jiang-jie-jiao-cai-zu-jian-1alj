# 饼片

饼片帮非遗面点展演台准备开台、动作、收台三个阶段的教材和讲解出处。系统在时间预算、教师资格、授权页和观众级别范围内组合教材，优先考虑现场曾选用且已经独立见证的片段。

## 本地操作

    python3 -m app demo
    python3 -m unittest
    python3 -m app seed
    python3 -m app call pack-issue --role operator --body '{"station":"STATION-OPEN","code":"PACK-LOCAL"}'
    python3 -m app call pack-inspect --role viewer --body '{"pack":"PACK-LOCAL"}'

demo 使用临时数据库，复现一次出包、冻结历史样本、拒绝迟报和接受有效曝光。示例教材、来源和展演均为虚拟记录。正常运行会保留 SQLite WAL 状态。教学台操作见 [教材与现场](docs/bench.md)，数据口径见 [见证与样本](docs/evidence.md)。

## 服务

    docker compose up -d --build --wait
    docker compose exec -T api python3 -m app seed
    curl -fsS http://127.0.0.1:18715/health
    docker compose exec -T api python3 -m unittest

使用 Python 3.11.2。通过 POST /session 取得角色会话。读者查看教材当前许可，执行员管理台位与现场事件，管理员复核授权、讲解资格和样本版本。接口通用规则见 [HTTP](docs/http.md)。
