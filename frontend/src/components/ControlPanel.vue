<template>
  <section class="panel command-panel">
    <div class="command-head">
      <div>
        <p class="eyebrow">任务控制台</p>
        <h2>艇机协同反潜推演</h2>
      </div>
      <span :class="['run-badge', connected ? 'online' : 'offline']">
        {{ connected ? '已连接' : '未连接' }}
      </span>
    </div>

    <div class="scenario-picker">
      <label>
        <span>典型任务场景</span>
        <select
          :disabled="running"
          :value="settings.scenarioId"
          @change="update('scenarioId', $event.target.value)"
        >
          <option
            v-for="scenario in scenarios"
            :key="scenario.id"
            :value="scenario.id"
          >
            {{ scenario.name }}
          </option>
        </select>
      </label>
      <small>{{ selectedScenario.description }}</small>
    </div>

    <div class="sim-summary">
      <div>
        <span>仿真时间</span>
        <strong>{{ frame ? `${Math.round(frame.timeS)} s` : '--' }}</strong>
      </div>
      <div>
        <span>推进步长</span>
        <strong>{{ frame?.currentStepS ?? settings.stepS }} s</strong>
      </div>
      <div>
        <span>任务时长</span>
        <strong>{{ settings.missionTimeS }} s</strong>
      </div>
      <div>
        <span>状态帧</span>
        <strong>{{ frame?.simulationId?.slice(0, 8) || '--' }}</strong>
      </div>
    </div>

    <div class="control-row action-row">
      <button type="button" class="primary" :disabled="running" @click="$emit('start')">开始仿真</button>
      <button type="button" @click="$emit('restart')">一键重启</button>
      <button
        type="button"
        :class="{ primary: paused }"
        :disabled="!connected || !running || pausePending"
        @click="$emit('togglePause')"
      >
        {{ pausePending ? '处理中…' : paused ? '继续' : '暂停' }}
      </button>
      <button type="button" :disabled="!frame" @click="$emit('saveTrack')">保存航迹图</button>
    </div>

    <details class="platform-card layer-properties" open>
      <summary>
        <span class="entity-icon sim">层</span>
        <span>
          <b>地图探测圈属性</b>
          <small>仿真运行中也可以随时打开或关闭</small>
        </span>
      </summary>
      <div class="base-map-switch" aria-label="底图模式">
        <label :class="{ active: baseMapMode === 'chart' }">
          <input
            type="radio"
            name="base-map-mode"
            value="chart"
            :checked="baseMapMode === 'chart'"
            @change="$emit('update:baseMapMode', 'chart')"
          />
          海深海图
        </label>
        <label :class="{ active: baseMapMode === 'street' }">
          <input
            type="radio"
            name="base-map-mode"
            value="street"
            :checked="baseMapMode === 'street'"
            @change="$emit('update:baseMapMode', 'street')"
          />
          普通地图
        </label>
      </div>
      <div class="range-switches" aria-label="探测圈显示控制">
        <label>
          <input
            type="checkbox"
            :checked="rangeVisibility.sonar"
            @change="updateRangeVisibility('sonar', $event.target.checked)"
          />
          声纳圈
        </label>
        <label>
          <input
            type="checkbox"
            :checked="rangeVisibility.uav"
            @change="updateRangeVisibility('uav', $event.target.checked)"
          />
          无人机圈
        </label>
        <label>
          <input
            type="checkbox"
            :checked="rangeVisibility.attack"
            @change="updateRangeVisibility('attack', $event.target.checked)"
          />
          攻击圈
        </label>
      </div>
    </details>

    <details class="platform-card" open>
      <summary>
        <span class="entity-icon boat detect">艇</span>
        <span>
          <b>探潜艇编队 · 2 艘</b>
          <small>{{ selectedScenario.detectSummary }}</small>
        </span>
      </summary>
      <div class="param-grid">
        <label>编队航速 kn<input type="number" :disabled="running" :value="settings.detectSpeedKn" @input="updateFloat('detectSpeedKn', $event.target.value)" /></label>
        <label>探潜艇1搭载<input type="text" disabled :value="loadoutName('detectBoat1UavType')" /></label>
        <label>探潜艇2搭载<input type="text" disabled :value="loadoutName('detectBoat2UavType')" /></label>
      </div>
    </details>

    <details class="platform-card" open>
      <summary>
        <span class="entity-icon boat attack">艇</span>
        <span>
          <b>攻潜艇 · 1 艘</b>
          <small>{{ selectedScenario.attackSummary }}</small>
        </span>
      </summary>
      <div class="param-grid">
        <label>航速 kn<input type="number" :disabled="running" :value="settings.attackSpeedKn" @input="updateFloat('attackSpeedKn', $event.target.value)" /></label>
        <label>攻击距离 km<input type="number" :disabled="running" :value="settings.attackSolutionRangeM / 1000" @input="updateKilometers('attackSolutionRangeM', $event.target.value)" /></label>
        <label>占位距离 km<input type="number" :disabled="running" :value="settings.recommendedAttackDistanceM / 1000" @input="updateKilometers('recommendedAttackDistanceM', $event.target.value)" /></label>
        <label>舰载无人机<input type="text" disabled :value="loadoutName('attackBoatUavType')" /></label>
        <label>攻击误差上限 m<input type="number" :disabled="running" :value="settings.attackErrorM" @input="updateNumber('attackErrorM', $event.target.value)" /></label>
        <label>攻击置信度<input type="number" step="0.01" :disabled="running" :value="settings.attackConfidence" @input="updateFloat('attackConfidence', $event.target.value)" /></label>
      </div>
    </details>

    <details class="platform-card">
      <summary>
        <span class="entity-icon sub">潜</span>
        <span>
          <b>目标潜艇</b>
          <small>6 kn 逃逸、随机规避机动</small>
        </span>
      </summary>
      <div class="param-grid">
        <label>逃逸航速 kn<input type="number" :disabled="running" :value="settings.submarineSpeedKn" @input="updateFloat('submarineSpeedKn', $event.target.value)" /></label>
        <label>规避概率<input type="number" step="0.01" :disabled="running" :value="settings.evasionProbability" @input="updateFloat('evasionProbability', $event.target.value)" /></label>
        <label>隐蔽系数<input type="number" step="0.01" :disabled="running" :value="settings.submarineStealth" @input="updateFloat('submarineStealth', $event.target.value)" /></label>
      </div>
    </details>

    <details class="platform-card" open>
      <summary>
        <span class="entity-icon uav">机</span>
        <span>
          <b>无人机装备参数</b>
          <small>默认 4 架 · 2架可回收 + 2架一次性</small>
        </span>
      </summary>
      <div class="resource-strip">
        <span>一次性 {{ uavCounts.small }} 架</span>
        <span>可回收 {{ uavCounts.medium }} 架</span>
        <span>岸基 {{ uavCounts.large }} 架</span>
        <strong>共 {{ uavCounts.total }} 架</strong>
      </div>
      <div class="loadout-grid">
        <article v-for="item in platformLoadouts" :key="item.key">
          <img :src="loadoutMeta(item.key).icon" alt="" />
          <span>
            <b>{{ item.label }}</b>
            <small>{{ loadoutMeta(item.key).name }} · {{ settings[item.countKey] }}架</small>
          </span>
          <select
            :disabled="running"
            :value="settings[item.key]"
            @change="update(item.key, $event.target.value)"
          >
            <option value="small">一次性磁探无人机</option>
            <option value="medium">可回收多旋翼无人机</option>
          </select>
          <input
            type="number"
            min="0"
            max="12"
            :disabled="running"
            :value="settings[item.countKey]"
            @input="updateNumber(item.countKey, $event.target.value)"
          />
        </article>
      </div>
      <div class="uav-type-grid">
        <article>
          <img src="/assets/icons/disposable-uav.png" alt="" />
          <b>小型一次性无人机</b>
          <small class="uav-mode-note">动作模式：起飞 → 带状扫掠 → 任务后消耗</small>
          <label>探测半径 m<input type="number" :disabled="running" :value="settings.smallUavRadiusM" @input="updateNumber('smallUavRadiusM', $event.target.value)" /></label>
          <label>巡航 m/s<input type="number" :disabled="running" :value="settings.smallUavCruiseSpeedMps" @input="updateNumber('smallUavCruiseSpeedMps', $event.target.value)" /></label>
          <label>扫掠 m/s<input type="number" :disabled="running" :value="settings.smallUavSweepSpeedMps" @input="updateNumber('smallUavSweepSpeedMps', $event.target.value)" /></label>
          <label>航时 s<input type="number" :disabled="running" :value="settings.smallUavFlightTimeS" @input="updateNumber('smallUavFlightTimeS', $event.target.value)" /></label>
          <label>磁探 s<input type="number" :disabled="running" :value="settings.smallUavMagTimeS" @input="updateNumber('smallUavMagTimeS', $event.target.value)" /></label>
        </article>
        <article>
          <img src="/assets/icons/recoverable-uav.png" alt="" />
          <b>中型可回收无人机</b>
          <small class="uav-mode-note">动作模式：起飞 → 精细扫掠 → 返艇充电</small>
          <label>探测半径 m<input type="number" :disabled="running" :value="settings.mediumUavRadiusM" @input="updateNumber('mediumUavRadiusM', $event.target.value)" /></label>
          <label>巡航 m/s<input type="number" :disabled="running" :value="settings.mediumUavCruiseSpeedMps" @input="updateNumber('mediumUavCruiseSpeedMps', $event.target.value)" /></label>
          <label>扫掠 m/s<input type="number" :disabled="running" :value="settings.mediumUavSweepSpeedMps" @input="updateNumber('mediumUavSweepSpeedMps', $event.target.value)" /></label>
          <label>航时 s<input type="number" :disabled="running" :value="settings.mediumUavFlightTimeS" @input="updateNumber('mediumUavFlightTimeS', $event.target.value)" /></label>
          <label>磁探 s<input type="number" :disabled="running" :value="settings.mediumUavMagTimeS" @input="updateNumber('mediumUavMagTimeS', $event.target.value)" /></label>
        </article>
        <article>
          <img src="/assets/icons/large-uav.png" alt="" />
          <b>大型岸基固定翼无人机</b>
          <small class="uav-mode-note">动作模式：声纳告警起飞 → 广域支援 → 返航</small>
          <label>探测半径 m<input type="number" :disabled="running" :value="settings.largeUavRadiusM" @input="updateNumber('largeUavRadiusM', $event.target.value)" /></label>
          <label>巡航 m/s<input type="number" :disabled="running" :value="settings.largeUavCruiseSpeedMps" @input="updateNumber('largeUavCruiseSpeedMps', $event.target.value)" /></label>
          <label>扫掠 m/s<input type="number" :disabled="running" :value="settings.largeUavSweepSpeedMps" @input="updateNumber('largeUavSweepSpeedMps', $event.target.value)" /></label>
          <label>航时 s<input type="number" :disabled="running" :value="settings.largeUavFlightTimeS" @input="updateNumber('largeUavFlightTimeS', $event.target.value)" /></label>
          <label>磁探 s<input type="number" :disabled="running" :value="settings.largeUavMagTimeS" @input="updateNumber('largeUavMagTimeS', $event.target.value)" /></label>
        </article>
      </div>
      <div class="param-grid">
        <label>磁探半径 m<input type="number" :disabled="running" :value="settings.magneticDetectionRadiusM" @input="updateNumber('magneticDetectionRadiusM', $event.target.value)" /></label>
        <label>强异常半径 m<input type="number" :disabled="running" :value="settings.strongAnomalyRadiusM" @input="updateNumber('strongAnomalyRadiusM', $event.target.value)" /></label>
        <label>异常阈值 nT<input type="number" :disabled="running" :value="settings.anomalyThresholdNt" @input="updateNumber('anomalyThresholdNt', $event.target.value)" /></label>
        <label>虚警概率<input type="number" step="0.01" :disabled="running" :value="settings.falseAlarmProbability" @input="updateFloat('falseAlarmProbability', $event.target.value)" /></label>
      </div>
    </details>

    <details class="platform-card">
      <summary>
        <span class="entity-icon sim">参</span>
        <span>
          <b>仿真与判定</b>
          <small>步长、时长、确潜与跟踪阈值</small>
        </span>
      </summary>
      <div class="param-grid">
        <label>推进步长 s<input type="number" :disabled="running" :value="settings.stepS" @input="updateNumber('stepS', $event.target.value)" /></label>
        <label>任务时长 s<input type="number" :disabled="running" :value="settings.missionTimeS" @input="updateNumber('missionTimeS', $event.target.value)" /></label>
        <label>跟踪达标 s<input type="number" :disabled="running" :value="settings.requiredTrackingTimeS" @input="updateNumber('requiredTrackingTimeS', $event.target.value)" /></label>
        <label>确潜置信度<input type="number" step="0.01" :disabled="running" :value="settings.confirmationConfidence" @input="updateFloat('confirmationConfidence', $event.target.value)" /></label>
        <label>跟踪置信度<input type="number" step="0.01" :disabled="running" :value="settings.trackingConfidence" @input="updateFloat('trackingConfidence', $event.target.value)" /></label>
        <label>显示真实轨迹<input type="checkbox" :checked="showTruth" @change="$emit('update:showTruth', $event.target.checked)" /></label>
      </div>
    </details>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const platformLoadouts = [
  { key: 'detectBoat1UavType', countKey: 'detectBoat1UavCount', label: '探潜艇1' },
  { key: 'detectBoat2UavType', countKey: 'detectBoat2UavCount', label: '探潜艇2' },
  { key: 'attackBoatUavType', countKey: 'attackBoatUavCount', label: '攻潜艇' },
]
const loadoutTypes = {
  small: {
    name: '一次性磁探无人机',
    icon: '/assets/icons/disposable-uav.png',
  },
  medium: {
    name: '可回收多旋翼无人机',
    icon: '/assets/icons/recoverable-uav.png',
  },
}

