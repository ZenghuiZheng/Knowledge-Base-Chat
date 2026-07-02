<template>
  <main v-if="authStatus === 'authenticated'" class="chat-shell">
    <aside class="sidebar" aria-label="会话与文件">
      <button class="primary-action" type="button" @click="newConversation">
        <Plus class="icon" />
        <span>新建对话</span>
      </button>

      <section class="panel-section">
        <div class="section-heading">
          <MessageCircle class="icon" />
          <h2>对话历史</h2>
        </div>
        <div class="chat-list">
          <button
            v-for="chat in chatHistory"
            :key="chat.id"
            type="button"
            class="chat-item"
            :class="{ active: currentChatId === chat.id }"
            @click="selectChat(chat.id)"
          >
            <span class="chat-title">{{ chat.title || '新的对话' }}</span>
            <span class="chat-date">{{ formatDate(chat.timestamp) }}</span>
          </button>
          <p v-if="chatHistory.length === 0" class="empty-copy">暂无历史会话</p>
        </div>
      </section>

      <section class="panel-section file-panel">
        <div class="section-heading">
          <FileText class="icon" />
          <h2>知识文件</h2>
        </div>
        <button class="secondary-action" type="button" @click="triggerFileUpload">
          <Upload class="icon" />
          <span>上传文件</span>
        </button>
        <input
          ref="fileInput"
          type="file"
          class="visually-hidden"
          accept=".txt,.pdf,.doc,.docx,.md,.csv,.html,.pptx,.xlsx"
          multiple
          @change="handleFileUpload"
        />
        <div class="file-list">
          <div v-for="file in uploadedFiles" :key="file.id" class="file-item">
            <FileText class="icon" />
            <span>{{ file.filename }}</span>
          </div>
          <p v-if="uploadedFiles.length === 0" class="empty-copy">上传文件后可用于本地检索</p>
        </div>
      </section>

      <footer class="sidebar-footer">
        <div class="account-chip">
          <User class="icon" />
          <span>{{ userId || '未登录' }}</span>
        </div>
        <button class="icon-button" type="button" title="用户设置" @click="openUserManagement">
          <Settings class="icon" />
        </button>
      </footer>
    </aside>

    <section class="workspace" aria-label="智能对话助手">
      <header class="chat-header">
        <div>
          <p class="eyebrow">AI 对话项目</p>
          <h1>智能对话助手</h1>
        </div>
        <button class="icon-button danger-quiet" type="button" title="重置当前对话" @click="resetConversation">
          <RotateCcw class="icon" />
        </button>
      </header>

      <div ref="messagesContainer" class="messages-container">
        <div v-if="messages.length === 0" class="empty-state">
          <MessageCircle class="empty-icon" />
          <h2>开始新对话</h2>
          <p>输入问题，或先上传文件让助手结合本地知识回答。</p>
        </div>

        <article
          v-for="message in messages"
          :key="message.id"
          class="message-row"
          :class="message.role"
        >
          <div class="avatar">
            <User v-if="message.role === 'user'" class="icon" />
            <Bot v-else class="icon" />
          </div>
          <div class="bubble">
            <p v-for="(line, index) in renderMessageLines(message.content)" :key="index">
              {{ line || '\u00A0' }}
            </p>
            <time>{{ formatTime(message.timestamp) }}</time>
          </div>
        </article>

        <section v-if="thinkingSteps.length > 0" class="thinking-process">
          <div class="thinking-header">
            <Brain class="icon" />
            <span>AI 思考过程</span>
          </div>
          <div class="thinking-steps">
            <div v-for="(step, index) in thinkingSteps" :key="index" class="thinking-step">
              <Search v-if="step.type === 'thought'" class="icon" />
              <Zap v-else-if="step.type === 'tool_call'" class="icon" />
              <CheckCircle v-else class="icon" />
              <div>
                <strong>{{ step.title }}</strong>
                <p>{{ step.details }}</p>
              </div>
            </div>
          </div>
        </section>

        <article v-if="isLoading" class="message-row assistant">
          <div class="avatar">
            <Bot class="icon" />
          </div>
          <div class="bubble loading-bubble">
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
            <p v-if="currentThinkingStep" class="current-thinking">{{ currentThinkingStep }}</p>
          </div>
        </article>
      </div>

      <form class="composer" @submit.prevent="sendMessage">
        <button class="icon-button" type="button" title="上传文件" @click="triggerFileUpload">
          <Paperclip class="icon" />
        </button>
        <textarea
          ref="messageInput"
          v-model="inputMessage"
          class="message-input"
          rows="1"
          placeholder="输入消息..."
          @keydown="handleKeyDown"
          @input="adjustTextareaHeight"
        ></textarea>
        <button class="send-button" type="submit" :disabled="!inputMessage.trim() || isLoading" title="发送消息">
          <Send class="icon" />
        </button>
      </form>
    </section>

    <div v-if="showUserManagement" class="modal-backdrop" @click="closeUserManagement">
      <section class="modal-content" aria-label="用户管理" @click.stop>
        <header class="modal-header">
          <h2>用户管理</h2>
          <button class="icon-button" type="button" title="关闭" @click="closeUserManagement">
            <X class="icon" />
          </button>
        </header>

        <form class="password-form" @submit.prevent="changePassword">
          <label>
            当前密码
            <input v-model="passwordForm.currentPassword" type="password" autocomplete="current-password" />
          </label>
          <label>
            新密码
            <input v-model="passwordForm.newPassword" type="password" autocomplete="new-password" />
          </label>
          <label>
            确认新密码
            <input v-model="passwordForm.confirmPassword" type="password" autocomplete="new-password" />
          </label>
          <p v-if="passwordError" class="error-message">{{ passwordError }}</p>
          <button class="primary-action" type="submit" :disabled="isChangingPassword">
            {{ isChangingPassword ? '修改中...' : '修改密码' }}
          </button>
        </form>

        <footer class="modal-footer">
          <label class="toggle-row">
            <input v-model="settings.showThinking" type="checkbox" />
            显示思考过程
          </label>
          <button class="secondary-action" type="button" @click="saveSettings">保存设置</button>
          <button class="danger-action" type="button" @click="logout">退出登录</button>
        </footer>
      </section>
    </div>
  </main>

  <main v-else class="auth-gate">
    <section class="auth-gate-panel">
      <Bot class="auth-gate-icon" />
      <p class="eyebrow">AI 对话项目</p>
      <h1>{{ authStatus === 'checking' ? '正在验证登录状态' : '请先登录' }}</h1>
      <p>
        {{
          authStatus === 'checking'
            ? '正在确认你的会话，请稍候。'
            : '当前浏览器没有有效登录会话，请回到登录页后再进入对话工作区。'
        }}
      </p>
      <button
        v-if="authStatus === 'anonymous'"
        class="primary-action"
        type="button"
        @click="goToLogin"
      >
        去登录
      </button>
    </section>
  </main>
