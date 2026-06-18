const COLORS = {
  detect_boat_1: '#0284c7',
  detect_boat_2: '#38bdf8',
  attack_boat: '#ea580c',
  submarine: '#dc2626',
  small: '#16a34a',
  medium: '#7c3aed',
  large: '#0f766e',
}

const UAV_TYPE_NAMES = {
  small: '一次性无人机',
  medium: '可回收无人机',
  large: '岸基无人机',
}

function collectSeries(frame) {
  const detectBoats = frame.detectBoats?.length
    ? frame.detectBoats
    : [frame.detectBoat].filter(Boolean)
  const target = frame.targetTruth || frame.submarineTruth
  return [
    ...detectBoats.map((boat, index) => ({
      name: boat.name || `探潜艇${index + 1}`,
      color: COLORS[boat.id] || COLORS[`detect_boat_${index + 1}`],
      track: boat.track || [],
      width: 4,
    })),
    {
      name: frame.attackBoat?.name || '攻潜艇',
      color: COLORS.attack_boat,
      track: frame.attackBoat?.track || [],
      width: 4,
    },
    ...(target
      ? [{
          name: target.name || '目标潜艇',
          color: COLORS.submarine,
          track: target.track || [],
          width: 4,
        }]
      : []),
    ...(frame.uavs || [])
      .filter((uav) => (uav.track || []).length > 1)
      .map((uav) => ({
        name: `${uav.name} · ${UAV_TYPE_NAMES[uav.uavType] || '无人机'}`,
        color: COLORS[uav.uavType] || '#2563eb',
        track: uav.track || [],
        detailTrack: Number.isInteger(uav.trackingStartIndex)
          ? (uav.track || []).slice(uav.trackingStartIndex)
          : [],
        width: 3,
      })),
  ].filter((series) => series.track.length > 0)
}

function dataBounds(series, configuredBounds) {
  const points = series.flatMap((item) => item.track)
  if (!points.length && configuredBounds) return configuredBounds
  const lats = points.map((point) => point.lat)
  const lons = points.map((point) => point.lon)
  const south = Math.min(...lats)
  const north = Math.max(...lats)
  const west = Math.min(...lons)
  const east = Math.max(...lons)
  const latPad = Math.max((north - south) * 0.1, 0.015)
  const lonPad = Math.max((east - west) * 0.1, 0.015)
  return {
    south: south - latPad,
    north: north + latPad,
    west: west - lonPad,
    east: east + lonPad,
  }
}

function drawGrid(ctx, plot, bounds) {
  ctx.fillStyle = '#eaf5f8'
  ctx.fillRect(plot.x, plot.y, plot.width, plot.height)
  ctx.strokeStyle = '#a7cbd5'
  ctx.lineWidth = 1
  ctx.font = '22px "Microsoft YaHei", sans-serif'
  ctx.fillStyle = '#466775'
  for (let index = 0; index <= 8; index += 1) {
    const x = plot.x + plot.width * index / 8
    const y = plot.y + plot.height * index / 8
    ctx.beginPath()
    ctx.moveTo(x, plot.y)
    ctx.lineTo(x, plot.y + plot.height)
    ctx.moveTo(plot.x, y)
    ctx.lineTo(plot.x + plot.width, y)
    ctx.stroke()
    const lon = bounds.west + (bounds.east - bounds.west) * index / 8
    const lat = bounds.north - (bounds.north - bounds.south) * index / 8
    ctx.fillText(`${lon.toFixed(3)}°E`, x - 34, plot.y + plot.height + 32)
    ctx.fillText(`${lat.toFixed(3)}°N`, 12, y + 7)
  }
  ctx.strokeStyle = '#4f8190'
  ctx.lineWidth = 2
  ctx.strokeRect(plot.x, plot.y, plot.width, plot.height)
}

function drawSeries(ctx, series, project) {
  series.forEach((item) => {
    if (item.track.length < 2) return
    ctx.beginPath()
    item.track.forEach((point, index) => {
      const projected = project(point)
      if (index === 0) ctx.moveTo(projected.x, projected.y)
      else ctx.lineTo(projected.x, projected.y)
    })
    ctx.strokeStyle = item.color
    ctx.lineWidth = item.width
    ctx.lineCap = 'round'
    ctx.lineJoin = 'round'
    ctx.globalAlpha = 0.9
    ctx.stroke()
    ctx.globalAlpha = 1
    const end = project(item.track[item.track.length - 1])
    ctx.beginPath()
    ctx.arc(end.x, end.y, 7, 0, Math.PI * 2)
    ctx.fillStyle = item.color
    ctx.fill()
    ctx.strokeStyle = '#ffffff'
    ctx.lineWidth = 2
    ctx.stroke()
  })
}

