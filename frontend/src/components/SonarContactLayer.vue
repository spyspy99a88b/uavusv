<template></template>

<script setup>
import L from 'leaflet'
import { onUnmounted, watch } from 'vue'

const props = defineProps({
  map: { type: Object, required: true },
  contacts: { type: Array, default: () => [] },
})

let layer = L.layerGroup().addTo(props.map)

if (!props.map.getPane('tacticalInfo')) {
  props.map.createPane('tacticalInfo')
  props.map.getPane('tacticalInfo').style.zIndex = 450
}

function render() {
  layer.clearLayers()
  if (props.map.getZoom() <= 8) return
  props.contacts.slice(-60).forEach((contact) => {
    if (!contact.position) return
    const color = contact.sensorMode === 'fine_towed_array' ? '#2563eb' : '#38bdf8'
    L.circleMarker([contact.position.lat, contact.position.lon], {
      pane: 'tacticalInfo',
      radius: 2 + (contact.confidence || 0) * 2.5,
      color,
      fillColor: color,
      fillOpacity: 0.58,
      weight: 0.8,
    }).bindTooltip(`${contact.platformName || contact.platformId} ${contact.sensorMode}`).addTo(layer)
  })
}

watch(() => props.contacts, render, { immediate: true, deep: true })
props.map.on('zoomend', render)

onUnmounted(() => {
  props.map.off('zoomend', render)
  layer.remove()
})
</script>
