# 一个极简 Agent 是如何长出来的

<video src="./access/demo.mp4" controls style="width: 100%; max-width: 960px; border-radius: 12px;"></video>

这篇文章只回答一个问题：

> 一个最小可运行的 Agent，到底由哪些部分组成，它是如何工作的？

2026 年春节之后，Agent 很快从圈内话题变成了一个大众现象。OpenClaw、Claude Code、Codex 这些桌面端 Agent，让很多人第一次直观看到：大语言模型不只是聊天，它还可以查信息、调工具、写代码、修改文件，逐步接近“把一段工作自己做完”。

这很容易让人觉得 Agent 是某种极其复杂的新物种。但把这些系统拆开看，会发现它的底层并没有那么神秘。很多时候，所谓 Agent，本质上就是一个把大语言模型、工具、上下文和记忆组织起来的执行框架，也就是一个 `harness`。

这篇文章不从复杂框架写起，而是从一个最小、可运行、可解释的版本开始。

这个仓库里的 [`agent.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/agent.py)、[`llm.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/llm.py)、[`tool.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/tool.py)、[`prompt.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/prompt.py)、[`app.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/app.py)，就是这篇文章对应的真实代码。

## 背景

过去我们常把大语言模型理解成“一个特别会说话的模型”。你给它一句输入，它回你一句输出，看起来很聪明，但本质上还是单轮问答。

真正让 Agent 和普通聊天模型分开的一点在于：它不只是回答问题，而是围绕一个目标持续运行，必要时调用外部能力，再把结果带回推理过程。

换句话说：

- 模型是大脑
- tool 是手脚
- memory 是外挂存储
- loop 是把它们串起来的执行机制

只要这几个部件接好了，一个最小 Agent 就长出来了。

## 大语言模型的两个关键特性

先讲清楚大语言模型本身最关键的两点。

### 1. 上下文不是模型自己保存的

很多人第一次用 ChatGPT、Claude 之类的产品时，会天然以为模型“记住了”之前聊过的话。

实际上更接近真实情况的是：

- 每次发起请求时，外部系统会把之前的对话历史重新组织好
- 然后把这些内容再次发给模型
- 模型只是在当前这一轮输入里，看到了完整上下文

也就是说，对话式体验背后，始终有一个外部上下文管理层。

在这个项目里，这一层是 [`agent.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/agent.py) 和 [`app.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/app.py) 一起完成的：

- `app.py` 维护 UI 会话消息
- `agent.py` 只把真正需要送进模型的 `user/assistant` 文本消息拼成上下文

这也是为什么这个 demo 里专门把“UI 展示消息”和“真正喂给 LLM 的消息”分开。工具调用日志可以显示在界面上帮助理解过程，但没有必要全部再塞回模型。

### 2. Function Calling 是模型长出手脚的接口

第二个关键点，是 function calling。

现代大模型基本都支持一种机制：你可以告诉模型有哪些函数可用，每个函数叫什么名字、需要什么参数。模型在推理时可以选择直接回答，也可以返回一个结构化的工具调用请求。

这件事非常重要，因为它让模型真正有了调用外部能力的入口。

在这个项目里：

- tool 的定义在 [`tool.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/tool.py)
- model 的 function calling 接口在 [`llm.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/llm.py)
- tool 使用规则在 [`prompt.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/prompt.py)

所以可以把整个 tool 上下文理解成两部分：

1. schema：工具有哪些、参数是什么  
2. usage rules：在什么情况下应该调用哪个工具

这两部分都对模型很重要。只有 schema 而没有规则，模型容易乱用；只有规则而没有 schema，模型又根本不知道能调用什么。

## 一个最小 Agent 由哪些部分组成

如果刻意压缩复杂度，一个最小可运行 Agent，我认为只需要下面五块：

1. `llm.py`：模型调用层
2. `prompt.py`：行为约束层
3. `tool.py`：工具定义层
4. `agent.py`：执行循环
5. `app.py`：可视化界面

如果再抽象一点，也可以归纳成：

- LLM
- while loop
- Tool
- short-term memory
- long-term memory

复杂 Agent 系统通常也是在这个骨架之上继续长出来的，只不过后面会叠加 planner、多 Agent、权限系统、更复杂的状态机和更强的工具调度。但如果一开始就直接从这些抽象进入，很多人反而看不清最底层在发生什么。

如果把这个最小系统画成一张图，大致是这样：

![SimpleAgent 框架图](./access/framework.png)

这张图里最关键的是：

- `llm.py` 负责和模型说话
- `tool.py` 负责告诉模型“你有哪些手脚”
- `prompt.py` 负责告诉模型“什么时候该用这些手脚”
- `agent.py` 负责把这一切放进一个循环里
- `app.py` 负责把过程显式展示出来

Agent 并不是某一个神秘的大模块，而是这些部件协同之后形成的闭环。

## Agent 的基本大循环

如果要把整篇文章压缩成一段伪代码，我会写成这样：

![Agent 基本大循环](./access/loop.png)

```python
messages = system_prompt + conversation + [user_input]

while True:
    response = llm.generate(messages, tools=tool_schemas)

    if response is final_answer:
        return response

    if response asks for tool_call:
        tool_result = run_tool(...)
        messages.append(tool_call_message)
        messages.append(tool_result_message)
```

