<template></template>

<script setup>
import L from 'leaflet'
import { onUnmounted, watch } from 'vue'

const props = defineProps({
  map: { type: Object, required: true },
  area: { type: Object, default: null },
})

let layer = L.layerGroup().addTo(props.map)

if (!props.map.getPane('tacticalSituation')) {
  props.map.createPane('tacticalSituation')
  props.map.getPane('tacticalSituation').style.zIndex = 370
  props.map.getPane('tacticalSituation').style.pointerEvents = 'none'
}

function render() {
  const area = props.area
  layer.clearLayers()
  if (!area?.center || props.map.getZoom() <= 8) return
  ;(area.heat || []).forEach((item) => {
    L.circle([item.center.lat, item.center.lon], {
      pane: 'tacticalSituation',
      radius: item.radiusM,
      color: '#f59e0b',
      fillColor: '#f97316',
      fillOpacity: Math.max(0.06, 0.18 * (item.weight || 0.3)),
      weight: 0,
    }).addTo(layer)
  })
  L.circle([area.center.lat, area.center.lon], {
    pane: 'tacticalSituation',
    radius: area.radiusM,
    color: '#eab308',
    fillColor: '#fde047',
    fillOpacity: 0.16,
    weight: 1.5,
    dashArray: '6 6',
  }).addTo(layer)
}

watch(() => props.area, render, { immediate: true, deep: true })
props.map.on('zoomend', render)

onUnmounted(() => {
  props.map.off('zoomend', render)
  layer.remove()
})
</script>
