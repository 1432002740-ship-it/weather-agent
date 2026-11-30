# 天气小助手 · Agent 入门项目

一个能真正跑起来的最小 Agent：输入城市名，它会**自己决定**去查天气接口，拿到真实数据后生成穿衣、出行建议，并在网页上渲染成一张天气卡片。

写给零基础的人：不需要先学完 LangChain 和 FastAPI 才能动手，跟着下面的步骤走一遍，比看十篇教程有用。

```
用户问："杭州今天穿什么？"
        │
        ▼
   FastAPI 接收请求  ──►  LangChain Agent
                              │  判断：需要天气数据
                              ▼
                        调用 query_weather 工具
                              │  HTTP
                              ▼
                     Open-Meteo 免费天气接口
                              │  返回温度/降水/风力
                              ▼
                        规则引擎生成建议（不含模型）
                              │
                              ▼
                     模型组织成自然语言回答
                              │
        ◄─────────────────────┘
   网页显示文字 + 天气卡片
```

---

## 这个项目能学到什么

| 知识点 | 在项目里的位置 |
| --- | --- |
| FastAPI 写接口、请求体校验 | `app/main.py` |
| LangChain 工具调用（Tool Calling） | `app/agent.py` |
| 什么是 Agent、为什么需要循环 | `app/agent.py` 的 `AgentExecutor` |
| 分层设计：数据层 / 规则层 / 表达层 | `weather.py` → `advice.py` → `agent.py` |
| 调第三方 HTTP 接口、错误处理 | `app/weather.py` |
| 多轮对话上下文怎么带 | `app/agent.py` 的 `chat_history` |
| 单元测试、mock 网络请求 | `tests/` |
| Git + GitHub 完整流程 | 本文最后两节 |

---

## 目录结构

```
天气助手/
├─ app/
│  ├─ config.py     配置集中管理，从 .env 读密钥
│  ├─ weather.py    天气数据层：地理编码 + 预报，只返回数据
│  ├─ advice.py     规则层：根据数据算建议，纯函数、无网络、可测试
│  ├─ agent.py      Agent 层：定义工具、拼提示词、跑对话
│  └─ main.py       FastAPI 入口：网页 + 3 个接口
├─ static/
│  └─ index.html    前端页面（原生 HTML/CSS/JS，不依赖框架）
├─ tests/
│  ├─ test_advice.py   建议规则测试
│  └─ test_weather.py  天气解析测试（mock 掉网络）
├─ requirements.txt
├─ .env.example     配置模板，复制成 .env 后填自己的 key
├─ .gitignore       保证 .env 和虚拟环境不会上传
└─ .github/workflows/test.yml   推代码自动跑测试
```

**为什么分这么多文件？** 因为出问题时你能立刻定位：
天气查不到 → `weather.py`；建议不合理 → `advice.py`；回答跑偏 → `agent.py`。
全塞进一个文件的新手项目，第二周自己都看不懂。

---

## 快速开始

> **Windows 用户看到这里就够了**：双击 `set-key.bat` 粘贴 API Key，再双击 `start.bat`，浏览器会自动打开。
> 下面 1~3 步是它背后实际做的事，出错时再回来看。

### 0. 准备

需要 Python 3.10 以上（`python --version` 检查）。没有的话去 https://www.python.org/downloads/ 装，Windows 安装时**务必勾选 Add Python to PATH**。

### 1. 装依赖

Windows（PowerShell 或 CMD）：

```powershell
cd 天气助手
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

macOS / Linux：

```bash
cd 天气助手
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> 看到命令行前面出现 `(.venv)` 就成功了。以后每次开新终端，都要先执行一次激活命令。

### 2. 配置大模型

复制配置模板：

```powershell
copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux
```

用记事本打开 `.env`，填上 key。推荐 DeepSeek，注册送额度、国内直连：

| 服务商 | 地址 | 模型名 | 备注 |
| --- | --- | --- | --- |
| DeepSeek | https://platform.deepseek.com | `deepseek-chat` | 便宜，推荐 |
| 阿里通义 | https://bailian.console.aliyun.com | `qwen-plus` | 有免费额度 |
| 智谱 GLM | https://open.bigmodel.cn | `glm-4-flash` | 该模型免费 |
| OpenAI | https://platform.openai.com | `gpt-4o-mini` | 需外网 |

三家国内服务都提供「OpenAI 兼容接口」，所以代码完全一样，只改 `LLM_BASE_URL` 和 `LLM_MODEL`。

### 3. 启动

```bash
uvicorn app.main:app --reload
```

打开 http://127.0.0.1:8000 ，输入「杭州今天穿什么」试试。

`--reload` 表示改代码后自动重启，开发时一直开着。按 `Ctrl+C` 停止。

### 4. 跑测试

```bash
pytest -q
```

应该看到 `12 passed`。测试不联网、不花钱，随时可以跑。

---

## 接口说明

启动后可以打开 http://127.0.0.1:8000/docs ，FastAPI 自动生成了可交互的接口文档，能直接在网页上点「Try it out」发请求。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 服务状态、模型是否配置好 |
| POST | `/api/chat` | 主接口，走 Agent |
| POST | `/api/weather` | 直接查天气，不经过模型 |

