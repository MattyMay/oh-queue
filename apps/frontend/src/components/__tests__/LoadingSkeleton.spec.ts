import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import LoadingSkeleton from '../LoadingSkeleton.vue'

function mountSkeleton() {
  return mount(LoadingSkeleton, {
    props: { label: 'Loading your courses' },
    slots: { default: '<span class="bar" />' },
  })
}

describe('LoadingSkeleton', () => {
  it('gives its label to screen readers as a status', () => {
    const wrapper = mountSkeleton()

    expect(wrapper.get('[role="status"]').text()).toBe('Loading your courses')
  })

  it('hides its shapes from screen readers', () => {
    const wrapper = mountSkeleton()

    const bar = wrapper.get('.bar').element

    expect(bar.closest('[aria-hidden="true"]')).not.toBeNull()
  })
})
