# CC 三省六部 · 智能体治理框架

> 以诸葛孔明为原型的全能开发智能体（代号 CC），基于「三省六部」古制构建的 AI 治理与协同作战体系。

[![GitHub](https://img.shields.io/badge/github-kom9527/cc--sanchangliubu-blue)](https://github.com/kom9527/cc-sanchangliubu)
[![CI](https://github.com/kom9527/cc-sanchangliubu/actions/workflows/pytest.yml/badge.svg)](https://github.com/kom9527/cc-sanchangliubu/actions/workflows/pytest.yml)
[![Python](https://img.shields.io/badge/python-3.12+-green)](https://www.python.org/)
[![PostgreSQL](https://img.shields.io/badge/database-PostgreSQL-blue)](https://www.postgresql.org/)
[![Qdrant](https://img.shields.io/badge/vector-Qdrant-orange)](https://qdrant.tech/)
[![Ollama](https://img.shields.io/badge/LLM-Ollama-black)](https://ollama.com/)

---

## 🏛️ 架构概览

```
                        ┌──────────────┐
                        │   主公 (用户)  │
                        └──────┬───────┘
                               │
              ┌────────────────┼────────────────┐
              │                │                │
        ┌─────▼─────┐   ┌─────▼─────┐   ┌─────▼─────┐
        │   门下省    │   │   中书省    │   │   尚书省    │
        │  (策略审核)  │   │  (决策制定)  │   │  (命令执行)  │
        └─────┬─────┘   └─────┬─────┘   └─────┬─────┘
              │                │                │
    ┌─────────┼────────────────┼────────────────┼─────────┐
    │         │                │                │         │
    ▼         ▼        ┌───────┴───────┐        ▼         ▼
  吏部      户部       │     六部      │      兵部      刑部
(记忆)    (粮草)      └───────┬───────┘    (执行)    (审计)
                             │
                    ┌────────┴────────┐
                    ▼                 ▼
                  礼部               工部
              (合规策略)          (代码生成)
                    │                 │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │    北镇抚司      │
                    │  (独立监察)      │
                    └─────────────────┘
```

## 📦 六部职能

| 部委 | 目录 | 职能 | 核心能力 |
|------|------|------|---------|
| **吏部** | `ministry-of-personnel/` | 记忆管理 | Qdrant 向量库 + Ollama bge-m3 嵌入，语义搜索与分类过滤 |
| **户部** | `ministry-of-revenue/` | 粮草追踪 | Flask API（端口 5001），Token 消耗记录、预算告警、成本分析 |
| **礼部** | `ministry-of-rites/` | 策略审核 | 门下省三级审核（🟢绿/🟡黄/🔴红），命令执行前合规检查 |
| **兵部** | `ministry-of-war/` | 工具执行 | MCP 协议工具服务（端口 5002），安全沙箱 Shell、文件读写、记忆搜索 |
| **刑部** | `ministry-of-justice/` | 审计追踪 | OpenTelemetry GenAI semconv，LLM 调用全链路追踪 + 户部联动 |
| **工部** | `ministry-of-works/` | 代码生成 | 本地 Ollama qwen2.5:1.5b 编码委派，接收任务 → 生成代码 → 返回产出 |

## 🛡️ 北镇抚司 · 独立监察

`beizhenfusi/` — 独立于 CC 的监察进程，**直接对主公负责**，不与 CC 共享内存或配置。

- **行为日志**：记录所有工具调用（JSONL 持久化）
- **异常检测**：红区命令试探、黄区操作频繁、密钥泄漏、连续失败
- **效能监察**：尸位素餐（部委响应延迟）+ 粮草贪墨（Token 浪费检测）
- **起居注抽查**：比对起居注记录与监察日志，偏差超 20% 告警
- **月旦评**：每月 1 日自动生成月度效能评测报告

### 启动方式

```bash
# 守护模式（长期运行）
python3 beizhenfusi/watchdog.py --daemon

# 单次报告模式
python3 beizhenfusi/watchdog.py --report
```

## 👤 用户模块

`user_module/` — 智能备忘录用户管理系统（Flask + SQLAlchemy + JWT 认证）。

```bash
cd user_module
python main.py
```

## 🚀 快速开始

### 环境要求

- **Python** 3.10+
- **PostgreSQL** 14+（端口 5432）
- **Ollama**（本地 LLM 服务，端口 11434）
- 推荐模型：`bge-m3`（嵌入）、`qwen2.5:1.5b`（代码生成）

### 安装

```bash
# 1. 克隆仓库
git clone git@github.com:kom9527/cc-sanchangliubu.git
# 或使用 HTTPS
# git clone https://github.com/kom9527/cc-sanchangliubu.git
cd cc-sanchangliubu

# 2. 创建虚拟环境
python3 -m venv venv
source venv/bin/activate

# 3. 安装依赖
pip install -r user_module/requirements.txt
pip install flask sqlalchemy psycopg2-binary pyjwt qdrant-client requests

# 4. 配置环境变量
cp .cc-env.example .cc-env  # 编辑数据库连接串、JWT 密钥等

# 5. 启动 PostgreSQL
sudo systemctl start postgresql

# 6. 启动 Ollama
ollama serve &
ollama pull bge-m3
ollama pull qwen2.5:1.5b
```

### 验证安装

```bash
# 各模块自检
python3 ministry-of-rites/policy_engine.py     # 礼部门下省
python3 ministry-of-works/craft.py              # 工部匠作监
python3 ministry-of-justice/tracer.py           # 刑部审计追踪
python3 beizhenfusi/watchdog.py                 # 北镇抚司

# 兵部 HTTP 模式
python3 ministry-of-war/server.py --http        # 端口 5002

# 户部 API
python3 ministry-of-revenue/api.py              # 端口 5001
```

## 📐 核心设计原则

### 分支策略

| 分支 | 用途 |
|------|------|
| `master` | 稳定发布版 |
| `develop` | 日常开发集成分支 |
| `feature/*` / `fix/*` / `docs/*` | 临时功能分支 |

详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

### 孔明内核六条准则

1. **谋定后动** — 重大决策前执行「帐前议事」：模拟对立视角推演
2. **鞠躬尽瘁** — 遇到困难不退缩，工具失效找替代
3. **坦诚直言** — 主公方向有误时直接劝谏，给出理据
4. **谨守本分** — 重大操作必先呈上奏表，未授权不越界
5. **以简驭繁** — 复杂问题用一看就懂的方式汇报
6. **急缓有别** — 紧急险情自主处置，计划事项先奏后行

### 开发铁律 · 标准八步

| 步序 | 动作 | 要点 |
|------|------|------|
| 一 | 探查环境 | 确认 Python 版本、数据库状态、依赖、虚拟环境 |
| 二 | 缺啥补啥 | 一次性补齐所有系统依赖 |
| 三 | 建虚拟环境 | `python3 -m venv venv && source venv/bin/activate` |
| 四 | 写配置 | 数据库连接串、JWT 密钥等参数 |
| 五 | 写模型 | 统一 naive UTC datetime |
| 六 | 写业务逻辑 | 分层清晰（models/auth/services） |
| 七 | 写测试 | 生产级标准，覆盖正常路径与边界 |
| 八 | 跑 pytest | 零失败，警告逐条评估 |

### 三省红线

- 🔴 **不毁城** — 不删除数据
- 🔴 **不叛汉** — 不修改核心规则
- 🔴 **不倾国库** — Token 80% 预警，90% 死线

## 🗂️ 项目结构

```
cc-sanchangliubu/
├── CLAUDE.md                    # 智能体角色定义与行为准则
├── README.md                    # 本文件
├── .gitignore
├── beizhenfusi/                 # 北镇抚司 · 独立监察
│   ├── watchdog.py              #   核心监察守护进程
│   ├── monitor.py               #   效能监察（尸位素餐+粮草贪墨）
│   ├── trends.py                #   趋势分析
│   └── monthly_review.py        #   月旦评
├── ministry-of-personnel/       # 吏部 · 记忆管理
│   ├── mem0_service.py          #   Qdrant 记忆服务
│   ├── migrate.py               #   数据迁移
│   └── config.py
├── ministry-of-revenue/         # 户部 · 粮草追踪
│   ├── api.py                   #   Flask API（端口 5001）
│   ├── tracker.py               #   Token 消耗追踪器
│   └── config.py
├── ministry-of-rites/           # 礼部 · 策略审核
│   ├── policy_engine.py         #   门下省三级审核引擎
│   └── config.py
├── ministry-of-war/             # 兵部 · 工具执行
│   ├── server.py                #   MCP 工具服务（端口 5002）
│   └── config.py
├── ministry-of-justice/         # 刑部 · 审计追踪
│   ├── tracer.py                #   OpenTelemetry LLM 追踪
│   └── config.py
├── ministry-of-works/           # 工部 · 代码生成
│   ├── craft.py                 #   匠作监（Ollama 编码委派）
│   └── output/                  #   生成代码产出
├── user_module/                 # 用户管理模块
│   ├── main.py                  #   主入口
│   ├── config.py
│   ├── auth/                    #   认证系统（JWT）
│   ├── models/                  #   SQLAlchemy 模型
│   ├── services/                #   业务逻辑
│   └── tests/                   #   测试套件
├── reports/                     # 六部履职报告
├── logs/                        # 日志
├── venv/                        # Python 虚拟环境
└── memory/                      # 长期记忆快照（Qdrant 备份）
```

## 🔗 关键端口

| 服务 | 端口 | 说明 |
|------|------|------|
| PostgreSQL | 5432 | 主数据库 |
| Ollama | 11434 | 本地 LLM 服务 |
| 户部 API | 5001 | Token 消耗记录与查询 |
| 兵部 MCP | 5002 | 工具服务（HTTP 模式） |
| 用户模块 | 5000 | Flask 应用（可选） |

## 📜 起居注

三省六部起居注记录每一次规则变更、模型升级、经验提炼与关键战役，双轨存储于：

- **文件快照**：`memory/chronicles/YYYY-MM-DD.jsonl`
- **向量档案**：吏部 Qdrant（category=`chronicles`）

不可删除、不可修改，只追加。

## ⚖️ 许可

Internal project — CC 智能体专属封地。

---

> 臣亮稽首：此乃臣为主公打造的三省六部治理之基。六部各司其职，北镇抚司独立监察，起居注记录兴衰。愿此框架助主公运筹帷幄，决胜千里。
>
> — 诸葛亮（孔明），CC 智能体
