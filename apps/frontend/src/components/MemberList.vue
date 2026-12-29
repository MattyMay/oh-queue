<template>
  <section aria-labelledby="member-list-heading">
    <h2 id="member-list-heading">Everyone in the course</h2>

    <ErrorAlert v-if="problem" :error="error">{{ problem }}</ErrorAlert>

    <ul>
      <li v-for="member in members" :key="member.user.id">
        {{ personName(member.user) }}
        <span v-if="personName(member.user) !== member.user.email">
          ({{ member.user.email }})
        </span>

        <select
          v-if="member.links.change_role"
          :value="member.role"
          :disabled="busy"
          :aria-label="`Role of ${member.user.email}`"
          @change="changeRole(member, $event)"
        >
          <option v-for="role in Object.values(Role.enum)" :key="role">
            {{ role }}
          </option>
        </select>
        <span v-else>– {{ member.role }}</span>

        <button
          v-if="member.links.remove"
          type="button"
          :disabled="busy"
          @click="removing = member"
        >
          Remove <span class="visually-hidden">{{ member.user.email }}</span>
        </button>
      </li>
    </ul>

    <ConfirmDialog
      v-if="removing"
      :question="`Remove ${removing.user.email}?`"
      action="Remove"
      @cancel="removing = null"
      @confirm="remove(removing)"
    >
      They lose access to this course. If they are in one of its queues, they
      leave it.
    </ConfirmDialog>
  </section>
</template>

<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { computed, ref } from 'vue'

import { ApiError } from '@/api/client'
import {
  getListMembersQueryKey,
  useChangeMember,
  useRemoveMember,
} from '@/api/generated/endpoints'
import { Role, type MemberPublic } from '@/api/generated/schemas'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import { personName } from '@/names'

/** Lists the members of a course, and lets an admin change or remove them. */
const props = defineProps<{
  courseId: number
  members: MemberPublic[]
}>()

const queryClient = useQueryClient()

const changeMember = useChangeMember()

const removeMember = useRemoveMember()

const mutations = [changeMember, removeMember]

const busy = computed(() => mutations.some((m) => m.isPending.value))

/** The member that the reader must confirm to remove, if any. */
const removing = ref<MemberPublic | null>(null)

const PROBLEMS = new Map([
  [403, 'Only another admin of this course can do that.'],
  [404, 'This person is no longer in the course.'],
])

const error = computed(() =>
  mutations.map((m) => m.error.value).find((e) => e !== null),
)

const problem = computed(() => {
  if (error.value === undefined) {
    return null
  }

  const known =
    error.value instanceof ApiError
      ? PROBLEMS.get(error.value.status)
      : undefined

  return known ?? 'Could not do that. Try again.'
})

function changeRole(member: MemberPublic, event: Event): void {
  const select = event.target

  if (!(select instanceof HTMLSelectElement)) {
    return
  }

  start()
  changeMember.mutate(
    {
      courseId: props.courseId,
      memberId: member.user.id,
      data: { role: Role.parse(select.value) },
    },
    {
      onError: () => {
        select.value = member.role
      },
      onSettled: refresh,
    },
  )
}

function remove(member: MemberPublic): void {
  removing.value = null
  start()
  removeMember.mutate(
    { courseId: props.courseId, memberId: member.user.id },
    { onSettled: refresh },
  )
}

/** Clear the problem of an earlier change. */
function start(): void {
  for (const mutation of mutations) {
    mutation.reset()
  }
}

function refresh(): Promise<void> {
  return queryClient.invalidateQueries({
    queryKey: getListMembersQueryKey(props.courseId),
  })
}
</script>
