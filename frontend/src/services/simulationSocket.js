const DEFAULT_URL = 'ws://127.0.0.1:8001/ws/simulation'

export function connectSimulation({
  onOpen,
  onClose,
  onFrame,
  onControl,
  options = {},
}) {
  const url = new URL(import.meta.env.VITE_SIM_WS_URL || DEFAULT_URL)
  url.searchParams.set('detectUavCount', String(options.detectUavCount ?? 3))
  url.searchParams.set('attackUavCount', String(options.attackUavCount ?? 3))

  Object.entries(options).forEach(([key, value]) => {
    if (typeof value === 'number') url.searchParams.set(key, String(value))
    if (typeof value === 'string') url.searchParams.set(key, value)
  })

  const socket = new WebSocket(url.toString())

  socket.addEventListener('open', () => onOpen?.())
  socket.addEventListener('close', () => onClose?.())
  socket.addEventListener('error', () => onClose?.())
  socket.addEventListener('message', (event) => {
    try {
      const message = JSON.parse(event.data)
      if (message?.type === 'controlAck') {
        onControl?.(message)
        return
      }
      onFrame?.(message)
    } catch (error) {
      console.error('仿真状态帧解析失败', error)
    }
  })

  function sendControl(action) {
    if (socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ action }))
      return true
    }
    return false
  }

  return {
    disconnect: () => socket.close(),
    pause: () => sendControl('pause'),
    resume: () => sendControl('resume'),
  }
}
