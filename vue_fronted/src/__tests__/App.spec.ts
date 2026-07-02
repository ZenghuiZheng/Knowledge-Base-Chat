import { beforeEach, describe, it, expect, vi } from 'vitest'

import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import axios from 'axios'
import App from '../App.vue'
import ChatInterface from '../components/ChatInterface.vue'

vi.mock('axios', () => ({
  default: {
    defaults: {
      withCredentials: false,
    },
    get: vi.fn(),
    post: vi.fn(() => Promise.resolve({ data: {} })),
  },
}))

describe('App', () => {
  beforeEach(() => {
    vi.mocked(axios.get).mockImplementation((url: string) => {
      if (url.endsWith('/api/me')) {
        return Promise.resolve({ data: { authenticated: true, user_id: 'owner@example.com' } })
      }

      return Promise.resolve({ data: [] })
    })
  })

  it('renders the chat workbench after authentication', async () => {
    const wrapper = mount(App)
    await flushPromises()

    expect(wrapper.text()).toContain('新建对话')
    expect(wrapper.text()).toContain('智能对话助手')
  })

  it('blocks the workbench when the session is not authenticated', async () => {
    vi.mocked(axios.get).mockImplementation((url: string) => {
      if (url.endsWith('/api/me')) {
        return Promise.reject({ response: { status: 401 } })
      }

      return Promise.resolve({ data: [] })
    })

    const wrapper = mount(App)
    await flushPromises()

    expect(wrapper.text()).toContain('请先登录')
    expect(wrapper.text()).not.toContain('新建对话')
  })

  it('renders message html as text instead of DOM', async () => {
    const wrapper = mount(ChatInterface)
    await flushPromises()

    wrapper.vm.messages = [
      {
        id: 1,
        role: 'assistant',
        content: '<img src=x onerror=alert(1)>',
        timestamp: new Date(),
      },
    ]
    await nextTick()

    expect(wrapper.text()).toContain('<img src=x onerror=alert(1)>')
    expect(wrapper.find('img').exists()).toBe(false)
  })
})
