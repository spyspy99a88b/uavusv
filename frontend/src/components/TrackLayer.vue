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

function trail(track, maxPoints) {
  if (!track?.length) return []
  const recent = track.slice(-maxPoints)
  const sampleEvery = Math.max(1, Math.ceil(recent.length / 48))
  const sampled = recent.filter((_, index) => index % sampleEvery === 0)
  const last = recent[recent.length - 1]
  if (sampled[sampled.length - 1] !== last) sampled.push(last)
  return sampled
}

function line(track, color, weight = 1.4, platform = null, maxPoints = 60, dashArray = null) {
  if (!track?.length) return
  const points = trail(track, maxPoints).map((p) => [p.lat, p.lon])
  if (platform?.position) {
    const currentPosition = [platform.position.lat, platform.position.lon]
    const lastPoint = points[points.length - 1]
    if (!lastPoint || lastPoint[0] !== currentPosition[0] || lastPoint[1] !== currentPosition[1]) {
      points.push(currentPosition)
    } else {
      points[points.length - 1] = currentPosition
    }
  }
  if (points.length < 2) return
  L.polyline(points, {
    pane: 'platformTracks',
    color,
    weight,
    opacity: 0.72,
    lineCap: 'round',
    lineJoin: 'round',
    dashArray,
  }).addTo(layer)
}

if (!props.map.getPane('platformTracks')) {
  props.map.createPane('platformTracks')
  props.map.getPane('platformTracks').style.zIndex = 410
  props.map.getPane('platformTracks').style.pointerEvents = 'none'
}

function render() {
  layer.clearLayers()
  const frame = props.frame
  const zoom = props.map.getZoom()
  if (!frame || zoom <= 8) return
  const near = zoom >= 12
  const vesselTrailLength = near ? 90 : 48
  const detectBoats = frame.detectBoats?.length ? frame.detectBoats : [frame.detectBoat]
  detectBoats.forEach((boat) => line(boat?.track, '#0284c7', 1.35, boat, vesselTrailLength))
  line(frame.attackBoat?.track, '#ea580c', 1.45, frame.attackBoat, vesselTrailLength)
  const target = frame.targetTruth || frame.submarineTruth
  if (props.showTruth) line(target?.track, '#ef4444', 1.45, target, vesselTrailLength)
  line(
    frame.estimateTrack,
    '#eab308',
    1.15,
    frame.submarineEstimate,
    near ? 64 : 40,
    '4 5',
  )
  const uavTrackColors = {
    small: '#16a34a',
    medium: '#7c3aed',
    large: '#0f766e',
  }
  frame.uavs?.filter((uav) => uav.status !== 'READY_HOME').forEach((uav) => {
    line(
      uav.track,
      uavTrackColors[uav.uavType] || '#2563eb',
      1.15,
      uav,
      near ? 120 : 60,
    )
  })
}

watch(() => [props.frame, props.showTruth], render, { immediate: true, deep: true })
props.map.on('zoomend', render)

onUnmounted(() => {
  props.map.off('zoomend', render)
  layer.remove()
})
</script>