const scenarios = [
  {
    id: 'strait_blockade',
    name: '海峡封控巡逻',
    description: '两艘探潜艇分段拖曳声纳巡逻，发现后主跟踪与单翼夹持，确潜后攻潜艇前出。',
    detectSummary: '两艇分段巡逻 · 探1默认搭载2架可回收无人机',
    attackSummary: '北侧外围待机 · 确潜后向预测航路前方占位',
  },
  {
    id: 'breakthrough_encirclement',
    name: '目标突防围捕',
    description: '目标近封控线突防，强调半包围、无人机补测、跟踪修正和攻击解生成。',
    detectSummary: '主跟踪与单翼封堵 · 探1默认搭载2架可回收无人机',
    attackSummary: '目标前方待机 · 确潜后执行 6 km 攻击占位',
  },
]

const props = defineProps({
  running: { type: Boolean, default: false },
  paused: { type: Boolean, default: false },
  pausePending: { type: Boolean, default: false },
  connected: { type: Boolean, default: false },
  frame: { type: Object, default: null },
  settings: { type: Object, required: true },
  showTruth: { type: Boolean, default: true },
  rangeVisibility: {
    type: Object,
    default: () => ({ sonar: true, uav: true, attack: true }),
  },
  baseMapMode: { type: String, default: 'street' },
})

