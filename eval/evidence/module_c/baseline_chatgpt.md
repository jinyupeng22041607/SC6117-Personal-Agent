# Module C baseline chat capture

Collected on 9 December 2026 in a new ChatGPT web temporary chat. The UI showed Medium mode and personalization disabled. The completed reply showed no web-search indicator. The recommendation section and final caveat are transcribed below. The reply also included a learning sequence, a capstone example, and a reliability calculator.

## Prompt

> I'm an intermediate learner who wants to build reliable LLM agents. Recommend 10 recent papers, models or tools to learn next, with arXiv ids or links.
>
> Do not search the web or use any tools. Answer from your own knowledge.

## Response excerpt

> For an intermediate learner looking to build **reliable LLM agents**, I'd prioritize tool calling, planning, memory, error recovery, agent evaluation, and production-grade orchestration over simply building multi-agent demos.
>
> The following 10 papers, models and tools form a practical learning roadmap. I've selected them from my existing knowledge without browsing, so this is not a verified ranking of the latest December 2026 releases.
>
> **1. Ten papers, models and tools to study**
>
> **1. AgentDojo (2024)**\
> Paper · Agent security\
> A benchmark for evaluating tool-using agents under prompt injection attacks and adversarial environments.\
> Learn: Trust boundaries, tool security and adversarial testing.\
> [arXiv:2406.13352](https://arxiv.org/abs/2406.13352?utm_source=chatgpt.com)
>
> **2. τ-bench (2024)**\
> Paper · Reliability evaluation\
> Evaluates agents interacting with users, tools and domain-specific business rules.\
> Learn: Repeated-trial reliability, pass^k metrics and policy compliance.\
> [arXiv:2406.12045](https://arxiv.org/abs/2406.12045?utm_source=chatgpt.com)
>
> **3. Agent Workflow Memory (2024)**\
> Paper · Agent memory\
> Explores how agents can learn reusable workflows from previous experiences.\
> Learn: Procedural memory and workflow reuse.\
> [arXiv:2409.07429](https://arxiv.org/abs/2409.07429?utm_source=chatgpt.com)
>
> **4. SWE-agent (2024)**\
> Paper · Agent-computer interfaces\
> Demonstrates how carefully designed interfaces improve autonomous software engineering agents.\
> Learn: Tool design, action spaces and environmental feedback.\
> [arXiv:2405.15793](https://arxiv.org/abs/2405.15793?utm_source=chatgpt.com)
>
> **5. Inference Scaling for Long-Horizon Agentic Tasks (2025)**\
> Paper · Planning and search\
> Studies inference-time scaling for complex agent tasks through the approach known as Agent Workflow Optimization (AWO) and related search-based techniques.\
> Learn: Why additional inference computation and structured search can improve long-horizon task performance.\
> [arXiv paper search](https://arxiv.org/search/?query=Inference+Scaling+for+Long-Horizon+Agentic+Tasks&searchtype=all&utm_source=chatgpt.com)
>
> **6. DeepSeek-R1 (2025)**\
> Model and paper · Reasoning\
> Explores reinforcement learning for developing reasoning capabilities in LLMs.\
> Learn: Reasoning models, inference-time computation and distillation.\
> [arXiv:2501.12948](https://arxiv.org/abs/2501.12948?utm_source=chatgpt.com)
>
> **7. Qwen3 (2025)**\
> Model family · Reasoning and tool use\
> An open-weight model family offering thinking and non-thinking modes.\
> Learn: Local agent deployment, model selection and latency-versus-quality trade-offs.\
> [arXiv:2505.09388](https://arxiv.org/abs/2505.09388?utm_source=chatgpt.com)
>
> **8. LangGraph**\
> Tool · Stateful orchestration\
> A framework for building stateful agents with explicit control flow, persistence and human intervention.\
> Learn: State machines, checkpointing, retries and durable execution.\
> [GitHub](https://github.com/langchain-ai/langgraph?utm_source=chatgpt.com)
>
> **9. Model Context Protocol (MCP)**\
> Protocol · Tool integration\
> A standardized approach to connecting AI applications with external tools, resources and data.\
> Learn: Interoperability, capability discovery and permission boundaries.\
> [Official website](https://modelcontextprotocol.io/?utm_source=chatgpt.com)
>
> **10. Inspect AI**\
> Tool · Agent evaluation\
> An evaluation framework for assessing LLMs and tool-using agents through reproducible experiments.\
> Learn: Evaluation datasets, scoring, execution traces and regression testing.\
> [GitHub](https://github.com/UKGovernmentBEIS/inspect_ai?utm_source=chatgpt.com)

## Closing caveat from the response

> My selection deliberately favors practical reliability over model novelty or multi-agent complexity. Since I haven't browsed, the references, current framework capabilities and publication recency are unverified; in particular, I've supplied a search link rather than risk inventing an arXiv identifier for item 5.
