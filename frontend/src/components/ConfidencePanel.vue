<template>
  <section class="panel">
    <h2>跟踪置信度</h2>
    <div class="sparkline">
      <span
        v-for="(point, index) in normalized"
        :key="`${point.timeS}-${index}`"
        :style="{ height: `${Math.max(4, point.confidence * 46)}px` }"
      ></span>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  history: { type: Array, default: () => [] },
})

const normalized = computed(() => props.history.slice(-48))
</script>
