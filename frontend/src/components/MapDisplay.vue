<template>
  <div class="map-wrap">
    <div ref="mapEl" class="map"></div>
    <div class="nautical-chart-key" aria-hidden="true">
      <b>N</b>
      <i></i>
      <span>{{ baseMapMode === 'chart' ? '海深海图' : '普通地图' }}</span>
    </div>
    <div v-if="attackStatus" :class="['attack-status', attackStatus.tone]">
      <img src="/assets/icons/missile.png" alt="" />
      <span>
        <small>{{ attackStatus.kicker }}</small>
        <strong>{{ attackStatus.title }}</strong>
      </span>
      <b>{{ attackStatus.detail }}</b>
    </div>
    <SonarRangeLayer
      v-if="map"
      :map="map"
      :frame="frame"
      :show-sonar-ranges="showSonarRanges"
      :show-uav-ranges="showUavRanges"
      :show-attack-ranges="showAttackRanges"
    />
    <TrackLayer v-if="map" :map="map" :frame="frame" :show-truth="showTruth" />
    <SonarContactLayer v-if="map" :map="map" :contacts="frame?.sonarContactHistory || []" />
    <MagneticLayer v-if="map" :map="map" :points="frame?.magneticAnomalies || []" />
    <ProbabilityAreaLayer v-if="map" :map="map" :area="frame?.probabilityArea" />
    <MissileLayer v-if="map" :map="map" :missile="frame?.missile" />
    <PlatformLayer v-if="map" :map="map" :frame="frame" :show-truth="showTruth" />
  </div>
</template>

<script setup>
import L from 'leaflet'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import PlatformLayer from './PlatformLayer.vue'
import TrackLayer from './TrackLayer.vue'
import SonarRangeLayer from './SonarRangeLayer.vue'
import SonarContactLayer from './SonarContactLayer.vue'
import MagneticLayer from './MagneticLayer.vue'
import ProbabilityAreaLayer from './ProbabilityAreaLayer.vue'
import MissileLayer from './MissileLayer.vue'

const props = defineProps({
  frame: { type: Object, default: null },
  showTruth: { type: Boolean, default: true },
  showSonarRanges: { type: Boolean, default: true },
  showUavRanges: { type: Boolean, default: true },
  showAttackRanges: { type: Boolean, default: true },
  baseMapMode: { type: String, default: 'street' },
})

const attackStatus = computed(() => {
  const missile = props.frame?.missile
  if (missile?.active) {
    return {
      tone: 'launch',
      kicker: '武器已发射',
      title: '导弹飞行中',
      detail: `${Math.round((missile.progress || 0) * 100)}%`,
    }
  }
  if (missile?.impact) {
    const hit = missile.result === 'hit'
    return {
      tone: hit ? 'hit' : 'miss',
      kicker: '战果评估',
      title: hit ? '攻击约束满足' : '攻击未满足约束',
      detail: hit ? '命中' : '未命中',
    }
  }
  if (props.frame?.phase === 'ATTACK_SOLUTION') {
    return {
      tone: 'ready',
      kicker: '攻击准备',
      title: '攻击解已生成',
      detail: '攻潜艇正在进入 8 km 发射区',
    }
  }
  return null
})

const mapEl = ref(null)
const map = ref(null)
let streetBaseLayer = null
let oceanBaseLayer = null
let oceanReferenceLayer = null
let seamarkLayer = null

function applyBaseMapMode() {
  if (!map.value) return
  const chartMode = props.baseMapMode === 'chart'
  const chartLayers = [oceanBaseLayer, oceanReferenceLayer, seamarkLayer]
  chartLayers.forEach((layer) => {
    if (!layer) return
    if (chartMode && !map.value.hasLayer(layer)) layer.addTo(map.value)
    if (!chartMode && map.value.hasLayer(layer)) map.value.removeLayer(layer)
  })
  if (streetBaseLayer) {
    if (!chartMode && !map.value.hasLayer(streetBaseLayer)) {
      streetBaseLayer.addTo(map.value)
    }
    if (chartMode && map.value.hasLayer(streetBaseLayer)) {
      map.value.removeLayer(streetBaseLayer)
    }
  }
}