function drawLegend(ctx, series, x, y, maxHeight) {
  ctx.font = '24px "Microsoft YaHei", sans-serif'
  ctx.fillStyle = '#0f172a'
  ctx.fillText('航迹颜色图例', x, y)
  let cursorY = y + 42
  series.forEach((item) => {
    if (cursorY > maxHeight) return
    ctx.strokeStyle = item.color
    ctx.lineWidth = item.width + 1
    ctx.beginPath()
    ctx.moveTo(x, cursorY)
    ctx.lineTo(x + 54, cursorY)
    ctx.stroke()
    ctx.beginPath()
    ctx.arc(x + 27, cursorY, 5, 0, Math.PI * 2)
    ctx.fillStyle = item.color
    ctx.fill()
    ctx.fillStyle = '#334155'
    ctx.font = '20px "Microsoft YaHei", sans-serif'
    ctx.fillText(item.name, x + 68, cursorY + 7)
    cursorY += 38
  })
}

function drawTrackingInsets(ctx, series, x, startY) {
  const trackingSeries = series
    .filter((item) => item.detailTrack?.length > 2)
    .slice(0, 2)
  trackingSeries.forEach((item, index) => {
    const box = { x, y: startY + index * 285, width: 315, height: 235 }
    const lats = item.detailTrack.map((point) => point.lat)
    const lons = item.detailTrack.map((point) => point.lon)
    const south = Math.min(...lats)
    const north = Math.max(...lats)
    const west = Math.min(...lons)
    const east = Math.max(...lons)
    const latPad = Math.max((north - south) * 0.12, 0.0008)
    const lonPad = Math.max((east - west) * 0.12, 0.0008)
    const bounds = {
      south: south - latPad,
      north: north + latPad,
      west: west - lonPad,
      east: east + lonPad,
    }
    const project = (point) => ({
      x: box.x + (point.lon - bounds.west) / (bounds.east - bounds.west) * box.width,
      y: box.y + (bounds.north - point.lat) / (bounds.north - bounds.south) * box.height,
    })
    ctx.fillStyle = '#eef8fa'
    ctx.fillRect(box.x, box.y, box.width, box.height)
    ctx.strokeStyle = '#8eb9c5'
    ctx.lineWidth = 1
    ctx.strokeRect(box.x, box.y, box.width, box.height)
    ctx.beginPath()
    item.detailTrack.forEach((point, pointIndex) => {
      const projected = project(point)
      if (pointIndex === 0) ctx.moveTo(projected.x, projected.y)
      else ctx.lineTo(projected.x, projected.y)
    })
    ctx.strokeStyle = item.color
    ctx.lineWidth = 4
    ctx.lineCap = 'round'
    ctx.lineJoin = 'round'
    ctx.stroke()
    ctx.fillStyle = '#334155'
    ctx.font = '18px "Microsoft YaHei", sans-serif'
    ctx.fillText(`${item.name} 跟踪局部放大`, box.x, box.y - 10)
  })
}

export function renderTrackImage(frame) {
  if (!frame) throw new Error('当前没有可导出的仿真航迹')
  const canvas = document.createElement('canvas')
  canvas.width = 1800
  canvas.height = 1200
  const ctx = canvas.getContext('2d')
  const series = collectSeries(frame)
  const bounds = dataBounds(series, frame.params?.area?.bounds)
  const plot = { x: 130, y: 120, width: 1250, height: 930 }
  const project = (point) => ({
    x: plot.x + (point.lon - bounds.west) / (bounds.east - bounds.west) * plot.width,
    y: plot.y + (bounds.north - point.lat) / (bounds.north - bounds.south) * plot.height,
  })

  ctx.fillStyle = '#f8fafc'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.fillStyle = '#0f172a'
  ctx.font = 'bold 38px "Microsoft YaHei", sans-serif'
  ctx.fillText('艇机协同反潜任务航迹图', 70, 62)
  ctx.fillStyle = '#475569'
  ctx.font = '22px "Microsoft YaHei", sans-serif'
  ctx.fillText(
    `仿真时间 ${Math.round(frame.timeS || 0)} s  ·  圆点表示当前位置  ·  无人机执行前出搜索、局部确认与持续跟踪`,
    70,
    96,
  )
  drawGrid(ctx, plot, bounds)
  drawSeries(ctx, series, project)
  drawLegend(ctx, series, 1430, 150, 1030)
  drawTrackingInsets(ctx, series, 1430, 485)
  ctx.fillStyle = '#64748b'
  ctx.font = '18px "Microsoft YaHei", sans-serif'
  ctx.fillText(`生成时间：${new Date().toLocaleString()}`, 70, 1160)
  return canvas
}

export function saveTrackImage(frame) {
  const canvas = renderTrackImage(frame)
  canvas.toBlob((blob) => {
    if (!blob) return
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `反潜航迹图_${Math.round(frame.timeS || 0)}s.png`
    link.click()
    URL.revokeObjectURL(url)
  }, 'image/png')
}
