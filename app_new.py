from flask import Flask, request, jsonify, Response, render_template, redirect, session, send_from_directory
from flask_cors import CORS
from models import db, User, Conversation, File  # 这里已经导入了设定密码哈希和验证的方法了在user类中，后续直接调用即可
import os
import json
import asyncio
import secrets
from datetime import datetime
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from werkzeug.security import generate_password_hash, check_password_hash
# 导入自定义模块
from file_processor import process_uploaded_file, get_supported_file_types
from graph_builder import create_graph
from security_utils import get_session_user_id, safe_thread_id, safe_upload_filename

# --- Flask App 初始化 ---
app = Flask(__name__,
            static_folder='static',  # 指定静态文件目录
            template_folder='templates')  # 指定模板目录

#frontend_origin = "http://127.0.0.1:5000"#穿透以后该地址,或者改成"*"

def _cors_origins():
    configured = os.getenv("CORS_ORIGINS")
    if configured:
        return [origin.strip() for origin in configured.split(",") if origin.strip()]
    return [
        "http://localhost:5000",
        "http://127.0.0.1:5000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


# 配置CORS，允许Vue前端访问，跨域访问；
CORS(app, resources={
    r"/api/*": {"origins": _cors_origins(), "supports_credentials": True},
})
# 开启跨域接口，允许所有来源访问，就是当后端与前端的接口不一致时需要开启
# 这里的api接口就是后面写的一个个路由


# 设置密钥,用于session加密用户信息
app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE=os.getenv("SESSION_COOKIE_SAMESITE", "Lax"),
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true",
)
'''
session 就像字典，存取数据用 session['key'] = value，取数据用 session.get('key')
必须先设置 app.secret_key，保证数据安全
常用来保存用户登录状态，比如登录后 session['username'] = '张三'
退出登录时可以用 session.pop('username') 删除数据
'''

# --- 数据库配置 ---
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///chatbot.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)
'''
用flask配置数据库的第一步，还可以用mysql等
用 SQLite 数据库，文件名叫 chatbot.db。


初始化数据库对象 db（定义在 models.py）。
第二步就是定义数据模型，讲操作写在models.py
一般需要写“我的数据库里要有哪些表，每个表有哪些字段（列），每列是什么类型，有哪些约束条件。”，比如用户表，对话表，文件表等。
'''

# --- 上传目录 ---
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER  # app.config 是一个字典，用来存储配置信息

# --- 初始化数据库和Graph ---
'''
        应用上下文（Application Context）
        绑定到一个 Flask 应用（app）,因为可以会存在多个app需要确定好在哪一个，可以结合请求进行设置也可以在没有请求的前提下也可以进行设置
        存储整个应用生命周期的东西，比如 current_app、g、
        可以在没有 HTTP 请求时手动创建

        请求上下文（Request Context）
        绑定到一次 HTTP 请求
        存储本次请求的东西，比如 request、session
        必须在有应用上下文的前提下才能存在
        '''
with app.app_context():
    db.create_all()
'''
第三步
初始化数据库（建表）
第一次运行一个新项目时，数据库是空的，没有任何表（表就像 Excel 里的表格结构）。
为了能存数据，必须先初始化数据库

建完以后第四步就是对数据进行：增查删改操作
'''
graph = create_graph()


# --- 辅助函数 ---
def stream_event(event_type: str, data: dict):
    """格式化并返回一个Server-Sent Event"""
    return f"data: {json.dumps({'type': event_type, 'data': data}, ensure_ascii=False)}\n\n"


def api_current_user_id():
    user_id = get_session_user_id(session)
    if not user_id:
        return None, (jsonify({"error": "Authentication required"}), 401)
    return user_id, None


# --- 前端路由 ---
# API 接口就是前端（APP、网页）和后端服务器之间传递信息、做事情的 “约定好的通道”，前端通过它告诉服务器要做什么，服务器通过它返回结果。
# 通过路由既可以返回网络交互页面，也可以建设这种通道，让用户的交互动作可以发送到后端

# 将前端的路由和后端的路由进行绑定，前端发起的请求会经过API路由，然后再到对应的函数进行处理
# 若要新增登录注册页面这里从这里开始
# @app.route('/')
# def index():
#     """主页面，访问端口以后默认返回的页面"""
#     return render_template('index.html')

@app.route('/')
def every():
    return render_template('login.html')


