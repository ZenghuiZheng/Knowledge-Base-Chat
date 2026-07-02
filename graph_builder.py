#notebook里面不能直接运行异步操作
#异步加优化
import os
import json
import re
import asyncio
from typing import Annotated, Dict, Any, List, Set
from typing_extensions import TypedDict

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain.chat_models import init_chat_model
from langgraph.graph import StateGraph, START, END
from langchain_tavily import TavilySearch
from langchain_core.tools import tool
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch

from file_processor import get_vectorstore


# MCP工具配置，先尝试调用
try:
    from langchain_mcp_adapters.client import MultiServerMCPClient

    client = MultiServerMCPClient({
        "playwright": {
            "command": "npx",
            "args": ["@playwright/mcp@latest", "--headless"],
            "transport": "stdio",
        }
    })

    @tool("playwright", parse_docstring=True)
    def playwright(query: str) -> str:
        """调用 playwright MCP 工具处理问题。

        Args:
            query (str): 用户的查询内容。

        Returns:
            str: Playwright MCP 工具返回的结果。
        """
        result = client.call("playwright", query)
        return result


    HAS_PLAYWRIGHT = True
except ImportError:
    print("---INFO: Playwright MCP 工具不可用，跳过加载 ---")
    HAS_PLAYWRIGHT = False


# --- 1. 状态定义 ---
class State(TypedDict):
    """定义图（Graph）中流转的状态"""
    messages: Annotated[List[BaseMessage], lambda x, y: x + y]
    context: Annotated[Dict[str, Any], lambda x, y: {**x, **y}]

# --- 2. 初始化模型和工具 ---
load_dotenv()# 加载环境配置文件(.env)，没设置参数就是在同级路径下

API_KEY = os.getenv("API_KEY")
BASE_URL = os.getenv("API_BASE_URL")
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4.1")
MODEL_PROVIDER = os.getenv("MODEL_PROVIDER", "openai")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

os.environ["TAVILY_API_KEY"] = TAVILY_API_KEY

# 初始化大语言模型
llm = init_chat_model(
    MODEL_NAME,
    model_provider=MODEL_PROVIDER,
    temperature=0.3,
    base_url=BASE_URL,
    openai_api_key=API_KEY,
)

# 初始化网络搜索工具
search_tool = TavilySearch(max_results=8, description="当本地知识不足以回答问题时，进行网络搜索获取最新信息。")


# --- 3. 核心功能函数 ---

# 本地信息质量分析
def analyze_local_knowledge_quality(reranker_output: dict, user_question: str) -> Dict:
    """
    基于 Reranker 分数进行可靠的本地知识质量分析。
    这是一个纯CPU计算函数，无需异步。
    """
    analysis = {
        "max_rerank_score": 0.0,
        "avg_rerank_score": 0.0,
        "sufficient_docs_count": 0,
        "is_sufficient": False,
        "reasons": []
    }
    #设定初始化的值
    #提取reranker的输出结果
    docs_with_scores = reranker_output.get("reranked_docs", [])

    if not docs_with_scores:
        analysis["reasons"].append("本地知识库无相关内容")
        return analysis

    scores = [item['score'] for item in docs_with_scores]
    analysis["max_rerank_score"] = max(scores) if scores else 0.0
    analysis["avg_rerank_score"] = sum(scores) / len(scores) if scores else 0.0

    # Reranker分数阈值，需要根据经验微调
    HIGH_CONFIDENCE_THRESHOLD = 2.0
    MEDIUM_CONFIDENCE_THRESHOLD = 0.0
    # 最高分低于阈值时直接判断内容相关性极低
    if analysis["max_rerank_score"] < MEDIUM_CONFIDENCE_THRESHOLD:
        analysis["reasons"].append(f"内容与问题相关性极低 (最高分: {analysis['max_rerank_score']:.2f})")
    # 计算高质量报告数量，超过了设定的高阈值
    analysis["sufficient_docs_count"] = sum(1 for s in scores if s > HIGH_CONFIDENCE_THRESHOLD)
    if analysis["sufficient_docs_count"] == 0 and analysis["max_rerank_score"] >= MEDIUM_CONFIDENCE_THRESHOLD:
        analysis["reasons"].append("有相关内容，但信息可能不够充分或权威")
    # 高质量报告小于两个，判断内容可能不够全面
    elif analysis["sufficient_docs_count"] <=2 and analysis["max_rerank_score"] > HIGH_CONFIDENCE_THRESHOLD:
         analysis["reasons"].append("高质量信息源较少，可能不够全面")
    # 特定字符匹配
    time_keywords = {'最新', '现在', '今天', '目前', '最近', '新闻','当前','今年', '2024', '2025'}
    if any(keyword in user_question for keyword in time_keywords):
        analysis["reasons"].append("问题可能需要最新的实时信息")

    if analysis["sufficient_docs_count"] > 2 and "问题可能需要最新的实时信息" not in analysis["reasons"]:
        analysis["is_sufficient"] = True

    return analysis