</template>

<script>
import { nextTick, onMounted, reactive, ref, watch } from 'vue'
import axios from 'axios'
import {
  Bot,
  Brain,
  CheckCircle,
  FileText,
  MessageCircle,
  Paperclip,
  Plus,
  RotateCcw,
  Search,
  Send,
  Settings,
  Upload,
  User,
  X,
  Zap,
} from 'lucide-vue-next'

axios.defaults.withCredentials = true

const API_BASE =
  window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
    ? `${window.location.protocol}//${window.location.hostname}:5000`
    : `${window.location.protocol}//${window.location.hostname}`

export default {
  name: 'ChatInterface',
  components: {
    Bot,
    Brain,
    CheckCircle,
    FileText,
    MessageCircle,
    Paperclip,
    Plus,
    RotateCcw,
    Search,
    Send,
    Settings,
    Upload,
    User,
    X,
    Zap,
  },
  setup() {
    const inputMessage = ref('')
    const messages = ref([])
    const isLoading = ref(false)
    const messagesContainer = ref(null)
    const messageInput = ref(null)
    const fileInput = ref(null)
    const currentChatId = ref('default')
    const userId = ref('')
    const chatHistory = ref([])
    const uploadedFiles = ref([])
    const thinkingSteps = ref([])
    const currentThinkingStep = ref('')
    const showUserManagement = ref(false)
    const isChangingPassword = ref(false)
    const passwordError = ref('')
    const authStatus = ref('checking')

    const passwordForm = reactive({
      currentPassword: '',
      newPassword: '',
      confirmPassword: '',
    })

    const settings = reactive({
      showThinking: JSON.parse(localStorage.getItem('chatbot_show_thinking') || 'true'),
    })

    const renderMessageLines = (content) => String(content || '').split('\n')

    const getCurrentUserInfo = async () => {
      try {
        const response = await axios.get(`${API_BASE}/api/me`)
        return response.data.user_id || ''
      } catch (error) {
        console.error('获取当前用户失败:', error)
        return ''
      }
    }

    const goToLogin = () => {
      window.location.href = `${API_BASE}/login`
    }

    const openUserManagement = () => {
      showUserManagement.value = true
    }

    const closeUserManagement = () => {
      showUserManagement.value = false
      passwordError.value = ''
      passwordForm.currentPassword = ''
      passwordForm.newPassword = ''
      passwordForm.confirmPassword = ''
    }

    const changePassword = async () => {
      passwordError.value = ''

      if (!passwordForm.currentPassword || !passwordForm.newPassword || !passwordForm.confirmPassword) {
        passwordError.value = '请填写所有字段'
        return
      }

      if (passwordForm.newPassword !== passwordForm.confirmPassword) {
        passwordError.value = '新密码和确认密码不一致'
        return
      }

      if (passwordForm.newPassword.length < 8) {
        passwordError.value = '新密码长度至少为 8 位'
        return
      }

      isChangingPassword.value = true

      try {
        await axios.post(`${API_BASE}/api/change-password`, {
          current_password: passwordForm.currentPassword,
          new_password: passwordForm.newPassword,
        })
        closeUserManagement()
      } catch (error) {
        passwordError.value = error.response?.data?.error || '密码修改失败，请重试'
      } finally {
        isChangingPassword.value = false
      }
    }

    const saveSettings = () => {
      localStorage.setItem('chatbot_show_thinking', JSON.stringify(settings.showThinking))
      closeUserManagement()
    }

    const logout = async () => {
      try {
        await axios.post(`${API_BASE}/api/logout`)
      } catch (error) {
        console.error('退出登录失败:', error)
      } finally {
        window.location.href = '/login'
      }
    }

    const sendMessage = async () => {
      if (!inputMessage.value.trim() || isLoading.value) return

      const messageText = inputMessage.value.trim()
      messages.value.push({
        id: Date.now(),
        role: 'user',
        content: messageText,
        timestamp: new Date(),
      })

      inputMessage.value = ''
      isLoading.value = true
      thinkingSteps.value = []
      currentThinkingStep.value = ''

      if (messageInput.value) {
        messageInput.value.style.height = 'auto'
      }

      await scrollToBottom()

      const assistantMessage = {
        id: Date.now() + 1,
        role: 'assistant',
        content: '',
        timestamp: new Date(),
      }
      messages.value.push(assistantMessage)

      try {
        const response = await fetch(`${API_BASE}/api/chat`, {
          method: 'POST',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            message: messageText,
            thread_id: currentChatId.value,
          }),
        })

        if (!response.ok || !response.body) {
          throw new Error('网络请求失败')
        }

        const reader = response.body.getReader()
        const decoder = new TextDecoder()

        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          const chunk = decoder.decode(value, { stream: true })
          const lines = chunk.split('\n')

          for (const line of lines) {
            if (!line.startsWith('data: ')) continue

            try {
              const event = JSON.parse(line.slice(6))
              await handleStreamEvent(event, assistantMessage)
            } catch (error) {
              console.error('解析响应数据失败:', error)
            }
          }
        }
      } catch (error) {
        console.error('发送消息失败:', error)
        assistantMessage.content = '抱歉，发送消息时出现错误，请稍后重试。'
      } finally {
        isLoading.value = false
        currentThinkingStep.value = ''
        await scrollToBottom()
        await loadChatHistory()
      }
    }

    const handleStreamEvent = async (event, assistantMessage) => {
      if (event.type === 'thought' && settings.showThinking) {
        currentThinkingStep.value = event.data.details
        thinkingSteps.value.push({
          type: 'thought',
          title: event.data.step,
          details: event.data.details,
        })
      } else if (event.type === 'tool_call' && settings.showThinking) {
        thinkingSteps.value.push({
          type: 'tool_call',
          title: `调用工具: ${event.data.name}`,
          details: event.data.reason || '正在调用工具获取信息...',
        })
      } else if (event.type === 'tool_result' && settings.showThinking) {
        thinkingSteps.value.push({
          type: 'tool_result',
          title: `${event.data.name} 结果`,
          details: `从 ${event.data.source || '工具'} 获取到相关信息`,
        })
      } else if (event.type === 'message_chunk') {
        currentThinkingStep.value = ''
        assistantMessage.content += event.data.content
      } else if (event.type === 'error') {
        currentThinkingStep.value = ''
        assistantMessage.content = `抱歉，处理请求时出现错误：${event.data.message}`
      }

      await scrollToBottom()
    }

    const newConversation = () => {
      currentChatId.value = `chat_${Date.now()}`
      messages.value = []
      thinkingSteps.value = []
    }

    const selectChat = async (chatId) => {
      if (chatId === currentChatId.value) return

      currentChatId.value = chatId
      messages.value = []
      thinkingSteps.value = []

      try {
        const response = await axios.get(`${API_BASE}/api/conversations`, {
          params: {
            thread_id: chatId,
          },
        })

        messages.value = response.data.map((message, index) => ({
          id: index,
          role: message.role,
          content: message.message,
          timestamp: message.timestamp ? new Date(message.timestamp) : new Date(),
        }))
        await scrollToBottom()
      } catch (error) {
        console.error('加载对话历史失败:', error)
      }
    }

    const resetConversation = async () => {
      try {
        await axios.post(`${API_BASE}/api/reset`, {
          thread_id: currentChatId.value,
        })
        messages.value = []
        thinkingSteps.value = []
        await loadChatHistory()
      } catch (error) {
        console.error('重置对话失败:', error)
      }
    }

    const loadChatHistory = async () => {
      if (!userId.value) return

      try {
        const response = await axios.get(`${API_BASE}/api/threads`)
        chatHistory.value = response.data.map((thread) => ({
          id: thread.id,
          title: thread.title,
          timestamp: thread.timestamp,
        }))
      } catch (error) {
        console.error('加载对话历史失败:', error)
      }
    }

    const loadFiles = async () => {
      if (!userId.value) return

      try {
        const response = await axios.get(`${API_BASE}/api/files`)
        uploadedFiles.value = response.data
      } catch (error) {
        console.error('加载文件列表失败:', error)
      }
    }

    const triggerFileUpload = () => {
      fileInput.value?.click()
    }

    const handleFileUpload = async (event) => {
      const files = event.target.files
      if (!files || files.length === 0) return

      for (const file of files) {
        const formData = new FormData()
        formData.append('file', file)

        try {
          const response = await axios.post(`${API_BASE}/api/upload`, formData, {
            headers: {
              'Content-Type': 'multipart/form-data',
            },
          })

          for (const result of response.data.results || []) {
            messages.value.push({
              id: Date.now() + Math.random(),
              role: 'assistant',
              content: result.message + (result.details ? `\n\n${result.details}` : ''),
              timestamp: new Date(),
            })
          }

          for (const error of response.data.errors || []) {
            messages.value.push({
              id: Date.now() + Math.random(),
              role: 'assistant',
              content: `文件上传失败: ${error}`,
              timestamp: new Date(),
            })
          }

          await loadFiles()
          await scrollToBottom()
        } catch (error) {
          const errorMsg =
            error.response?.data?.errors?.join('; ') ||
            error.response?.data?.error ||
            '文件上传失败，请重试'

          messages.value.push({
            id: Date.now() + Math.random(),
            role: 'assistant',
            content: errorMsg,
            timestamp: new Date(),
          })
        }
      }

      event.target.value = ''
    }

    const handleKeyDown = (event) => {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault()
        sendMessage()
      }
    }

    const adjustTextareaHeight = () => {
      const textarea = messageInput.value
      if (!textarea) return
      textarea.style.height = 'auto'
      textarea.style.height = `${Math.min(textarea.scrollHeight, 140)}px`
    }

    const scrollToBottom = async () => {
      await nextTick()
      if (messagesContainer.value) {
        messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
      }
    }

    const formatDate = (timestamp) => {
      if (!timestamp) return ''
      const date = new Date(timestamp)
      const now = new Date()
      const diff = now.getTime() - date.getTime()

      if (diff < 24 * 60 * 60 * 1000) {
        return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      }
      return date.toLocaleDateString()
    }

    const formatTime = (date) => {
      const value = date instanceof Date ? date : new Date(date)
      return value.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    }

    watch(currentChatId, () => {
      loadChatHistory()
    })

    onMounted(async () => {
      userId.value = await getCurrentUserInfo()
      if (!userId.value) {
        authStatus.value = 'anonymous'
        return
      }

      authStatus.value = 'authenticated'
      await Promise.all([loadChatHistory(), loadFiles()])
      await scrollToBottom()
    })

    return {
      inputMessage,
      messages,
      isLoading,
      messagesContainer,
      messageInput,
      fileInput,
      currentChatId,
      userId,
      chatHistory,
      uploadedFiles,
      thinkingSteps,
      currentThinkingStep,
      showUserManagement,
      isChangingPassword,
      passwordError,
      authStatus,
      passwordForm,
      settings,
      renderMessageLines,
      goToLogin,
      openUserManagement,
      closeUserManagement,
      changePassword,
      saveSettings,
      logout,
      sendMessage,
      newConversation,
      selectChat,
      resetConversation,
      triggerFileUpload,
      handleFileUpload,
      handleKeyDown,
      adjustTextareaHeight,
      formatDate,
      formatTime,
    }
  },
}
</script>

