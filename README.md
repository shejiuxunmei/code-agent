# Code Agent Learning Project

这是一个从零搭出来的最小版 code agent，目标不是一开始就做复杂，而是先把最核心的链路跑通：

- 本地模型连接
- 多轮消息上下文
- 工具调用循环
- 受限工作区内的文件读写 / 搜索 / 命令执行

默认按 LM Studio 的 OpenAI 兼容接口来接，因此你本地跑的 `qwen3.5 35b-a3b` 可以直接作为后端模型。

## 目录结构

```text
.
├── .gitignore
├── .env.example
├── pyproject.toml
├── README.md
├── src
│   └── code_agent
│       ├── __init__.py
│       ├── __main__.py
│       ├── agent.py
│       ├── client.py
│       ├── config.py
│       └── tools.py
└── tests
    ├── test_agent.py
    └── test_tools.py
```

## 先做了什么

这个版本已经包含：

- 一个可运行的 CLI
- 一个可持续多轮对话的 agent session
- 一个基于 OpenAI tool calling 的执行循环
- 六个核心工具：
  - `list_directory`
  - `read_file`
  - `search_text`
  - `write_file`
  - `replace_text`
  - `run_command`
- 工作区路径保护，防止工具越出项目目录
- 一个 `doctor` 命令，用来检查 LM Studio 连接和模型名

## 快速开始

1. 创建虚拟环境并安装依赖

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

2. 准备环境变量

```bash
cp .env.example .env
```

然后至少填这几个值：

```env
CODE_AGENT_BASE_URL=http://127.0.0.1:1234/v1
CODE_AGENT_API_KEY=lm-studio
CODE_AGENT_MODEL=你的 LM Studio 当前加载的模型 ID
```

如果你不确定模型 ID，先跑：

```bash
python -m code_agent doctor
```

它会列出当前服务暴露出来的模型名。

3. 启动交互模式

```bash
python -m code_agent chat
```

或者单次执行一个任务：

```bash
python -m code_agent chat "先列出当前目录，再告诉我这个项目下一步该补什么"
```

## 设计说明

### 为什么先用 OpenAI tool calling

因为 LM Studio 提供 OpenAI 兼容接口，这样你可以把“agent 的核心逻辑”放在：

- prompt 怎么设计
- 工具 schema 怎么设计
- 工具结果怎么截断
- 工具调用循环怎么收敛

而不是一开始就被 HTTP 细节和协议差异拖住。

### 为什么只做这几类工具

这是最小闭环：

- `list_directory` 让模型先观察项目结构
- `read_file` / `search_text` 让模型能定位代码
- `write_file` / `replace_text` 让模型能改代码
- `run_command` 让模型能执行测试和脚本

只要这套链路通了，后面你再加：

- AST 级编辑
- patch 工具
- git 工具
- 测试总结
- 长时记忆 / 任务分解

都会顺很多。

## 常用命令

检查连通性：

```bash
python -m code_agent doctor
```

进入 REPL：

```bash
python -m code_agent chat
```

单次执行：

```bash
python -m code_agent chat "读取 README，并总结当前 agent 架构"
```

## 下一步建议

如果你是“学习目的”，建议按这个顺序继续扩展：

1. 先理解 `agent.py` 里的消息循环
2. 再理解 `tools.py` 的 schema 和实际执行怎么绑定
3. 然后给 `run_command` 加白名单或审批策略
4. 最后再做任务拆解、记忆、补丁式编辑

## 已知限制

- 本地模型的工具调用稳定性，取决于模型本身和提示词质量
- `write_file` 目前是整文件写入，不是 patch 级修改
- `run_command` 已限制在工作区内执行，但仍然属于高权限工具
- 当前没有加入对超长对话的摘要压缩

如果你愿意，下一步我可以继续把它升级成：

- 支持 patch 编辑的版本
- 支持任务计划 / 执行 / 验证三阶段的版本
- 支持简单 TUI 界面的版本
