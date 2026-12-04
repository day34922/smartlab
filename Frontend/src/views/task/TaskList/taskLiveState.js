/**
 * 任务运行时的“设备实时状态”行。
 *
 * 规则：这一步改什么参数，就只显示那个参数的当前值。
 *  - 目标脉冲位置 / 点动     → 当前脉冲位置（按目标轴取 Z/Y/X 对应属性）
 *  - 目标压力               → 当前压力
 *  - 气体流量               → 当前气体流量
 *  - 目标温度 / 保温温度     → 当前温度
 *  - 加热（目标温度N + 加热时间N） → 当前温度 + 当前时间（按已运行时长推算第几段）
 *  - 打开 / 闭合 / 关闭电磁阀 → 当前状态（已打开 / 已闭合 / 已关闭）
 *  - 设置报警温度           → 不显示（报警阈值不是实时状态）
 */

const AXIS_BY_CAPABILITY = {
  capability_1: 'Z',
  capability_2: 'Y',
  capability_3: 'X',
  capability_4: 'Z',
  capability_5: 'Y',
  capability_6: 'X',
}

const AXIS_ATTR = {
  Z: { key: 'attribute_2', label: 'Z 轴脉冲位置' },
  Y: { key: 'attribute_4', label: 'Y 轴脉冲位置' },
  X: { key: 'attribute_6', label: 'X 轴脉冲位置' },
}

const isBlank = value => value === undefined || value === null || value === ''

const toNumber = (value) => {
  const num = Number(value)
  return Number.isFinite(num) ? num : null
}

const formatNumber = (value, decimals = 1) => {
  const num = toNumber(value)
  if (num === null) return '--'
  return decimals > 0 ? num.toFixed(decimals) : String(Math.round(num))
}

const formatDuration = (seconds) => {
  const total = Math.max(0, Math.round(Number(seconds) || 0))
  const minutes = Math.floor(total / 60)
  const rest = total % 60
  return `${minutes} 分 ${rest} 秒`
}

const findParam = (parameters, predicate) => (parameters || []).find(item => predicate(item?.label || '', item))

const parseBool = (value) => {
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return value !== 0
  const raw = String(value ?? '').trim().toLowerCase()
  if (['true', '1', 'on', 'open', 'opened', 'yes'].includes(raw)) return true
  if (['false', '0', 'off', 'close', 'closed', 'no'].includes(raw)) return false
  return null
}

/** 开关类状态文案：气密连接器用“闭合 / 打开”，其余用“打开 / 关闭” */
const formatSwitchState = (value, closedSemantic) => {
  const bool = parseBool(value)
  if (bool === null) return '--'
  if (closedSemantic) return bool ? '已闭合' : '已打开'
  return bool ? '已打开' : '已关闭'
}

function axisOf(capabilityName, parameters) {
  const fixed = AXIS_BY_CAPABILITY[capabilityName]
  if (fixed) return fixed
  const axisParam = findParam(parameters, label => label.includes('目标轴') || label.includes('轴'))
  const raw = String(axisParam?.value ?? '').toUpperCase()
  if (raw.includes('Z')) return 'Z'
  if (raw.includes('Y')) return 'Y'
  if (raw.includes('X')) return 'X'
  return null
}

function elapsedSeconds(step, now) {
  const start = step?.startTime ? new Date(step.startTime).getTime() : null
  if (!start || Number.isNaN(start)) return 0
  const end = step?.endTime ? new Date(step.endTime).getTime() : null
  const stop = end && !Number.isNaN(end) ? end : Number(now) || Date.now()
  return Math.max(0, Math.round((stop - start) / 1000))
}

/** 加热能力：按 加热时间N 的累计时长判断当前执行到第几段 */
function resolveHeatStage(parameters, elapsed) {
  const stages = []
  for (let index = 1; index <= 10; index++) {
    const temp = findParam(parameters, label => label === `目标温度${index}`)
    const duration = findParam(parameters, label => label === `加热时间${index}`)
    if (!temp?.hasValue && !duration?.hasValue) continue
    stages.push({
      index,
      temp,
      duration,
      seconds: Math.max(0, Number(duration?.value) || 0) * 60,
    })
  }
  if (!stages.length) return null
  let acc = 0
  for (const stage of stages) {
    acc += stage.seconds
    if (elapsed <= acc) return stage
  }
  return stages[stages.length - 1]
}