<style scoped>
.chat-shell {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  height: 100vh;
  overflow: hidden;
  color: #15202b;
  background: #eef2f5;
}

.sidebar {
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
  padding: 18px;
  background: #17212b;
  color: #f7fafc;
  border-right: 1px solid rgba(255, 255, 255, 0.08);
}

.primary-action,
.secondary-action,
.danger-action,
.chat-item,
.icon-button,
.send-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border: 0;
  border-radius: 8px;
  font: inherit;
  cursor: pointer;
  transition:
    background 0.18s ease,
    border-color 0.18s ease,
    color 0.18s ease,
    transform 0.18s ease;
}

.primary-action {
  width: 100%;
  min-height: 44px;
  padding: 0 14px;
  color: #ffffff;
  background: #1f7a8c;
  font-weight: 700;
}

.primary-action:hover,
.send-button:hover:not(:disabled) {
  background: #176a7a;
}

.secondary-action {
  min-height: 40px;
  padding: 0 12px;
  color: #dbe7ee;
  background: #21303d;
  border: 1px solid #314657;
}

.secondary-action:hover {
  background: #293a49;
}

.danger-action {
  min-height: 40px;
  padding: 0 12px;
  color: #ffffff;
  background: #b42318;
}

.icon-button {
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  color: inherit;
  background: transparent;
  border: 1px solid #d8e0e6;
}

