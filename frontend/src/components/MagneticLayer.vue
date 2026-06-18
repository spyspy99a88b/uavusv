<template></template>

<script setup>
import L from 'leaflet'
import { onUnmounted, watch } from 'vue'

const props = defineProps({
  map: { type: Object, required: true },
  points: { type: Array, default: () => [] },
})

let layer = L.layerGroup().addTo(props.map)

if (!props.map.getPane('tacticalInfo')) {
  props.map.createPane('tacticalInfo')
  props.map.getPane('tacticalInfo').style.zIndex = 450
}

function render() {
  layer.clearLayers()
  if (props.map.getZoom() <= 8) return
  props.points.forEach((point) => {
    L.circleMarker([point.position.lat, point.position.lon], {
      pane: 'tacticalInfo',
      radius: Math.min(6, 2 + point.confidence * 4),
      color: '#16a34a',
      fillColor: '#bef264',
      fillOpacity: 0.72,
      weight: 0.8,
    }).bindTooltip(`${point.uavId} ${point.signalNt} nT`).addTo(layer)
  })
}

watch(() => props.points, render, { immediate: true, deep: true })
props.map.on('zoomend', render)

onUnmounted(() => {
  props.map.off('zoomend', render)
  layer.remove()
})
</script>
