<template></template>

<script setup>
import L from 'leaflet'
import { onUnmounted, watch } from 'vue'

const props = defineProps({
  map: { type: Object, required: true },
  frame: { type: Object, default: null },
  showTruth: { type: Boolean, default: true },
})

let layer = L.layerGroup().addTo(props.map)

const meta = {
  detect_boat: { icon: '/assets/icons/detect-submarine-boat.png', color: '#0284c7', className: 'vessel detect-vessel', size: [88, 88], short: '探' },
  attack_boat: { icon: '/assets/icons/attack-submarine-boat.png', color: '#ea580c', className: 'vessel attack-vessel', size: [96, 96], short: '攻' },
  small_uav: { icon: '/assets/icons/disposable-uav.png', color: '#16a34a', className: 'uav disposable-uav', size: [44, 44], short: '一' },
  medium_uav: { icon: '/assets/icons/recoverable-uav.png', color: '#0f766e', className: 'uav multirotor-uav', size: [52, 52], short: '多' },
  large_uav: { icon: '/assets/icons/large-uav.png', color: '#475569', className: 'uav shore-uav', size: [60, 60], short: '岸' },
  submarine: { icon: '/assets/icons/submarine.png', color: '#dc2626', className: 'submarine', size: [80, 80], short: '潜' },
  hostile_usv: { icon: '/assets/icons/submarine.png', color: '#dc2626', className: 'submarine hostile', size: [80, 80], short: '潜' },
  estimate: { icon: '/assets/icons/submarine.png', color: '#ca8a04', className: 'submarine estimate', size: [72, 72], short: '估' },
}

function zoomScale() {
  return Math.min(1.5, Math.max(0.85, 0.85 + (props.map.getZoom() - 8) * 0.1))
}

function detailLevel() {
  const zoom = props.map.getZoom()
  if (zoom <= 8) return 'far'
  if (zoom >= 12) return 'near'
  return 'mid'
}

function shortLabel(platform, item) {
  const suffix = platform?.name?.match(/\d+(?:-\d+)?$/)?.[0]
  return `${item.short}${suffix || ''}`
}

function uavTypeText(platform) {
  if (platform?.uavType === 'small') return '一次性'
  if (platform?.uavType === 'medium') return '多旋翼'
  if (platform?.uavType === 'large') return '岸基固定翼'
  return ''
}

function markerIcon(platform, kind) {
  const item = meta[kind] || meta.small_uav
  const color = platform.colorStatus || item.color
  const lostClass = platform.status === 'LOST' ? ' lost' : ''
  const scale = zoomScale()
  const width = Math.round(item.size[0] * scale)
  const height = Math.round(item.size[1] * scale)
  const level = detailLevel()
  const icon = L.icon({
    iconUrl: item.icon,
    className: `tactical-platform-icon ${item.className} zoom-${level}${lostClass}`,
    iconSize: [width, height],
    iconAnchor: [width / 2, height / 2],
    tooltipAnchor: [0, height / 2 + 2],
  })
  return { icon, item, level, color }
}

function addPlatform(platform, kind) {
  if (!platform?.position) return
  const markerMeta = markerIcon(platform, kind || platform.kind)
  const marker = L.marker([platform.position.lat, platform.position.lon], {
    icon: markerMeta.icon,
    pane: paneForKind(kind || platform.kind),
  }).addTo(layer)
  const label = markerMeta.level === 'far'
    ? shortLabel(platform, markerMeta.item)
    : [platform.name, uavTypeText(platform)].filter(Boolean).join(' · ')
  const detail = markerMeta.level === 'near'
    ? [
        platform.status,
        platform.speedKn == null ? '' : `${platform.speedKn} kn`,
        platform.batteryRatio == null ? '' : `电量 ${Math.round(platform.batteryRatio * 100)}%`,
      ].filter(Boolean).join(' · ')
    : ''
  marker.bindTooltip(
    `<b>${label}</b>${detail ? `<small>${detail}</small>` : ''}`,
    {
      permanent: true,
      direction: 'bottom',
      className: `platform-map-label zoom-${markerMeta.level} ${markerMeta.item.className}`,
      opacity: 1,
      interactive: false,
    },
  )
}

function paneForKind(kind) {
  if (kind?.endsWith('_uav')) return 'uavSymbols'
  if (kind === 'submarine' || kind === 'hostile_usv') return 'submarineSymbols'
  if (kind === 'estimate') return 'estimateSymbols'
  return 'vesselSymbols'
}

function render() {
  layer.clearLayers()
  const frame = props.frame
  if (!frame) return
  const detectBoats = frame.detectBoats?.length ? frame.detectBoats : [frame.detectBoat]
  detectBoats.forEach((boat) => addPlatform(boat, 'detect_boat'))
  addPlatform(frame.attackBoat, 'attack_boat')
  frame.uavs
    ?.filter((uav) => uav.status !== 'READY_HOME' || uav.homeType === 'shore')
    .forEach((uav) => addPlatform(uav, `${uav.uavType || 'small'}_uav`))
  if (props.showTruth) addPlatform(frame.targetTruth || frame.submarineTruth, 'hostile_usv')
  if (frame.submarineEstimate?.position) {
    addPlatform({
      name: '估计目标',
      position: frame.submarineEstimate.position,
      headingDeg: frame.submarineEstimate.estimatedHeadingDeg,
      speedKn: frame.submarineEstimate.estimatedSpeedKn,
      status: frame.submarineEstimate.source,
    }, 'estimate')
  }
}

const symbolPanes = {
  uavSymbols: 610,
  vesselSymbols: 630,
  estimateSymbols: 650,
  submarineSymbols: 670,
}

Object.entries(symbolPanes).forEach(([name, zIndex]) => {
  if (!props.map.getPane(name)) props.map.createPane(name)
  props.map.getPane(name).style.zIndex = zIndex
})

watch(() => [props.frame, props.showTruth], render, { immediate: true, deep: true })
props.map.on('zoomend', render)

onUnmounted(() => {
  props.map.off('zoomend', render)
  layer.remove()
})
</script>