.sidebar .icon-button {
  border-color: #344859;
}

.icon-button:hover {
  background: rgba(31, 122, 140, 0.1);
  color: #1f7a8c;
}

.danger-quiet:hover {
  color: #b42318;
  background: #fff1f0;
  border-color: #ffccc7;
}

.icon {
  width: 18px;
  height: 18px;
  flex: 0 0 18px;
}

.panel-section {
  min-height: 0;
}

.file-panel {
  flex: 1;
}

.section-heading {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  color: #aebdca;
}

.section-heading h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
}

.chat-list,
.file-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 30vh;
  overflow-y: auto;
}

.file-list {
  margin-top: 10px;
}

.chat-item {
  width: 100%;
  min-height: 54px;
  padding: 9px 10px;
  flex-direction: column;
  align-items: flex-start;
  color: #dbe7ee;
  background: transparent;
  text-align: left;
}

.chat-item:hover,
.chat-item.active {
  background: #243443;
}

.chat-title,
.chat-date,
.file-item span,
.account-chip span {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-title {
  font-size: 14px;
  font-weight: 650;
}

.chat-date,
.empty-copy {
  font-size: 12px;
  color: #91a3b3;
}

.file-item,
.account-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 38px;
  padding: 8px 10px;
  color: #dbe7ee;
  background: #1f2d39;
  border-radius: 8px;
}

