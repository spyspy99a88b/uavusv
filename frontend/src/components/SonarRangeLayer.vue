<template></template>

<script setup>
import L from 'leaflet'
import { onUnmounted, watch } from 'vue'

const props = defineProps({
  map: { type: Object, required: true },
  frame: { type: Object, default: null },
  showSonarRanges: { type: Boolean, default: true },
  showUavRanges: { type: Boolean, default: true },
  showAttackRanges: { type: Boolean, default: true },
})

let layer = L.layerGroup().addTo(props.map)

if (!props.map.getPane('sensorRanges')) {
  props.map.createPane('sensorRanges')
  props.map.getPane('sensorRanges').style.zIndex = 380
  props.map.getPane('sensorRanges').style.pointerEvents = 'none'
}

function rangeCircle(platform, radius, options, label) {
  if (!platform?.position || !radius) return
  const center = L.latLng(platform.position.lat, platform.position.lon)
  L.circle(center, {
    pane: 'sensorRanges',
    radius,
    fillOpacity: 0,
    interactive: false,
    ...options,
  }).bindTooltip(
    `${platform.name} · ${label} ${(radius / 1000).toFixed(radius < 1000 ? 1 : 0)} km`,
  ).addTo(layer)
}

function sonarCircles(platform, color, fillColor, dashed = false) {
  if (!platform?.position || !platform.sonarRangeM) return
  rangeCircle(platform, platform.sonarRangeM, {
    color,
    weight: 1.35,
    opacity: 0.5,
    dashArray: dashed ? '9 7' : null,
  }, `${platform.sonarLabel || '声纳'}最大探测`)
  const stableActualRadius = platform.sonarStableRangeM
    || platform.sonarEffectiveRangeM
  rangeCircle(platform, stableActualRadius, {
    color,
    weight: 1,
    opacity: 0.32,
    dashArray: dashed ? '3 7' : '4 5',
  }, '稳定跟踪')
  const center = L.latLng(platform.position.lat, platform.position.lon)
  L.circle(center, {
    pane: 'sensorRanges',
    radius: platform.sonarRangeM,
    stroke: false,
    fillColor,
    fillOpacity: 0.012,
    interactive: false,
  }).addTo(layer)
}

function attackCircle(platform) {
  if (!platform?.position || !platform.attackRangeM) return
  const center = L.latLng(platform.position.lat, platform.position.lon)
  L.circle(center, {
    pane: 'sensorRanges',
    radius: platform.attackRangeM,
    color: '#dc2626',
    weight: 2,
    fillOpacity: 0,
    dashArray: '12 6 2 6',
  }).bindTooltip(`攻击解有效范围 ${(platform.attackRangeM / 1000).toFixed(0)} km`).addTo(layer)
}

function uavCircle(uav) {
  const hiddenStatuses = new Set(['READY_HOME', 'CHARGING', 'CRASH_USED', 'LOST'])
  if (!uav?.position || !uav.sensorRadiusM || hiddenStatuses.has(uav.status)) return
  rangeCircle(uav, uav.sensorRadiusM, {
    color: uav.colorStatus || '#16a34a',
    weight: 1.8,
    opacity: 0.82,
    fillColor: uav.colorStatus || '#16a34a',
    fillOpacity: 0.035,
    dashArray: '5 4',
  }, '磁探范围')
}

function render() {
  const frame = props.frame
  layer.clearLayers()
  if (!frame) return

  if (props.showSonarRanges) {
    const detectBoats = frame.detectBoats?.length ? frame.detectBoats : [frame.detectBoat]
    detectBoats.forEach((boat) => sonarCircles(boat, '#0284c7', '#38bdf8'))
    sonarCircles(frame.attackBoat, '#ea580c', '#fb923c', true)
  }

  if (props.showAttackRanges) attackCircle(frame.attackBoat)
  if (props.showUavRanges) {
    frame.uavs?.forEach(uavCircle)
  }
}

watch(
  () => [
    props.frame,
    props.showSonarRanges,
    props.showUavRanges,
    props.showAttackRanges,
  ],
  render,
  { immediate: true, deep: true },
)
props.map.on('zoomend', render)

onUnmounted(() => {
  props.map.off('zoomend', render)
  layer.remove()
})
</script>