这就是最小 Agent 的心脏。

如果后面继续加：

- 定时任务
- 自主触发
- 长时运行
- 多阶段规划

那么系统会更像 OpenClaw、Claude Code 这类更强的 Agent。

但本质上，你还是在扩展这个 loop。

## 这个 SimpleAgent 框架

有了上面这个 loop 视角，再回来看代码结构就会清楚很多。这里更适合按“用户先看到什么，再往里走到系统内部”的顺序来理解。

### 1. `app.py`

用户最先接触到的是 [`app.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/app.py)，也就是这个 demo 的界面。

![UI 展示](./access/ui.png)

这个界面做的事情很直接：

- 左侧展示当前可用 tools、最近一次 tool 调用链和长期记忆
- 右侧展示地图结果与聊天过程

`app.py` 的作用，就是把 Agent 的内部过程变成一个可以直接观察的界面。

### 2. `agent.py`

界面背后真正驱动系统的是 [`agent.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/agent.py)。

它负责：

- 组织 messages
- 把 tool schemas 发给模型
- 执行 tool call
- 把 tool 结果写回上下文
- 驱动下一轮循环

它是整个系统真正的“心脏”，也是把 UI、模型和工具串起来的那一层。

### 3. `prompt.py`

当 `agent.py` 要把请求发给模型时，它会依赖 [`prompt.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/prompt.py) 来给出行为约束。

我没有在这里引入复杂 prompt framework，只做了最小拆分：

- `build_role_prompt()`
- `build_tool_usage_rules()`
- `build_system_prompt()`

这样结构上很清楚：角色与回答风格是一层，tool 使用规则是一层。这比把所有提示词都硬塞在 [`agent.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/agent.py) 里更适合写博客，也更适合后面继续扩展工具。

### 4. `tool.py`

再往下一层，是 [`tool.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/tool.py)。

它负责三件事：

- 定义 `Tool` 基类
- 定义 `ToolRegistry`
- 实现具体工具

当前这个 demo 里的工具大致分成三类：

- 时间工具：`get_current_time`
- 记忆工具：`save_memory`、`search_memory`
- 空间工具：`search_place`、`plan_route`、`get_weather`

这一层最关键的不是具体 API，而是它说明：

> 对 Agent loop 来说，时间工具、memory 工具和地图 API，本质上是同一类东西。

它们都是 tool。

如果我们把这套系统进一步装进机器人，再把运动、导航、操作等底层能力都封装成可调用的工具，那么它就会自然演化成一个很有意思的 Embodied AI 系统。

### 5. `llm.py`

最底层是 [`llm.py`](/media/dongsheng/PortableSSD/projects/spatial_ai/simple_agent/llm.py)，它负责统一模型调用接口。

它做了两件事：

- 如果配置了 `SIMPLE_AGENT_API_KEY`，就走真实的 Qwen-compatible chat completion
- 如果没有配置，就退回 `DemoLLM`

原因很简单：博客 demo 必须可以跑。即使没有真实 API Key，这个系统也应该能演示最小 loop、tool 调用和 memory 的机制。

## 能力演进

这个项目里，tool 的设计故意按“从最简单到真实世界”来展开。

这个顺序本身就是这篇文章想表达的东西：

- 先用 `get_current_time` 说明 function calling 是怎么工作的
- 再用 `save_memory` / `search_memory` 说明长期记忆如何作为 tool 接进 loop
- 最后接入高德地图 API，说明同一个 Agent 架构可以平滑升级到真实世界能力

也就是说，这个 demo 不是为了展示某一个特定工具，而是为了展示同一个 loop 如何承载不同类型的能力。

## 演示路径

如果你要自己跑这个 demo，最值得体验的三条链路是：

### 1. 时间能力

```text
现在几点了？
```

这里会调用 `get_current_time`。

### 2. 记忆能力

```text
记住：我叫小葡萄爸爸。
你还记得我吗？
```

这里会先调用 `save_memory`，然后再调用 `search_memory`。

### 3. 空间能力

```text
帮我规划成都到重庆的路线，再帮我看看重庆今天的天气如何？
```

这里会触发 `plan_route` 和 `get_weather`，并把结果同时显示在聊天区和地图区。

## 总结

回到最开始的问题：Agent 到底是什么？

看完这个最小 demo，我的答案很简单：

> Agent 不是一个神秘的新模型，而是一个把大语言模型、上下文、工具和记忆组织起来的循环系统。

模型负责推理，tool 负责能力，memory 负责状态，loop 负责把这一切串起来。

理解了这个最小闭环，再去看 OpenClaw、Claude Code、Codex 这些更复杂的系统，你会发现它们虽然工程上复杂很多，但底层精神其实是一样的。先把最小闭环看懂，比一开始就堆很多抽象更重要。

## Environment

如果需要启用真实 LLM 与高德工具，当前至少需要在 `simple_agent/.env` 中配置：

```text
# 简单智能体API Key: OpenAI or Qwen3.5-plus
SIMPLE_AGENT_API_KEY=XXX
SIMPLE_AGENT_MODEL=XXX
SIMPLE_AGENT_BASE_URL=XXX

# 高德地图API Key
AMAP_API_KEY=XXX

```