# --- 4. LangGraph 节点定义 ---

@tool("retriever")
async def retriever(query: str) -> Dict:
    """
    (异步) 检索并重排文档，返回包含Reranker分数的结构化数据。
    """
    vectorstore = get_vectorstore()
    if vectorstore is None:
        return {"reranked_docs": [], "retrieved_text": "本地知识库未初始化或为空。"}

    try:
        # 在本地检索出20份语料
        retriever_instance = vectorstore.as_retriever(
            search_type="mmr",
            search_kwargs={"k": 20, "fetch_k": 50}
        )
        # 异步检索
        retrieved_docs = await retriever_instance.aget_relevant_documents(query)

        if not retrieved_docs:
            return {"reranked_docs": [], "retrieved_text": "本地知识库中没有找到相关信息。"}

        # 调用Reranker模型提取出较为精准的前10条
        try:
            reranker_tokenizer = AutoTokenizer.from_pretrained("./BAAI/bge-reranker-v2-m3")
            reranker_model = AutoModelForSequenceClassification.from_pretrained("./BAAI/bge-reranker-v2-m3")
            reranker_model.eval()
            pairs = [[query, doc.page_content] for doc in retrieved_docs]
            inputs = reranker_tokenizer(pairs, padding=True, truncation=True, return_tensors="pt", max_length=512)
            with torch.no_grad():
                logits = reranker_model(**inputs).logits.view(-1)
            scores = logits.cpu().tolist()#把输出的logits值作为相似度的标准
        except Exception as e:
            print(f"--- 警告: Reranker模型加载失败 ({e})。将使用随机分数进行模拟。 ---")
            scores = [torch.randn(1).item() * 4 for _ in retrieved_docs]

        reranked_data = sorted(zip(retrieved_docs, scores), key=lambda x: x[1], reverse=True)
        top_docs_reranked = reranked_data[:10]# 获取排序后前十的文件

        reranked_docs_for_analysis = []
        formatted_results_text = []
        for i, (doc, score) in enumerate(top_docs_reranked, 1):
            source = doc.metadata.get("source", "Unknown")
            content = doc.page_content.strip().replace("\n", " ")
            reranked_docs_for_analysis.append({"doc": doc.dict(), "score": score}) # .dict() for serialization
            formatted_results_text.append(
                f"【文档 {i}】\n来源: {source}\n相关性分数: {score:.4f}\n内容: {content[:300]}...\n"
            )

        return {
            "reranked_docs": reranked_docs_for_analysis,
            "retrieved_text": "\n".join(formatted_results_text)
        }

    except Exception as e:
        print(f"[错误] 检索过程中出错: {e}")
        return {"reranked_docs": [], "retrieved_text": f"检索过程中发生错误: {e}"}


async def execute_retriever(state: State) -> Dict[str, Any]:
    """(异步节点) 强制执行本地知识库检索"""
    print("--- 节点: execute_retriever ---")
    query = state["messages"][-1].content
    retrieved_output = await retriever.ainvoke({"query": query})
    return {"context": {"retriever": retrieved_output}}