@app.route("/login", methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        user = User.query.filter_by(email=email).first()  # 先通过用户输入的邮箱在数据库中查找

        if user and user.check_password(password):  # 再使用提前设定好的 check_password 验证密码
            session['email'] = user.email  # 统一用 email 作为 session key
            return redirect('/home', 301)
        # 这里的redirect返回的是路由路径，一般用于表单提交后的跳转
        # render_template则是渲染并返回 HTML 页面
        else:
            error_message = '账号或密码错误'
            return render_template('login.html', error_message=error_message)
    else:
        return render_template('login.html')


@app.route("/register", methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        password_checked = request.form.get('passwordChecked')

        if password != password_checked:
            error_message = '两次密码不符'
            return render_template('register.html', error_message=error_message)

        email_exists = User.query.filter_by(email=email).first()
        if email_exists:
            error_message = '该邮箱已被注册'
            return render_template('register.html', error_message=error_message)

        user_exists = User.query.filter_by(user_id=username).first()
        if user_exists:
            error_message = '用户名已被注册'
            return render_template('register.html', error_message=error_message)

        # 新建用户时使用 set_password 方法，并自动记录 registration_time ，往models的User类中传入密码，然后加密
        new_user = User(user_id=username, email=email, password=password)
        db.session.add(new_user)
        db.session.commit()

        session['email'] = email
        return redirect('/login', 301)
    else:
        return render_template('register.html')


@app.route("/home", methods=['GET', 'POST'])
def home():
    if 'email' not in session:
        return redirect('/login')  # 登录验证否则谁输入这个网页都会直接进入这个页面不用登录
    return render_template('index.html')


@app.route('/assets/<path:filename>')  # /assets/路径下所有的子孙文件名作为路由
def assets(filename):
    """Vue构建资源文件路由"""
    return send_from_directory('static/assets', filename)


'''
路由规则 @app.route('/assets/<path:filename>'),用户与页面进行交互的时候，会发送一个个请求，
但是vue的资源文件,就是通过vue架构实现的一些交互效果，都全被压缩到assets文件夹下，所以需要用这个路由来访问这些资源文件。
当浏览器请求路径以 /assets/ 开头时，会触发这个函数处理。

<path:filename> 是 Flask 的 URL 变量规则：path 表示允许包含斜杠（/）的路径，filename 则会接收 /assets/ 后面的完整路径字符串。
函数实现 send_from_directory('static/assets', filename)
send_from_directory 是 Flask 提供的工具函数，用于从指定目录中读取文件并返回给浏览器。
第一个参数 'static/assets' 是 Flask 后端存放静态资源的目录。
第二个参数 filename 是从 URL 中获取的具体文件名（比如 js/app.js）。
'''


# 和上面类似
@app.route('/favicon.ico')
def favicon():
    """图标文件路由"""
    return send_from_directory('static', 'favicon.ico')


# 处理 Vue Router 的历史模式路由，就是URL后面跟上具体的路由，比如/chat，/upload，/reset等
# 对应的是哈希模式的 URL 长这样：http://你的网站/#/home、http://你的网站/#/about，可以不用这个
@app.route('/<path:path>')
# /<path:path> 是 Flask 的路由匹配规则，表示匹配所有以 / 开头的路径（除了已被其他路由定义过的路径）
def catch_all(path):
    """捕获所有路由，返回 Vue 应用（用于支持前端路由）"""
    # 排除API路由，后端定义好的一些功能接口
    if path.startswith('api/') or path.startswith('chat') or path.startswith('upload') or \
            path.startswith('reset') or path.startswith('conversations') or path.startswith('threads') or \
            path.startswith('files') or path.startswith('supported_types'):
        return jsonify({"error": "API endpoint not found"}), 404
    # 登录保护（排除登录注册页），不然输入这些页面也会直接跳转到index页
    if 'email' not in session and path not in ('login', 'register'):
        return redirect('/login')
    return render_template('index.html')


# 当用以各种非规则路径访问浏览器的时候，返回index.html文件，让前端渲染出对应的页面


# --- API 路由 ---
# 由前端发起的请求，经过API接口通道，访问后端的接口程序
# 为了明确区分 “前端页面路径” 和 “后端接口路径”，后端接口路径一般都加上 /api 前缀

# @app.route('/api/chat', methods=['POST'])  # 添加 /api 前缀
# def chat():
#     data = request.get_json()
#     user_message = data.get('message', '').strip()
#     user_id = data.get('user_id', 'anonymous')
#     thread_id = data.get('thread_id', 'default')
#
#     if not user_message:
#         return jsonify({"error": "消息不能为空"}), 400
#
#     # 存储用户消息,将用户对话进行存储
#     with app.app_context():
#         db.session.add(Conversation(user_id=user_id, thread_id=thread_id, role='user', message=user_message))
#         db.session.commit()
#
#     def generate():
#         with app.app_context():
#             try:
#                 config = {
#                     "configurable": {
#                         "user_id": user_id,
#                         "thread_id": thread_id
#                     }
#                 }
#
#                 # 获取历史消息上下文（限制在最近10条），从数据库里查询
#                 recent_messages = Conversation.query.filter_by(
#                     user_id=user_id, thread_id=thread_id
#                 ).order_by(Conversation.created_at.desc()).limit(10).all()
#
#                 # 构建消息历史
#                 message_history = []
#                 for msg in reversed(recent_messages[:-1]):  # 排除刚刚添加的当前消息
#                     if msg.role == 'user':
#                         message_history.append(HumanMessage(content=msg.message))
#                     else:
#                         message_history.append(AIMessage(content=msg.message))
#
#                 # 添加当前消息
#                 message_history.append(HumanMessage(content=user_message))
#
#                 initial_state = {
#                     "messages": message_history,
#                     "context": {}
#                 }
#
#                 final_answer = ""  # 用于存储完整答案
#
#                 # 流式处理Graph的每一步
#                 for event in graph.stream(initial_state, config=config):
#                     for node_name, state_update in event.items():
#                         if node_name == "execute_retriever":
#                             yield stream_event("thought", {
#                                 "step": "本地检索",
#                                 "details": "正在从您上传的文件中查找相关信息...",
#                                 "node": node_name
#                             })
#
#                         elif node_name == "intelligent_router":
#                             yield stream_event("thought", {
#                                 "step": "智能决策",
#                                 "details": "分析本地知识是否足够，判断是否需要联网搜索...",
#                                 "node": node_name
#                             })
#
#                             # 检查是否调用了工具
#                             if "messages" in state_update and state_update["messages"]:
#                                 last_msg = state_update["messages"][-1]
#                                 if hasattr(last_msg, 'tool_calls') and last_msg.tool_calls:
#                                     tool_call = last_msg.tool_calls[0]
#                                     yield stream_event("tool_call", {
#                                         "name": tool_call['name'],
#                                         "args": tool_call.get('args', {}),
#                                         "reason": "本地知识不足，需要获取更多信息"
#                                     })
#                                 else:
#                                     yield stream_event("thought", {
#                                         "step": "决策结果",
#                                         "details": "本地知识库信息充足，无需额外搜索",
#                                         "node": node_name
#                                     })
#
#                         elif node_name == "execute_search":
#                             yield stream_event("thought", {
#                                 "step": "网络搜索",
#                                 "details": "正在搜索最新相关信息...",
#                                 "node": node_name
#                             })
#
#                             # 获取搜索结果
#                             if "messages" in state_update and state_update["messages"]:
#                                 tool_output_msg = state_update["messages"][-1]
#                                 if isinstance(tool_output_msg, ToolMessage):
#                                     content_preview = tool_output_msg.content[:200] + "..." if len(
#                                         tool_output_msg.content) > 200 else tool_output_msg.content
#                                     yield stream_event("tool_result", {
#                                         "name": "网络搜索",
#                                         "content": content_preview,
#                                         "source": "Tavily搜索引擎"
#                                     })
#
#                         elif node_name == "execute_playwright":
#                             yield stream_event("thought", {
#                                 "step": "浏览器自动化",
#                                 "details": "正在执行浏览器操作...",
#                                 "node": node_name
#                             })
#
#                             if "messages" in state_update and state_update["messages"]:
#                                 tool_output_msg = state_update["messages"][-1]
#                                 if isinstance(tool_output_msg, ToolMessage):
#                                     content_preview = tool_output_msg.content[:200] + "..." if len(
#                                         tool_output_msg.content) > 200 else tool_output_msg.content
#                                     yield stream_event("tool_result", {
#                                         "name": "浏览器自动化",
#                                         "content": content_preview,
#                                         "source": "Playwright"
#                                     })
#
#                         elif node_name == "summarize_context":
#                             yield stream_event("thought", {
#                                 "step": "信息整合",
#                                 "details": "正在整合本地知识和搜索结果，准备生成答案...",
#                                 "node": node_name
#                             })
#
#                         elif node_name == "generate_final_answer":
#                             yield stream_event("thought", {
#                                 "step": "生成答案",
#                                 "details": "基于整合的信息生成最终回答...",
#                                 "node": node_name
#                             })
#
#                             if "messages" in state_update and state_update["messages"]:
#                                 final_answer = state_update["messages"][-1].content
#
#                                 # 流式输出最终答案
#                                 chunk_size = 50
#                                 for i in range(0, len(final_answer), chunk_size):
#                                     yield stream_event("message_chunk", {
#                                         "content": final_answer[i:i + chunk_size]
#                                     })
#
#                 # 确保存储完整的AI回复
#                 if final_answer:
#                     db.session.add(
#                         Conversation(user_id=user_id, thread_id=thread_id, role='assistant', message=final_answer))
#                     db.session.commit()
#
#                 yield stream_event("end", {"message": "处理完成"})
#
#             except Exception as e:
#                 app.logger.error(f"聊天流处理错误: {e}", exc_info=True)
#                 yield stream_event("error", {"message": f"处理过程中出现错误: {str(e)}"})
#
#     return Response(generate(), mimetype='text/event-stream')


@app.route('/api/chat', methods=['POST'])
def chat():
    """
    处理聊天请求，支持流式响应。
    内部通过一个桥接函数来运行异步的 LangGraph 流程。
    """
    user_id, auth_error = api_current_user_id()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    user_message = data.get('message', '').strip()
    # 从 session 中获取 user_id (email)，如果前端没有传，则使用 session
    thread_id = safe_thread_id(data.get('thread_id'))

    if not user_message:
        return jsonify({"error": "消息不能为空"}), 400

    # 存储用户消息
    with app.app_context():
        db.session.add(Conversation(user_id=user_id, thread_id=thread_id, role='user', message=user_message))
        db.session.commit()

    def run_async_in_thread(async_gen):
        """
        在一个新的事件循环中运行异步生成器，并同步地获取其结果。
        这是连接同步Flask和异步LangGraph的关键桥梁。
        """
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            # 获取异步生成器的迭代器
            gen_iterator = async_gen.__aiter__()
            while True:
                try:
                    # 在事件循环中运行一步，获取下一个 item
                    item = loop.run_until_complete(gen_iterator.__anext__())
                    yield item
                except StopAsyncIteration:
                    # 异步生成器正常结束
                    break
        finally:
            # 确保事件循环被关闭
            loop.close()

    def generate():
        """
        这是一个同步生成器，它包装了整个聊天处理流程，
        并使用 run_async_in_thread 来驱动异步的 graph。
        """
        with app.app_context():
            try:
                config = {
                    "configurable": {
                        "user_id": user_id,
                        "thread_id": thread_id
                    }
                }

                # 从数据库获取历史消息
                recent_messages = Conversation.query.filter_by(
                    user_id=user_id, thread_id=thread_id
                ).order_by(Conversation.created_at.desc()).limit(10).all()

                # 构建 LangChain 格式的消息历史
                message_history = []
                for msg in reversed(recent_messages[:-1]):  # 排除刚刚添加的当前用户消息
                    if msg.role == 'user':
                        message_history.append(HumanMessage(content=msg.message))
                    else:
                        message_history.append(AIMessage(content=msg.message))

                # 添加当前用户消息
                message_history.append(HumanMessage(content=user_message))

                initial_state = {
                    "messages": message_history,
                    "context": {}
                }

                final_answer = ""  # 用于在最后存储完整的AI回复

                # 创建异步的 graph 生成器实例
                async_graph_generator = graph.astream(initial_state, config=config)

                # 使用桥接函数来同步地迭代异步生成器
                for event in run_async_in_thread(async_graph_generator):
                    # --- 内部的事件处理逻辑保持完全不变 ---
                    for node_name, state_update in event.items():
                        if node_name == "execute_retriever":
                            yield stream_event("thought", {
                                "step": "本地检索",
                                "details": "正在从您上传的文件中查找相关信息...",
                                "node": node_name
                            })

                        elif node_name == "intelligent_router":
                            yield stream_event("thought", {
                                "step": "智能决策",
                                "details": "分析本地知识是否足够，判断是否需要联网搜索...",
                                "node": node_name
                            })
                            if "messages" in state_update and state_update["messages"]:
                                last_msg = state_update["messages"][-1]
                                if hasattr(last_msg, 'tool_calls') and last_msg.tool_calls:
                                    tool_call = last_msg.tool_calls[0]
                                    yield stream_event("tool_call", {
                                        "name": tool_call['name'],
                                        "args": tool_call.get('args', {}),
                                        "reason": "本地知识不足，需要获取更多信息"
                                    })
                                else:
                                    yield stream_event("thought", {
                                        "step": "决策结果",
                                        "details": "本地知识库信息充足，无需额外搜索",
                                        "node": node_name
                                    })

                        elif node_name == "execute_search":
                            yield stream_event("thought", {
                                "step": "网络搜索",
                                "details": "正在搜索最新相关信息...",
                                "node": node_name
                            })
                            if "messages" in state_update and state_update["messages"]:
                                tool_output_msg = state_update["messages"][-1]
                                if isinstance(tool_output_msg, ToolMessage):
                                    content_preview = tool_output_msg.content[:200] + "..."
                                    yield stream_event("tool_result", {
                                        "name": "网络搜索",
                                        "content": content_preview,
                                        "source": "Tavily搜索引擎"
                                    })

                        elif node_name == "summarize_context":
                            yield stream_event("thought", {
                                "step": "信息整合",
                                "details": "正在整合本地知识和搜索结果，准备生成答案...",
                                "node": node_name
                            })

                        elif node_name == "generate_final_answer":
                            yield stream_event("thought", {
                                "step": "生成答案",
                                "details": "基于整合的信息生成最终回答...",
                                "node": node_name
                            })
                            if "messages" in state_update and state_update["messages"]:
                                final_answer = state_update["messages"][-1].content
                                # 流式输出最终答案的每个小块
                                chunk_size = 50
                                for i in range(0, len(final_answer), chunk_size):
                                    yield stream_event("message_chunk", {
                                        "content": final_answer[i:i + chunk_size]
                                    })

                # 流程结束后，存储完整的AI回复到数据库
                if final_answer:
                    db.session.add(
                        Conversation(user_id=user_id, thread_id=thread_id, role='assistant', message=final_answer))
                    db.session.commit()

                # 发送结束信号
                yield stream_event("end", {"message": "处理完成"})

            except Exception as e:
                app.logger.error(f"聊天流处理错误: {e}", exc_info=True)
                yield stream_event("error", {"message": f"处理过程中出现错误: {str(e)}"})

    # 返回一个流式响应
    return Response(generate(), mimetype='text/event-stream')


@app.route('/api/upload', methods=['POST'])  # 添加 /api 前缀
def upload_file():
    user_id, auth_error = api_current_user_id()
    if auth_error:
        return auth_error

    if 'file' not in request.files:
        return jsonify({"error": "没有文件部分"}), 400  # 检查请求中是否包含文件

    files = request.files.getlist('file')  # 获取文件列表，可以允许多个文件上传
    supported_types = get_supported_file_types()  # 支持的文件类型
    results = []
    errors = []

    for file in files:
        if file.filename == '':
            errors.append("未选择文件")
            continue

        # filename = secure_filename(file.filename)# 安全处理文件名（过滤特殊字符，防止路径遍历攻击），只能处理英文文件名，需要改一下源码
        original_filename = os.path.basename(file.filename.replace("\\", "/"))
        filename, save_path = safe_upload_filename(file.filename, app.config['UPLOAD_FOLDER'])
        file_extension = os.path.splitext(filename)[1].lower()  # 获取文件扩展名（小写，如.pdf、.txt）

        if file_extension not in supported_types:  # 判断拓展名是否在支持的类型列表中
            errors.append(f"不支持的文件类型: {file_extension} for {filename}")
            continue

        file.save(save_path)
        # 无论是否支持都存储下来

        try:
            result_message = process_uploaded_file(save_path)  # 处理文件，自动存储到向量库当中
            # 再把处理结果存储到数据库
            db.session.add(File(user_id=user_id, filename=original_filename, filepath=save_path))  # 做用户和文件的关联
            db.session.commit()
            results.append({
                "message": f"文件 '{original_filename}' 上传并处理成功！",
                "details": result_message
            })  # 把内容存储到结果之中
        except Exception as e:
            errors.append(f"处理文件 {filename} 失败: {str(e)}")

    if errors:
        # 若有错误，返回错误列表、成功结果和支持的文件类型
        # 状态码：若完全无成功结果则返回400，否则返回200（部分成功）
        return jsonify(
            {"errors": errors, "results": results, "supported_types": supported_types}), 400 if not results else 200
    # 无错误时，返回成功结果和支持的文件类型
    return jsonify({"results": results, "supported_types": supported_types})


@app.route('/api/reset', methods=['POST'])  # 重置对话，这里是删除所有对话记录，重新开始，需要修改一下逻辑
def reset_conversation():
    user_id, auth_error = api_current_user_id()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    thread_id = safe_thread_id(data.get('thread_id'))
    Conversation.query.filter_by(user_id=user_id, thread_id=thread_id).delete()
    db.session.commit()
    return jsonify({"message": "对话已重置"})


@app.route('/api/conversations', methods=['GET'])  # 添加 /api 前缀
def get_conversations():
    user_id, auth_error = api_current_user_id()
    if auth_error:
        return auth_error

    thread_id = safe_thread_id(request.args.get('thread_id'))
    messages = Conversation.query.filter_by(user_id=user_id, thread_id=thread_id).all()
    return jsonify([{
        "role": m.role,
        "message": m.message,
        "timestamp": m.created_at.isoformat()
    } for m in messages])


@app.route('/api/threads', methods=['GET'])
def get_threads():
    user_id, auth_error = api_current_user_id()
    if auth_error:
        return auth_error

    threads = db.session.query(Conversation.thread_id,
                               db.func.min(Conversation.message).label('title'),
                               db.func.max(Conversation.created_at).label('timestamp')) \
        .filter_by(user_id=user_id) \
        .group_by(Conversation.thread_id) \
        .all()
    result = []
    for thread in threads:
        result.append({
            "id": thread.thread_id,
            "title": thread.title[:50] + "..." if len(thread.title) > 50 else thread.title,
            "timestamp": thread.timestamp.isoformat()
        })
    return jsonify(result)


@app.route('/api/files', methods=['GET'])
def get_files():
    user_id, auth_error = api_current_user_id()
    if auth_error:
        return auth_error

    files = File.query.filter_by(user_id=user_id).all()
    return jsonify([{
        "id": f.id,
        "filename": f.filename,
        "uploaded_at": f.uploaded_at.isoformat()
    } for f in files])


# 这个是查询用户上传的文件列表，可以用来展示 “我的文件” 列表

@app.route('/api/me', methods=['GET'])
def get_current_user():
    user_id = get_session_user_id(session)
    if not user_id:
        return jsonify({"authenticated": False}), 401
    return jsonify({"authenticated": True, "user_id": user_id})


@app.route('/api/supported_types', methods=['GET'])  # 添加 /api 前缀
def get_supported_types():
    """返回支持的文件类型"""
    return jsonify({
        "supported_types": get_supported_file_types(),
        "message": "当前支持的文件类型"
    })


@app.route("/api/change-password", methods=["POST"])
def change_password():
    user_id, auth_error = api_current_user_id()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    current_password = data.get("current_password")
    new_password = data.get("new_password")

    if not current_password or not new_password:
        return jsonify({"error": "缺少必要参数"}), 400

    user = User.query.filter_by(email=user_id).first()

    if not user or not user.check_password(current_password):
        return jsonify({"error": "当前密码不正确"}), 401

    user.set_password(new_password)
    db.session.commit()

    return jsonify({"message": "密码修改成功"}), 200


@app.route("/api/logout", methods=["POST"])
def logout():
    session.pop("email", None)  # 清除会话中的 email
    if not session.get("email"):  # 如果session中没有email，则说明已经退出登录,并返回登录界面
        return jsonify({"message": "已成功退出登录"}), 200
    return render_template('login.html')


'''
有了这个接口后，前端可以在用户选择文件之前就调用 /api/supported_types，获取支持的类型（比如 [".pdf", ".docx", ".txt"]），然后：
在页面上明确提示用户 “当前支持上传这些格式的文件”；
当用户选择了不支持的文件时，前端可以直接拦截（比如弹窗提示），根本不发送上传请求。否则哪怕上传不支持的文件也会提示报错
'''

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)