.sidebar-footer {
  display: flex;
  gap: 10px;
  align-items: center;
  padding-top: 12px;
  border-top: 1px solid #2c3e4d;
}

.account-chip {
  flex: 1;
  min-width: 0;
}

.workspace {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  min-width: 0;
  background: #f7f9fb;
}

.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 78px;
  padding: 18px 28px;
  background: #ffffff;
  border-bottom: 1px solid #dfe7ee;
}

.eyebrow {
  margin: 0 0 3px;
  font-size: 12px;
  font-weight: 700;
  color: #607483;
}

.chat-header h1 {
  margin: 0;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0;
}

.messages-container {
  min-height: 0;
  padding: 28px;
  overflow-y: auto;
}

.empty-state {
  display: grid;
  place-items: center;
  align-content: center;
  min-height: 100%;
  text-align: center;
  color: #607483;
}

.empty-icon {
  width: 52px;
  height: 52px;
  margin-bottom: 18px;
  color: #1f7a8c;
}

.empty-state h2 {
  margin: 0 0 8px;
  font-size: 22px;
  font-weight: 800;
  color: #15202b;
}

.empty-state p {
  margin: 0;
}

.message-row {
  display: grid;
  grid-template-columns: 36px minmax(0, 720px);
  gap: 10px;
  margin-bottom: 18px;
}