async def intelligent_router(state: State) -> Dict[str, Any]:
    """(异步节点) 将质量分析报告交给LLM做最终决策"""
    print("--- 节点: intelligent_router ---")
    query = state["messages"][-1].content
    retriever_output = state["context"].get("retriever", {})
    retriever_text = retriever_output.get("retrieved_text", "")

    analysis = analyze_local_knowledge_quality(retriever_output, query)
    analysis_report = json.dumps(analysis, indent=2, ensure_ascii=False)
    print(f"--- 本地知识质量分析报告 ---\n{analysis_report}")

    router_llm = llm.bind_tools([search_tool])

    prompt = f"""你是一个智能工具路由专家。你的任务是根据一份【本地知识质量分析报告】和用户问题，判断是否需要调用外部工具（如网络搜索）来生成最佳答案。

        【用户问题】: "{query}"

        【本地知识质量分析报告】:
        ```json
        {analysis_report}
        ```
        【本地知识内容预览】:
        ---
        {retriever_text[:800]}...
        ---

        【决策指南】:
        1.  **解读报告**: 仔细阅读报告。`max_rerank_score` 是核心指标，越高越相关。`sufficient_docs_count` 表示高质量文档的数量。`reasons` 字段指出了本地知识的潜在风险。
        2.  **优先本地**: 如果报告显示 `is_sufficient: true`，意味着本地知识质量很高，你应该优先使用它。请直接回复 "本地知识充足，可以直接回答"。
        3.  **强制搜索**: 如果报告的 `reasons` 包含 "问题可能需要最新的实时信息" 或 "内容与问题相关性极低"，你【必须】调用 `tavily_search` 工具来获取外部信息。
        4.  **补充性搜索**: 如果报告的 `reasons` 包含 "信息可能不够充分" 或 "高质量信息源较少"，这意味着本地知识有一定价值但可能不完整。你需要判断：为了提供一个更全面、更权威的答案，进行网络搜索是否有价值？如果答案是肯定的，请调用 `tavily_search`。
        5.  **最终目标**: 你的最终目标是确保用户得到最准确、最完整的答案。不要拘泥于规则，做出最专业的判断。

        请根据以上信息进行判断。如果不需要工具，请严格按要求回复"本地知识充足，可以直接回答"。否则，请调用相应工具。"""

    response = await router_llm.ainvoke(prompt)

    if response.tool_calls:
        print(f"--- LLM决策: 调用工具 '{response.tool_calls[0]['name']}' ---")
    else:
        print(f"--- LLM决策: 本地知识充足 ---")
    return {"messages": [response]}


async def summarize_context(state: State) -> Dict[str, Any]:
    """(异步节点) 总结所有信息，形成精炼的上下文"""
    print("--- 节点: summarize_context ---")
    user_question = state["messages"][-1].content
    tool_content = ""
    for msg in reversed(state["messages"]):
        if isinstance(msg, ToolMessage):
            tool_content = msg.content
            break

    retriever_output = state['context'].get('retriever', {})
    local_knowledge = retriever_output.get('retrieved_text', '无本地知识')

    if tool_content:
        prompt = f"""请根据以下【本地知识】和【网络搜索结果】，为用户问题撰写一份综合性的回答草稿。

            【用户问题】: "{user_question}"

            【本地知识库信息】:
            ---
            {local_knowledge}
            ---

            【网络搜索结果】:
            ---
            {tool_content}
            ---

            【任务要求】:
            1.  **信息融合**: 不要简单罗列，要将两者信息有机地结合起来。如果信息有冲突，请指出冲突点。如果网络信息补充了本地知识，请明确说明。
            2.  **内容溯源**: 在生成的内容中，明确标注信息的来源。例如，来自本地知识的内容后标注 `[本地知识]`，来自网络搜索的内容后标注 `[网络搜索]`。而不是‘来自本地知识’+‘来自网络搜索的内容’[本地知识][网络搜索]
            3.  **聚焦问题**: 所有内容都应紧密围绕用户问题展开。

            请开始撰写回答草稿："""
    else:
        prompt = f"""基于本地知识库信息回答用户问题：

            用户问题: "{user_question}"

            本地知识库信息:
            {local_knowledge}

            请基于这些信息提供准确、详细的回答。如果信息不够完整，请诚实说明。

            回答准备："""

    response = await llm.ainvoke(prompt)
    return {"context": {"summary": response.content}}