调试顺序很重要：**先用 `/api/weather` 确认天气通了，再测 `/api/chat`**。这样能立刻分清是天气接口的问题还是模型的问题。

```bash
curl -X POST http://127.0.0.1:8000/api/weather ^
  -H "Content-Type: application/json" ^
  -d "{\"city\":\"杭州\",\"days\":3}"
```

Windows CMD 用 `^` 换行，PowerShell 用反引号，macOS 用 `\`。嫌麻烦就直接用 `/docs` 页面。

---

## 常见问题

**`'uvicorn' 不是内部或外部命令`**
虚拟环境没激活，回到第 1 步执行 `.venv\Scripts\activate`。

**网页显示「未配置模型」**
`.env` 没创建，或者 key 没填，或者填完没重启服务。

**`401 Invalid API key`**
key 复制错了（多了空格），或者 `LLM_BASE_URL` 和服务商不匹配。DeepSeek 的地址必须是 `https://api.deepseek.com/v1`。

**`404 model not found`**
`LLM_MODEL` 写错。DeepSeek 用 `deepseek-chat`，不是 `deepseek`。

**天气查不到**
城市名换更常见的写法。接口对「朝阳区」这种区级名字支持不好，用「北京」；「吉林 长春」这种带省份的写法也可以。

**改了代码没反应**
启动时没加 `--reload`，或者浏览器缓存。强制刷新 Ctrl+F5。

---

## 上传到 GitHub（从零开始）

### 第一步：在本地提交

先确认 Git 装了：`git --version`。没装去 https://git-scm.com/downloads 。

```bash
cd 天气助手

# 初始化仓库（只需执行一次）
git init

# 配置身份（只需执行一次，换成你自己的）
git config --global user.name "你的名字"
git config --global user.email "你的邮箱"

# 看一眼将要提交什么
git status

# 全部加入暂存区
git add .

# 确认 .env 不在列表里！这一步千万别跳过
git status

# 提交
git commit -m "feat: 天气小助手 Agent 入门项目"
```

`git status` 输出里如果出现了 `.env`，说明 `.gitignore` 没生效，**先不要提交**，检查文件名是不是写成了 `.gitignore.txt`。

### 第二步：在 GitHub 建仓库

1. 注册/登录 https://github.com
2. 右上角 `+` → `New repository`
3. Repository name 填 `weather-agent`
4. 选 `Public`（公开）或 `Private`（私有）
5. **不要**勾选 Add a README / .gitignore / license，本地已经有了
6. 点 `Create repository`

### 第三步：推上去

创建完页面会显示仓库地址，复制 HTTPS 那条，然后：

```bash
# 关联远程仓库，把地址换成你自己的
git remote add origin https://github.com/你的用户名/weather-agent.git

# 主分支改名为 main（Git 新版默认可能是 master）
git branch -M main

# 推送
git push -u origin main
```

第一次推送会弹窗要求登录。**密码位置要填 Personal Access Token，不是账号密码**：

GitHub 头像 → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token → 勾选 `repo` → 生成后复制那串 `ghp_xxx`，粘贴到密码框。

推送成功后刷新仓库页面就能看到代码了。

### 第四步：日常更新

改完代码后，三步走：

```bash
git add .
git commit -m "fix: 修正早晚温差建议"
git push
```

### 常见报错

| 报错 | 原因与解决 |
| --- | --- |
| `remote origin already exists` | 已经关联过了。改地址：`git remote set-url origin 新地址` |
| `Authentication failed` | 密码框要填 Token 不是密码，见上面第三步 |
| `failed to push some refs` | 远程有你本地没有的提交，先 `git pull --rebase origin main` |
| `src refspec main does not match any` | 还没 commit，先 `git add .` 和 `git commit` |
| 推送很慢/超时 | 网络问题，多试几次，或用 SSH 方式（进阶） |

---

## 部署上线（可选）

本地跑通就够交作业了。想让别人也能访问，最省事的是 Render：

1. 把代码推到 GitHub（上面已完成）
2. 注册 https://render.com ，用 GitHub 账号登录
3. `New` → `Web Service` → 选你的仓库
4. Build Command 填 `pip install -r requirements.txt`
5. Start Command 填 `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
6. 在 `Environment` 里加三个变量：`LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`
7. 点 Deploy，等两三分钟

**注意**：`.env` 不会上传，线上配置一律走平台的环境变量，这是标准做法。

---

## 可以继续做的功能

按难度排序，每一个都能单独练手：

1. **加缓存**：同一个城市 10 分钟内不重复请求接口（学 `functools.lru_cache` 或字典缓存）
2. **加空气质量**：Open-Meteo 有独立的空气质量接口，多一个工具
3. **加定位**：浏览器 `navigator.geolocation` 拿到经纬度，直接查当前位置
4. **加历史**：把对话存到 SQLite，刷新页面不丢（学数据库）
5. **换前端框架**：用 Vue/React 重写 `index.html`
6. **加流式输出**：模型边生成边显示，用 FastAPI 的 `StreamingResponse`（进阶）

---

## 数据来源

天气与地理编码数据来自 [Open-Meteo](https://open-meteo.com/)，免费、无需注册。
非商业用途免费，商用请查看其许可条款。

## License

MIT
