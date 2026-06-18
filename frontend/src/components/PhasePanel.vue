<template>
  <section class="panel">
    <div class="panel-title">
      <span :class="['status-dot', connected ? 'online' : 'offline']"></span>
      <h1>艇机协同反潜推演</h1>
    </div>
    <dl class="phase-grid">
      <div>
        <dt>仿真时间</dt>
        <dd>{{ timeText }}</dd>
      </div>
      <div>
        <dt>任务阶段</dt>
        <dd>{{ frame?.phase || '等待后端状态帧' }}</dd>
      </div>
      <div>
        <dt>声纳接触</dt>
        <dd>{{ frame?.sonarContacts?.length || 0 }}</dd>
      </div>
      <div>
        <dt>磁异常点</dt>
        <dd>{{ frame?.magneticAnomalies?.length || 0 }}</dd>
      </div>
      <div>
        <dt>概率区半径</dt>
        <dd>{{ frame?.probabilityArea ? `${Math.round(frame.probabilityArea.radiusM)} m` : '--' }}</dd>
      </div>
      <div>
        <dt>无人机资源</dt>
        <dd>{{ uavResourceText }}</dd>
      </div>
      <div>
        <dt>水面编队</dt>
        <dd>{{ frame ? `${frame.detectBoats?.length || 1} 探潜 + 1 攻潜` : '--' }}</dd>
      </div>
    </dl>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  frame: { type: Object, default: null },
  connected: { type: Boolean, default: false },
})

const timeText = computed(() => {
  const seconds = props.frame?.timeS || 0
  const minutes = Math.floor(seconds / 60)
  return `${minutes}分${Math.floor(seconds % 60)}秒`
})

const uavResourceText = computed(() => {
  const uavs = props.frame?.uavs || []
  if (uavs.length === 0) return '--'
  const active = uavs.filter((uav) => ['LAUNCHING', 'TRANSIT_TO_AREA', 'TASK_SWEEP', 'RETURN_HOME', 'LANDING', 'LOW_ENERGY'].includes(uav.status)).length
  const charging = uavs.filter((uav) => uav.status === 'CHARGING').length
  const used = uavs.filter((uav) => uav.status === 'CRASH_USED').length
  const standby = uavs.filter((uav) => uav.status === 'READY_HOME').length
  return `${active} 任务 / ${charging} 充电 / ${used} 消耗 / ${standby} 待命`
})
</script>