/**
 * @returns {{ rows: {label: string, value: string}[], lines: string[] }}
 */
export function buildLiveStateRows({
  capabilityName,
  capabilityTitle,
  parameters,
  attributes,
  step,
  now,
} = {}) {
  const attrs = attributes && typeof attributes === 'object' ? attributes : {}
  const title = String(capabilityTitle || '')
  const elapsed = elapsedSeconds(step, now)
  const rows = []

  const heatStage = resolveHeatStage(parameters, elapsed)
  if (heatStage) {
    const tempValue = formatNumber(attrs.attribute_1, 1)
    rows.push({ label: '当前温度', value: `${tempValue} ℃` })
    rows.push({ label: '当前时间', value: formatDuration(elapsed) })
    const suffix = heatStage.index > 1 ? String(heatStage.index) : ''
    const targetRows = []
    if (heatStage.temp) {
      targetRows.push({ label: `目标温度${suffix}`, value: heatStage.temp.displayValue })
    }
    if (heatStage.duration) {
      const minutes = toNumber(heatStage.duration.value)
      const durationText = minutes === null
        ? heatStage.duration.displayValue
        : `${minutes} 分钟`
      targetRows.push({ label: `目标时间${suffix}`, value: durationText })
    }
    return finishRows(rows, targetRows)
  }

  const isJog = /点动/.test(title)
  const pulseTarget = findParam(parameters, label => label.includes('脉冲位置'))
  if (pulseTarget || isJog) {
    const axis = axisOf(capabilityName, parameters)
    if (axis && AXIS_ATTR[axis]) {
      rows.push({ label: '当前脉冲位置', value: formatNumber(attrs[AXIS_ATTR[axis].key], 0) })
    }
    return finishRows(rows)
  }

  const pressureTarget = findParam(parameters, label => label.includes('压力'))
  if (pressureTarget) {
    rows.push({ label: '当前压力', value: `${formatNumber(attrs.attribute_2, 3)} MPa` })
    return finishRows(rows)
  }

  const flowTarget = findParam(parameters, label => label.includes('流量'))
  if (flowTarget) {
    rows.push({ label: '当前气体流量', value: `${formatNumber(attrs.attribute_1, 1)} ml/min` })
    return finishRows(rows)
  }

  // 报警温度是阈值设定，不是实时状态，不显示
  if (findParam(parameters, label => label.includes('报警'))) {
    return finishRows([])
  }

  const temperatureTarget = findParam(parameters, label => label.includes('温度'))
  if (temperatureTarget) {
    rows.push({ label: '当前温度', value: `${formatNumber(attrs.attribute_1, 1)} ℃` })
    return finishRows(rows)
  }

  // 开关类：打开 / 闭合 / 关闭电磁阀（电动阀） / 气动矫正器 / 夹具
  if (/打开|闭合|关闭|电磁阀|阀门|夹具/.test(title)) {
    const isAirtight = (parameters || []).some(item => String(item?.label || '').includes('输出电平'))
    const key = /夹具/.test(title) ? 'attribute_7' : 'attribute_1'
    rows.push({ label: '当前状态', value: formatSwitchState(attrs[key], isAirtight) })
    return finishRows(rows)
  }

  if (title.includes('停止加热')) {
    rows.push({ label: '当前温度', value: `${formatNumber(attrs.attribute_1, 1)} ℃` })
  } else if (title.includes('停止加压')) {
    rows.push({ label: '当前压力', value: `${formatNumber(attrs.attribute_2, 3)} MPa` })
  }

  return finishRows(rows)
}

function finishRows(rows, targetRows = []) {
  const clean = rows.filter(row => row && row.label)
  return {
    rows: clean.slice(0, 2),
    lines: clean.map(row => `${row.label}: ${row.value}`),
    targetRows: targetRows.filter(row => row && row.label),
  }
}
