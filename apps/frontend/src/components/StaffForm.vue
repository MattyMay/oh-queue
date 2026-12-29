<template>
  <section aria-labelledby="staff-form-heading">
    <h2 id="staff-form-heading">Add staff</h2>

    <form @submit.prevent="send">
      <label :for="`${id}-emails`">Email addresses of staff</label>
      <textarea
        :id="`${id}-emails`"
        v-model="text"
        rows="3"
        required
        :disabled="busy"
      />
      <label :for="`${id}-role`">New role</label>
      <select :id="`${id}-role`" v-model="role" :disabled="busy">
        <option v-for="value in Object.values(StaffRole.enum)" :key="value">
          {{ value }}
        </option>
      </select>
      <button type="submit" :disabled="busy">Add them</button>
    </form>

    <p v-if="wrong.length > 0" role="alert">
      These are not email addresses: {{ wrong.join(', ') }}
    </p>

    <p role="status">
      <template v-if="addStaff.data.value">
        {{ addStaff.data.value.added.length }} added,
        {{ addStaff.data.value.raised.length }} given a higher role,
        {{ addStaff.data.value.unchanged.length }} not changed
      </template>
    </p>

    <ErrorAlert v-if="addStaff.error.value" :error="addStaff.error.value">
      Could not do that. Check the addresses and try again.
    </ErrorAlert>
  </section>
</template>

<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { ref, useId } from 'vue'

import { readAddresses } from '@/addresses'
import { getListMembersQueryKey, useAddStaff } from '@/api/generated/endpoints'
import { StaffRole } from '@/api/generated/schemas'
import ErrorAlert from '@/components/ErrorAlert.vue'

/** Gives a staff role in a course to each address in a pasted list. */
const props = defineProps<{ courseId: number }>()

const queryClient = useQueryClient()

const addStaff = useAddStaff()

const busy = addStaff.isPending

const id = useId()

const text = ref('')

const role = ref<StaffRole>('Staff')

/** The parts of the text that are not an address, when it was last sent. */
const wrong = ref<string[]>([])

function send(): void {
  addStaff.reset()
  const read = readAddresses(text.value)
  wrong.value = read.wrong

  if (read.wrong.length > 0) {
    return
  }

  addStaff.mutate(
    {
      courseId: props.courseId,
      data: { emails: read.addresses, role: role.value },
    },
    {
      onSuccess: () => {
        text.value = ''
      },
      onSettled: () =>
        queryClient.invalidateQueries({
          queryKey: getListMembersQueryKey(props.courseId),
        }),
    },
  )
}
</script>

<style scoped>
form {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.5rem;
}

textarea {
  width: min(100%, 30rem);
}
</style>
