<template></template>

<script setup>
import L from 'leaflet'
import { onUnmounted, watch } from 'vue'

const props = defineProps({
  map: { type: Object, required: true },
  missile: { type: Object, default: null },
})

let layer = L.layerGroup().addTo(props.map)

function interpolate(from, to, progress) {
  return [
    from.lat + (to.lat - from.lat) * progress,
    from.lon + (to.lon - from.lon) * progress,
  ]
}

function missileIcon(progress) {
  return L.divIcon({
    className: 'missile-marker',
    html: `
      <span class="missile-body">
        <img src="/assets/icons/missile.png" alt="" />
      </span>
      <b>${Math.round(progress * 100)}%</b>
    `,
    iconSize: [64, 38],
    iconAnchor: [25, 19],
  })
}

watch(
  () => props.missile,
  (missile) => {
    layer.clearLayers()
    if (!missile?.from || !missile?.to) return
    const from = [missile.from.lat, missile.from.lon]
    const to = [missile.to.lat, missile.to.lon]
    const progress = missile.progress || 0
    const current = interpolate(missile.from, missile.to, progress)

    L.polyline([from, to], {
      color: '#dc2626',
      weight: 4,
      opacity: 0.88,
      dashArray: missile.active ? '12 8' : null,
    }).bindTooltip('攻击解验证航迹').addTo(layer)

    L.polyline([from, current], {
      color: '#f97316',
      weight: 6,
      opacity: 0.65,
    }).addTo(layer)

    if (missile.active) {
      L.marker(current, { icon: missileIcon(progress) }).bindTooltip('导弹飞行中').addTo(layer)
      L.circleMarker(current, {
        radius: 7,
        color: '#991b1b',
        fillColor: '#f97316',
        fillOpacity: 0.9,
        weight: 2,
      }).addTo(layer)
    } else {
      const hit = missile.result === 'hit'
      L.circle(to, {
        radius: hit ? 1100 : 520,
        color: hit ? '#f97316' : '#ef4444',
        fillColor: hit ? '#fed7aa' : '#fecaca',
        fillOpacity: hit ? 0.3 : 0.18,
        weight: 3,
      }).bindTooltip(hit ? '攻击解满足约束' : '攻击解未满足约束').addTo(layer)
      L.circle(to, {
        radius: hit ? 420 : 220,
        color: '#dc2626',
        fillColor: '#f97316',
        fillOpacity: hit ? 0.42 : 0.18,
        weight: 2,
      }).addTo(layer)
    }
  },
  { immediate: true, deep: true },
)

onUnmounted(() => layer.remove())
</script>