onMounted(() => {
  map.value = L.map(mapEl.value, {
    zoomControl: false,
    attributionControl: true,
    zoomAnimation: false,
    markerZoomAnimation: false,
  }).setView([23.8, 122.257278], 9)

  L.control.zoom({ position: 'bottomright' }).addTo(map.value)
  map.value.attributionControl.setPosition('bottomleft')

  streetBaseLayer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    minZoom: 2,
    maxZoom: 18,
    className: 'street-base-tiles',
    attribution: '&copy; OpenStreetMap contributors',
  })

  oceanBaseLayer = L.tileLayer(
    'https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}',
    {
      minZoom: 2,
      maxNativeZoom: 16,
      maxZoom: 18,
      className: 'ocean-bathymetry-tiles',
      attribution: 'Ocean Basemap &copy; Esri, GEBCO, NOAA and contributors',
    },
  )

  map.value.createPane('oceanReference')
  map.value.getPane('oceanReference').style.zIndex = 255
  map.value.getPane('oceanReference').style.pointerEvents = 'none'
  oceanReferenceLayer = L.tileLayer(
    'https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Reference/MapServer/tile/{z}/{y}/{x}',
    {
      pane: 'oceanReference',
      minZoom: 2,
      maxNativeZoom: 16,
      maxZoom: 18,
      opacity: 0.9,
      className: 'ocean-reference-tiles',
      attribution: '海底地形与深度标注 &copy; Esri',
    },
  )

  map.value.createPane('nauticalChart')
  map.value.getPane('nauticalChart').style.zIndex = 260
  map.value.getPane('nauticalChart').style.pointerEvents = 'none'
  seamarkLayer = L.tileLayer('https://tiles.openseamap.org/seamark/{z}/{x}/{y}.png', {
    pane: 'nauticalChart',
    minZoom: 5,
    maxZoom: 18,
    opacity: 0.9,
    className: 'nautical-seamark-tiles',
    attribution: '航海标志 &copy; OpenSeaMap',
  })
  applyBaseMapMode()

  const bounds = [[23.44, 121.867278], [24.16, 122.647278]]
  const waterBounds = [[23.38, 121.807278], [24.22, 122.747278]]
  map.value.createPane('baseGeography')
  map.value.getPane('baseGeography').style.zIndex = 330
  map.value.getPane('baseGeography').style.pointerEvents = 'none'
  map.value.createPane('chartGrid')
  map.value.getPane('chartGrid').style.zIndex = 300
  map.value.getPane('chartGrid').style.pointerEvents = 'none'

  for (let lat = 23.4; lat <= 24.2; lat += 0.1) {
    L.polyline([[lat, 121.807278], [lat, 122.747278]], {
      pane: 'chartGrid',
      color: '#477c8e',
      weight: 0.7,
      opacity: 0.22,
      dashArray: '2 6',
      interactive: false,
    }).addTo(map.value)
  }
  for (let lon = 121.807278; lon <= 122.747278; lon += 0.1) {
    L.polyline([[23.38, lon], [24.22, lon]], {
      pane: 'chartGrid',
      color: '#477c8e',
      weight: 0.7,
      opacity: 0.22,
      dashArray: '2 6',
      interactive: false,
    }).addTo(map.value)
  }

  L.rectangle(waterBounds, {
    pane: 'baseGeography',
    color: '#64748b',
    weight: 1,
    fillOpacity: 0,
    dashArray: '4 7',
  }).bindTooltip('可航行虚拟外海边界').addTo(map.value)

  L.rectangle(bounds, {
    pane: 'baseGeography',
    color: '#0f766e',
    weight: 2,
    fillColor: '#dbeafe',
    fillOpacity: 0.08,
  }).bindTooltip('虚拟训练海域边界').addTo(map.value)

  L.polyline([[23.80, 121.867278], [23.80, 122.647278]], {
    pane: 'baseGeography',
    color: '#0f172a',
    weight: 2,
    dashArray: '10 8',
  }).bindTooltip('虚拟封控线').addTo(map.value)

  map.value.fitBounds(waterBounds, { padding: [18, 18] })
})

watch(() => props.baseMapMode, applyBaseMapMode)

onUnmounted(() => {
  if (map.value) map.value.remove()
})
</script>
