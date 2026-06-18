<template>
  <main class="app-shell">
    <section class="map-region">
      <MapDisplay
        :frame="frame"
        :show-truth="showTruth"
        :show-sonar-ranges="rangeVisibility.sonar"
        :show-uav-ranges="rangeVisibility.uav"
        :show-attack-ranges="rangeVisibility.attack"
        :base-map-mode="baseMapMode"
      />
    </section>
    <aside class="side-panel">
      <ControlPanel
        :running="running"
        :paused="paused"
        :pause-pending="pausePending"
        :connected="connected"
        :frame="frame"
        v-model:settings="uavSettings"
        v-model:show-truth="showTruth"
        v-model:range-visibility="rangeVisibility"
        v-model:base-map-mode="baseMapMode"
        @start="startSimulation"
        @restart="restartSimulation"
        @toggle-pause="togglePause"
        @save-track="saveTrack"
      />
      <PhasePanel :frame="frame" :connected="connected" />
      <ConfidencePanel :history="frame?.confidenceHistory || []" />
      <MetricsPanel :metrics="frame?.metrics" :estimate="frame?.submarineEstimate" />
      <RecordsPanel ref="recordsPanel" @load-frame="loadRecordFrame" />
    </aside>
  </main>
</template>

<script setup>
import { onUnmounted, ref, watch } from 'vue'
import MapDisplay from './components/MapDisplay.vue'
import ControlPanel from './components/ControlPanel.vue'
import PhasePanel from './components/PhasePanel.vue'
import ConfidencePanel from './components/ConfidencePanel.vue'
import MetricsPanel from './components/MetricsPanel.vue'
import RecordsPanel from './components/RecordsPanel.vue'
import { createRecord } from './services/recordsApi'
import { connectSimulation } from './services/simulationSocket'
import { saveTrackImage } from './services/trackExport'

const frame = ref(null)
const connected = ref(false)
const running = ref(false)
const paused = ref(false)
const pausePending = ref(false)
const recordsPanel = ref(null)
const showTruth = ref(true)
const baseMapMode = ref('street')
const rangeVisibility = ref({
  sonar: true,
  uav: true,
  attack: true,
})
const rangeAutoCloseTriggered = {
  uav: false,
  sonar: false,
}
const uavSettings = ref({
  scenarioId: 'strait_blockade',
  detectEnabled: true,
  detectUavCount: 1,
  attackEnabled: true,
  attackUavCount: 1,
  areaWidthM: 80000,
  areaHeightM: 80000,
  blockadeLineYM: 40000,
  stepS: 40,
  detectSpeedKn: 10,
  attackSpeedKn: 18,
  submarineSpeedKn: 6,
  evasionProbability: 0.25,
  submarineStealth: 0.66,
  fineMaxRangeM: 22000,
  fineEffectiveRangeM: 16000,
  fineStableRangeM: 10000,
  coarseMaxRangeM: 15000,
  coarseEffectiveRangeM: 10000,
  smallUavRadiusM: 650,
  smallUavCruiseSpeedMps: 35,
  smallUavSweepSpeedMps: 22,
  smallUavFlightTimeS: 1800,
  smallUavMagTimeS: 800,
  mediumUavRadiusM: 550,
  mediumUavCruiseSpeedMps: 25,
  mediumUavSweepSpeedMps: 15,
  mediumUavFlightTimeS: 4800,
  mediumUavMagTimeS: 1800,
  largeUavRadiusM: 900,
  largeUavCruiseSpeedMps: 55,
  largeUavSweepSpeedMps: 45,
  largeUavFlightTimeS: 10800,
  largeUavMagTimeS: 7200,
  detectBoat1UavType: 'medium',
  detectBoat1UavCount: 2,
  detectBoat2UavType: 'small',
  detectBoat2UavCount: 1,
  attackBoatUavType: 'small',
  attackBoatUavCount: 1,
  magneticDetectionRadiusM: 650,
  strongAnomalyRadiusM: 250,
  anomalyThresholdNt: 8,
  falseAlarmProbability: 0.05,
  attackSolutionRangeM: 8000,
  recommendedAttackDistanceM: 6000,
  attackErrorM: 800,
  attackConfidence: 0.5,
  missionTimeS: 10800,
  requiredTrackingTimeS: 600,
  confirmationConfidence: 0.5,
  trackingConfidence: 0.5,
})
let simulationConnection = null

watch(
  () => uavSettings.value.scenarioId,
  (scenarioId) => {
    const templateDefaults = scenarioId === 'breakthrough_encirclement'
      ? { requiredTrackingTimeS: 300, attackErrorM: 900 }
      : { requiredTrackingTimeS: 600, attackErrorM: 800 }
    uavSettings.value = { ...uavSettings.value, ...templateDefaults }
  },
)

