import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'

import { ApiError } from '@/api/client'

import ErrorAlert from '../ErrorAlert.vue'

function mountAlert(error: Error) {
  return mount(ErrorAlert, {
    props: { error },
    slots: { default: 'Could not load the queue.' },
  })
}

describe('ErrorAlert', () => {
  it('shows the id of a request that the backend refused', () => {
    const wrapper = mountAlert(
      new ApiError(500, '/api/v1/queues/5', null, 'c0d65323a7dc'),
    )

    expect(wrapper.get('[role="alert"] code').text()).toBe('c0d65323a7dc')
  })

  it('shows no id for a request whose answer gave none', () => {
    const wrapper = mountAlert(new ApiError(502, '/api/v1/queues/5', null))

    expect(wrapper.find('code').exists()).toBe(false)
  })

  it('shows no id for a request that did not reach the backend', () => {
    const wrapper = mountAlert(new TypeError('Failed to fetch'))

    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(wrapper.find('code').exists()).toBe(false)
  })
})
