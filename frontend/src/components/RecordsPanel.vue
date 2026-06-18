<template>
  <section class="panel records-panel">
    <div class="records-title">
      <h2>仿真记录</h2>
      <button type="button" @click="refresh">刷新</button>
    </div>

    <form v-if="editing" class="record-editor" @submit.prevent="saveEdit">
      <input v-model="editing.name" placeholder="记录名称" />
      <textarea v-model="editing.notes" placeholder="备注"></textarea>
      <div class="control-row">
        <button type="submit" class="primary">保存</button>
        <button type="button" @click="editing = null">取消</button>
      </div>
    </form>

    <div v-if="records.length === 0" class="empty-text">暂无记录</div>
    <article v-for="record in records" :key="record.id" class="record-item">
      <div>
        <strong>{{ record.name }}</strong>
        <span>{{ record.createdAt }}</span>
      </div>
      <dl class="record-metrics">
        <div>
          <dt>成功</dt>
          <dd>{{ record.metrics?.success ? '是' : '否' }}</dd>
        </div>
        <div>
          <dt>确潜</dt>
          <dd>{{ percent(record.metrics?.confirmationSuccessRate) }}</dd>
        </div>
        <div>
          <dt>打击</dt>
          <dd>{{ percent(record.metrics?.strikeSuccessRate) }}</dd>
        </div>
      </dl>
      <p v-if="record.notes">{{ record.notes }}</p>
      <details>
        <summary>参数</summary>
        <pre>{{ JSON.stringify(record.params, null, 2) }}</pre>
      </details>
      <div class="record-actions">
        <button type="button" @click="$emit('load-frame', record)">查看</button>
        <button type="button" @click="beginEdit(record)">编辑</button>
        <button type="button" class="danger" @click="remove(record.id)">删除</button>
      </div>
    </article>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { deleteRecord, listRecords, updateRecord } from '../services/recordsApi'

defineEmits(['load-frame'])

const records = ref([])
const editing = ref(null)

async function refresh() {
  records.value = await listRecords()
}

function beginEdit(record) {
  editing.value = {
    id: record.id,
    name: record.name,
    notes: record.notes || '',
    metrics: record.metrics || {},
    params: record.params || {},
    finalFrame: record.finalFrame || {},
  }
}

async function saveEdit() {
  await updateRecord(editing.value.id, editing.value)
  editing.value = null
  await refresh()
}

async function remove(id) {
  if (!window.confirm('删除这条仿真记录？')) return
  await deleteRecord(id)
  await refresh()
}

function percent(value) {
  if (value == null) return '--'
  return `${Math.round(value * 100)}%`
}

onMounted(refresh)

defineExpose({ refresh })
</script>