function startSimulation() {
  if (simulationConnection) simulationConnection.disconnect()
  frame.value = null
  rangeVisibility.value = { sonar: true, uav: true, attack: true }
  rangeAutoCloseTriggered.uav = false
  rangeAutoCloseTriggered.sonar = false
  running.value = true
  paused.value = false
  pausePending.value = false
  const settings = uavSettings.value
  const options = {
    detectUavCount: settings.detectEnabled ? settings.detectUavCount : 0,
    attackUavCount: settings.attackEnabled ? settings.attackUavCount : 0,
    ...settings,
  }
  simulationConnection = connectSimulation({
    options,
    onOpen: () => {
      connected.value = true
    },
    onClose: () => {
      connected.value = false
      running.value = false
      paused.value = false
      pausePending.value = false
    },
    onControl: (message) => {
      pausePending.value = false
      paused.value = Boolean(message.paused)
    },
    onFrame: (nextFrame) => {
      if (paused.value || pausePending.value) return
      const targetPosition = nextFrame?.targetTruth?.position
        || nextFrame?.submarineTruth?.position
      const activeUavs = (nextFrame?.uavs || []).filter(
        (uav) => !['READY_HOME', 'CHARGING', 'CRASH_USED', 'LOST'].includes(uav.status),
      )
      const boats = [
        ...(nextFrame?.detectBoats?.length
          ? nextFrame.detectBoats
          : [nextFrame?.detectBoat].filter(Boolean)),
        nextFrame?.attackBoat,
      ].filter(Boolean)
      const uavReachedTarget = targetPosition && activeUavs.some(
        (uav) => distanceMeters(uav.position, targetPosition) < 100,
      )
      const boatReachedTarget = targetPosition && boats.some(
        (boat) => distanceMeters(boat.position, targetPosition) < 1000,
      )

      if (uavReachedTarget && !rangeAutoCloseTriggered.uav) {
        rangeVisibility.value = { ...rangeVisibility.value, uav: false }
        rangeAutoCloseTriggered.uav = true
      }
      if (boatReachedTarget && !rangeAutoCloseTriggered.sonar) {
        rangeVisibility.value = { ...rangeVisibility.value, sonar: false }
        rangeAutoCloseTriggered.sonar = true
      }
      frame.value = nextFrame
      if (nextFrame?.missionOutcome && nextFrame.missionOutcome !== 'RUNNING') {
        running.value = false
        paused.value = false
        pausePending.value = false
        recordsPanel.value?.refresh()
      }
    },
  })
}

async function restartSimulation() {
  if (frame.value) {
    await createRecord({
      name: `Manual restart ${new Date().toLocaleString()}`,
      notes: 'saved before restart',
      metrics: frame.value.metrics || {},
      params: frame.value.params || {},
      finalFrame: frame.value,
    })
    await recordsPanel.value?.refresh()
  }
  if (simulationConnection) simulationConnection.disconnect()
  simulationConnection = null
  connected.value = false
  running.value = false
  paused.value = false
  pausePending.value = false
  setTimeout(startSimulation, 200)
}

function stopSimulation() {
  if (simulationConnection) simulationConnection.disconnect()
  simulationConnection = null
  connected.value = false
  running.value = false
  paused.value = false
  pausePending.value = false
}

function togglePause() {
  if (!simulationConnection || !connected.value || !running.value) return
  if (pausePending.value) return
  if (paused.value) {
    if (simulationConnection.resume()) pausePending.value = true
  } else if (simulationConnection.pause()) {
    pausePending.value = true
  }
}

function saveTrack() {
  if (frame.value) saveTrackImage(frame.value)
}

function loadRecordFrame(record) {
  stopSimulation()
  frame.value = record.finalFrame
}

function distanceMeters(from, to) {
  if (!from || !to) return Number.POSITIVE_INFINITY
  const earthRadiusM = 6371000
  const toRadians = (value) => value * Math.PI / 180
  const lat1 = toRadians(from.lat)
  const lat2 = toRadians(to.lat)
  const deltaLat = lat2 - lat1
  const deltaLon = toRadians(to.lon - from.lon)
  const haversine = Math.sin(deltaLat / 2) ** 2
    + Math.cos(lat1) * Math.cos(lat2) * Math.sin(deltaLon / 2) ** 2
  return earthRadiusM * 2 * Math.atan2(Math.sqrt(haversine), Math.sqrt(1 - haversine))
}

onUnmounted(() => {
  if (simulationConnection) simulationConnection.disconnect()
})
</script>