async def generate_final_answer(state: State) -> Dict[str, Any]:
    """(异步节点) 根据总结好的上下文，生成最终的、面向用户的回答"""
    print("--- 节点: generate_final_answer ---")
    user_question = state["messages"][-1].content
    summary = state['context'].get('summary', '')

    prompt = f"""你是一个专业的AI助手。请基于以下准备好的信息，为用户提供清晰、详细的回答：
            用户问题: "{user_question}"

            准备好的回答材料:
            {summary}

            请遵循以下原则：
            1. 直接、准确地回答用户问题。
            2. 语言自然、友好，结构清晰，重点突出。
            3. 如果回答材料中包含了 `[本地知识]` 或 `[网络搜索]` 等溯源标签，请在最终回答中保留或以更自然的方式呈现它们（例如：“根据本地文档...而最新的网络搜索结果显示...”）。
            4. 保持诚实，如果信息不确定请说明。
            你的回答："""

    response = await llm.ainvoke(prompt)
    return {"messages": [response]}


# --- 5. Graph 构建 ---

# ToolNode 会自动处理工具的同步/异步调用
search_node = ToolNode([search_tool], name="execute_search")# 没有定义函数就调用内置的节点工具构建一个

def should_continue(state: State) -> str:
    """条件路由函数，判断是调用工具还是直接总结"""
    if isinstance(state["messages"][-1], AIMessage) and state["messages"][-1].tool_calls:
        return "execute_search"
    return "summarize_context"

def create_graph():
    """创建并编译LangGraph实例"""
    memory = MemorySaver()
    graph_builder = StateGraph(State)

    graph_builder.add_node("execute_retriever", execute_retriever)
    graph_builder.add_node("intelligent_router", intelligent_router)
    graph_builder.add_node("execute_search", search_node)
    graph_builder.add_node("summarize_context", summarize_context)
    graph_builder.add_node("generate_final_answer", generate_final_answer)

    graph_builder.add_edge(START, "execute_retriever")
    graph_builder.add_edge("execute_retriever", "intelligent_router")
    graph_builder.add_conditional_edges(
        # 添加条件边节点
        "intelligent_router",
        should_continue,
        {"execute_search": "execute_search", "summarize_context": "summarize_context"}
    )
    graph_builder.add_edge("execute_search", "summarize_context")
    graph_builder.add_edge("summarize_context", "generate_final_answer")
    graph_builder.add_edge("generate_final_answer", END)

    return graph_builder.compile(checkpointer=memory)# 对话记忆节点


# --- 6. 执行入口 ---

async def stream_graph_updates(graph, user_input: str, config: dict):
    """(异步生成器)异步执行图并流式返回更新"""
    initial_state = {"messages": [HumanMessage(content=user_input)], "context": {}}
    async for event in graph.astream(initial_state, config=config):
        yield event



async def main():
    """异步主函数，用于命令行交互测试"""
    print("AI 助理已启动。")
    graph = create_graph()
    session_id = "cli_session_123" # 为命令行会话设置一个固定ID
    config = {"configurable": {"thread_id": session_id}}

    while True:
        try:
            # 在异步函数中使用 to_thread 来运行同步的 input 函数，避免阻塞事件循环
            user_input = await asyncio.to_thread(input, "\n您: ")
            if user_input.lower() in ['exit', 'quit', '退出']:
                break

            print("AI: ...思考中...")
            final_answer = None

            async for event in stream_graph_updates(graph, user_input, config):
                if "generate_final_answer" in event:
                    final_answer_msg = event["generate_final_answer"]["messages"][-1]
                    final_answer = final_answer_msg.content

            if final_answer:
                print(f"\nAI: {final_answer}")

        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"\n[严重错误] 发生未处理的异常: {e}")

    print("\n再见！")


if __name__ == '__main__':
    asyncio.run(main())
