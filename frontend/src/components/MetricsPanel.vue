<template>
  <section class="panel">
    <h2>效能评估</h2>
    <dl class="metrics-list">
      <div><dt>探测成功率</dt><dd>{{ percent(metrics?.detectionSuccessRate) }}</dd></div>
      <div><dt>确潜成功率</dt><dd>{{ percent(metrics?.confirmationSuccessRate) }}</dd></div>
      <div><dt>跟踪保持率</dt><dd>{{ percent(metrics?.trackingHoldRate) }}</dd></div>
      <div><dt>攻击解生成率</dt><dd>{{ percent(metrics?.attackSolutionRate) }}</dd></div>
      <div><dt>打击成功率</dt><dd>{{ percent(metrics?.strikeSuccessRate) }}</dd></div>
      <div><dt>任务成功率</dt><dd>{{ percent(metrics?.missionSuccessRate) }}</dd></div>
      <div><dt>发现时间</dt><dd>{{ seconds(metrics?.discoveredTimeS) }}</dd></div>
      <div><dt>确潜时间</dt><dd>{{ seconds(metrics?.confirmedTimeS) }}</dd></div>
      <div><dt>打击时间</dt><dd>{{ seconds(metrics?.strikeTimeS) }}</dd></div>
      <div><dt>估计置信度</dt><dd>{{ percent(estimate?.confidence) }}</dd></div>
      <div><dt>估计航向</dt><dd>{{ estimate?.estimatedHeadingDeg == null ? '--' : `${estimate.estimatedHeadingDeg}°` }}</dd></div>
      <div><dt>估计航速</dt><dd>{{ estimate?.estimatedSpeedKn == null ? '--' : `${estimate.estimatedSpeedKn} kn` }}</dd></div>
      <div><dt>位置误差</dt><dd>{{ estimate?.errorM == null ? '--' : `${estimate.errorM} m` }}</dd></div>
    </dl>
  </section>
</template>

<script setup>
defineProps({
  metrics: { type: Object, default: null },
  estimate: { type: Object, default: null },
})

function percent(value) {
  if (value == null) return '--'
  return `${Math.round(value * 100)}%`
}

function seconds(value) {
  if (value == null) return '--'
  return `${Math.round(value)} s`
}
</script>