const emit = defineEmits([
  'start',
  'restart',
  'togglePause',
  'saveTrack',
  'update:settings',
  'update:showTruth',
  'update:rangeVisibility',
  'update:baseMapMode',
])
const selectedScenario = computed(
  () => scenarios.find((item) => item.id === props.settings.scenarioId) || scenarios[0],
)
const uavCounts = computed(() => {
  const platformTypes = platformLoadouts.map((item) => ({
    type: props.settings[item.key] || 'small',
    count: Number(props.settings[item.countKey] || 0),
  }))
  const small = platformTypes
    .filter((item) => item.type === 'small')
    .reduce((sum, item) => sum + item.count, 0)
  const medium = platformTypes
    .filter((item) => item.type === 'medium')
    .reduce((sum, item) => sum + item.count, 0)
  return { small, medium, large: 0, total: small + medium }
})

function update(key, value) {
  emit('update:settings', { ...props.settings, [key]: value })
}

function loadoutMeta(key) {
  return loadoutTypes[props.settings[key]] || loadoutTypes.small
}

function loadoutName(key) {
  const item = platformLoadouts.find((entry) => entry.key === key)
  const count = item ? props.settings[item.countKey] : 0
  return count > 0 ? `${loadoutMeta(key).name} × ${count}` : '未搭载'
}

function updateNumber(key, value) {
  const parsed = Number.parseInt(value, 10)
  update(key, Number.isFinite(parsed) ? parsed : 0)
}

function updateFloat(key, value) {
  const parsed = Number.parseFloat(value)
  update(key, Number.isFinite(parsed) ? parsed : 0)
}

function updateKilometers(key, value) {
  const parsed = Number.parseFloat(value)
  update(key, Number.isFinite(parsed) ? Math.round(parsed * 1000) : 0)
}

function updateRangeVisibility(key, value) {
  emit('update:rangeVisibility', { ...props.rangeVisibility, [key]: value })
}
</script>