.message-row.user {
  grid-template-columns: minmax(0, 720px) 36px;
  justify-content: end;
}

.message-row.user .avatar {
  grid-column: 2;
  background: #1f7a8c;
  color: #ffffff;
}

.message-row.user .bubble {
  grid-column: 1;
  grid-row: 1;
  color: #ffffff;
  background: #1f7a8c;
}

.avatar {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  color: #1f7a8c;
  background: #ffffff;
  border: 1px solid #d8e0e6;
  border-radius: 8px;
}

.bubble {
  min-width: 0;
  padding: 12px 14px;
  background: #ffffff;
  border: 1px solid #dfe7ee;
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(28, 43, 55, 0.06);
}

.bubble p {
  margin: 0 0 8px;
  line-height: 1.65;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.bubble p:last-of-type {
  margin-bottom: 0;
}

.bubble time {
  display: block;
  margin-top: 8px;
  font-size: 11px;
  color: #7f93a3;
}

.message-row.user .bubble time {
  color: rgba(255, 255, 255, 0.74);
}

.thinking-process {
  max-width: 760px;
  margin: 14px 0 20px 46px;
  padding: 14px;
  background: #edf7f8;
  border: 1px solid #cce8eb;
  border-radius: 8px;
}

.thinking-header,
.thinking-step {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}

.thinking-header {
  align-items: center;
  margin-bottom: 10px;
  font-weight: 800;
  color: #176a7a;
}

.thinking-steps {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.thinking-step strong {
  display: block;
  margin-bottom: 2px;
  font-size: 13px;
}

.thinking-step p,
.current-thinking {
  margin: 0;
  font-size: 13px;
  color: #607483;
}

.loading-bubble {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  width: fit-content;
}

.typing-dot {
  width: 7px;
  height: 7px;
  background: #7f93a3;
  border-radius: 999px;
  animation: pulse 1.2s infinite ease-in-out;
}

.typing-dot:nth-child(2) {
  animation-delay: 0.16s;
}

.typing-dot:nth-child(3) {
  animation-delay: 0.32s;
}

@keyframes pulse {
  0%,
  80%,
  100% {
    opacity: 0.35;
    transform: translateY(0);
  }
  40% {
    opacity: 1;
    transform: translateY(-3px);
  }
}

.composer {
  display: grid;
  grid-template-columns: 40px minmax(0, 1fr) 44px;
  gap: 10px;
  align-items: end;
  padding: 16px 28px 22px;
  background: #ffffff;
  border-top: 1px solid #dfe7ee;
}

.message-input {
  width: 100%;
  min-height: 44px;
  max-height: 140px;
  padding: 11px 13px;
  resize: none;
  border: 1px solid #ccd7df;
  border-radius: 8px;
  font: inherit;
  line-height: 1.5;
  color: #15202b;
  background: #ffffff;
}

.message-input:focus {
  outline: 3px solid rgba(31, 122, 140, 0.18);
  border-color: #1f7a8c;
}

.send-button {
  width: 44px;
  height: 44px;
  color: #ffffff;
  background: #1f7a8c;
}

.send-button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(10, 22, 33, 0.42);
  z-index: 20;
}

.auth-gate {
  display: grid;
  place-items: center;
  min-height: 100vh;
  padding: 24px;
  color: #15202b;
  background: #eef2f5;
}

.auth-gate-panel {
  display: grid;
  justify-items: center;
  width: min(440px, 100%);
  padding: 34px;
  text-align: center;
  background: #ffffff;
  border: 1px solid #dfe7ee;
  border-radius: 8px;
  box-shadow: 0 24px 70px rgba(21, 32, 43, 0.12);
}

.auth-gate-icon {
  width: 48px;
  height: 48px;
  margin-bottom: 14px;
  color: #1f7a8c;
}

.auth-gate-panel h1 {
  margin: 0 0 10px;
  font-size: 24px;
  font-weight: 800;
}

.auth-gate-panel p:not(.eyebrow) {
  margin: 0 0 22px;
  color: #607483;
  line-height: 1.7;
}

.modal-content {
  width: min(460px, 100%);
  background: #ffffff;
  border-radius: 8px;
  box-shadow: 0 20px 60px rgba(15, 23, 42, 0.24);
}

.modal-header,
.modal-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 18px;
  border-bottom: 1px solid #dfe7ee;
}

.modal-footer {
  border-top: 1px solid #dfe7ee;
  border-bottom: 0;
  flex-wrap: wrap;
}

.modal-header h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 800;
}

.password-form {
  display: grid;
  gap: 14px;
  padding: 18px;
}

.password-form label {
  display: grid;
  gap: 6px;
  font-size: 13px;
  font-weight: 700;
  color: #34495a;
}

.password-form input {
  min-height: 40px;
  padding: 8px 10px;
  border: 1px solid #ccd7df;
  border-radius: 8px;
  font: inherit;
}

.toggle-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #34495a;
}

.error-message {
  margin: 0;
  padding: 9px 10px;
  color: #a8071a;
  background: #fff1f0;
  border-radius: 8px;
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 820px) {
  .chat-shell {
    grid-template-columns: 1fr;
  }

  .sidebar {
    max-height: 260px;
  }

  .message-row,
  .message-row.user {
    grid-template-columns: 32px minmax(0, 1fr);
    justify-content: stretch;
  }

  .message-row.user .avatar {
    grid-column: 1;
  }

  .message-row.user .bubble {
    grid-column: 2;
  }

  .chat-header,
  .messages-container,
  .composer {
    padding-left: 16px;
    padding-right: 16px;
  }
}
</style>
