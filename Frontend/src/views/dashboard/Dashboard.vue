<template>
  <div class="dashboard-master-canvas">
    <template v-if="!agentStore.isChatOpen">
      <header class="dashboard-top-bar">
        <div class="header-left-meta">
          <h1 class="page-title">首页</h1>
          <span :class="['status-pill', mqttStatusTagClass]" :title="mqttStatusQueryNotice">
            <i class="pulse-dot"></i> MQTT {{ mqttStatusLabel }}
          </span>
          <span class="clock-tag">{{ currentTime }}</span>
        </div>

        <div class="kpi-inline-group">
          <div class="kpi-unit">
            <span>设备在线</span>
            <strong class="green">{{ stats.onlineDevices || 0 }} / {{ stats.totalDevices || 0 }}</strong>
          </div>
          <div class="kpi-unit">
            <span>进行中任务</span>
            <strong class="blue">{{ stats.runningTasks || 0 }}</strong>
          </div>
        </div>

        <div class="header-actions">
          <button class="btn-aliyun-cta btn-ai-entry" type="button" @click="agentStore.openChat()">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
            </svg>
            <span v-if="agentStore.generating" class="ai-running-pulse"></span>
            <span>{{ agentStore.generating ? 'AI 正在推演中...' : 'AI 对话助手' }}</span>
          </button>
          <button class="btn-aliyun" type="button" @click="goToScada">组态界面</button>
          <button class="btn-aliyun" type="button" @click="goToTaskList">任务列表</button>
          <button class="btn-aliyun" type="button" @click="goToTaskDesigner">流程设计</button>
          <button class="btn-aliyun" type="button" @click="openRealtimeBoard">实时状态</button>
        </div>
      </header>

      <!-- 2. MQTT 异常警告条 (仅在未连接时出现) -->
      <div v-if="showMqttAlert" class="mqtt-inline-alert">
        <i class="alert-icon">!</i>
        <span>{{ mqttAlertTitle }}</span>
      </div>
      <div v-else-if="showMqttQueryNotice" class="mqtt-inline-alert mqtt-query-alert">
        <i class="alert-icon">i</i>
        <span>{{ mqttStatusQueryNotice }}</span>
      </div>

      <div class="dashboard-center-grid">
        <div class="scene-viewport-pane">
          <div class="scene-header-control">
            <div class="scene-select-group">
              <span class="sec-label">实验室</span>
              <el-select
                v-if="sceneList.length"
                v-model="activeSceneId"
                size="small"
                placeholder="选择场景"
                style="width: 160px;"
                @change="onSceneChange"
              >
                <el-option
                  v-for="scene in sceneList"
                  :key="scene.id"
                  :label="scene.sceneName"
                  :value="scene.id"
                />
              </el-select>
              <span v-else class="empty-scene-tag">暂无场景</span>
            </div>
            <button class="btn-aliyun" type="button" @click="goToDevicePage">设备中心</button>
          </div>

          <div ref="canvasBodyRef" class="scene-canvas-body">
            <img
              v-if="currentScene?.scenePicture"
              :src="currentScene.scenePicture"
              class="scene-background-image"
              alt="场景底图"
            />
            <div
              v-for="node in displayDeviceNodes"
              :key="node.instanceId"
              :class="['device-instance-node', { selected: currentDevice?.instanceId === node.instanceId }]"
              :style="{ left: node.posX + 'px', top: node.posY + 'px', width: cardWidth + 'px' }"
              @click="onCardClick(node)"
            >
              <div class="node-header">
                <span class="node-title" :title="node.instanceName">{{ node.instanceName }}</span>
                <span :class="['status-pill', node.isOnline ? 'online' : 'offline']">
                  {{ node.isOnline ? '在线' : '离线' }}
                </span>
              </div>
              <div class="node-sub-meta">{{ getModelLabel(node.modelId) }}</div>
            </div>
            <div v-if="!displayDeviceNodes.length" class="scene-empty-watermark">
              <p class="empty-main-text">暂无设备实例</p>
              <p class="empty-sub-text">可在设备中心添加后再回到首页查看</p>
            </div>
          </div>
        </div>

        <aside class="dashboard-side-pane">
          <section v-if="currentDevice" class="side-device-card">
            <div class="side-section-head">
              <span>当前设备</span>
              <span :class="['status-pill', currentDeviceOnline ? 'online' : 'offline']">
                {{ currentDeviceOnline ? '在线' : '离线' }}
              </span>
            </div>
            <table class="meta-table-dense">
              <tbody>
                <tr>
                  <td class="lbl">名称</td>
                  <td class="val"><strong>{{ currentDevice.instanceName }}</strong></td>
                </tr>
                <tr>
                  <td class="lbl">模型</td>
                  <td class="val">{{ getModelLabel(currentDevice.modelId) }}</td>
                </tr>
                <tr>
                  <td class="lbl">指令</td>
                  <td class="val mono">{{ liveSnapshot?.currentCommandState || '-' }}</td>
                </tr>
              </tbody>
            </table>
          </section>

          <section class="side-task-list">
            <div class="side-section-head">
              <span>进行中任务</span>
              <button class="btn-link" type="button" @click="goToTaskList">全部</button>
            </div>
            <div v-if="runningTasks.length" class="side-task-rows">
              <button
                v-for="task in runningTasks.slice(0, 4)"
                :key="task.taskId"
                class="side-task-row"
                type="button"
                @click="goToTaskList"
              >
                <strong>{{ task.taskName }}</strong>
                <span class="mono">#{{ task.taskId }}</span>
              </button>
            </div>
            <p v-else class="side-empty">暂无进行中的任务</p>
          </section>
        </aside>
      </div>
    </template>

    <WorkflowAgentChat
      v-else
      @close="agentStore.closeChat()"
    />

    <InstanceMonitorDialog
      v-model="monitorVisible"
      :instance="monitorInstance"
      :devices="devices"
      :models="monitorModels"
    />

    <!-- 全部设备实时状态总览（通道 1-8，每台只显示关键参数） -->
    <el-dialog
      v-model="realtimeVisible"
      title="设备实时状态"
      width="920px"
      append-to-body
      class="realtime-board-dialog"
      @closed="stopRealtimePolling"
    >
      <div class="rt-board">
        <div v-for="col in realtimeColumns" :key="col.no" class="rt-column">
          <div v-for="group in col.groups" :key="group.channel" class="rt-channel">
            <div class="rt-channel-head">通道 {{ group.channel }}</div>
            <div
              v-for="row in group.rows"
              :key="row.name"
              class="rt-row"
              :class="{ 'is-offline': !row.online }"
            >
              <i class="rt-dot"></i>
              <span class="rt-name" :title="row.name">{{ row.name }}</span>
              <span class="rt-value">{{ row.cells[0].value }}</span>
              <span class="rt-unit">{{ row.cells[0].unit }}</span>
              <span class="rt-value">{{ row.cells[1].value }}</span>
              <span class="rt-unit">{{ row.cells[1].unit }}</span>
            </div>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import WorkflowAgentChat from './components/WorkflowAgentChat.vue'
import InstanceMonitorDialog from './components/InstanceMonitorDialog.vue'
import { normalizeModel } from '../device/components/deviceInstance/normalizers'
import { useAgentConversationStore } from '../../stores/agentConversationStore'
import { useDeviceSnapshotStore } from '../../stores/deviceSnapshotStore'
import { isScadaSceneRecord } from '../../utils/scadaWorkbench.js'

const router = useRouter()
const agentStore = useAgentConversationStore()
const deviceSnapshotStore = useDeviceSnapshotStore()

const currentTime = ref('')
let timer: number | undefined
let mqttTimer: number | undefined
let canvasObserver: ResizeObserver | null = null

// 真实场景主表列表 (SCENE_MAIN)
const sceneList = ref<any[]>([])
const activeSceneId = ref<number | null>(null)
const currentScene = computed(() => sceneList.value.find(s => s.id === activeSceneId.value) || null)

// 真实场景详细表 (SCENE_DETAIL) 与资源结构表 (RESOURCE_STRUCTURE)
const sceneDetailList = ref<any[]>([])
const resourceStructureList = ref<any[]>([])

// 统计与设备数据
const stats = ref<any>({})
const devices = ref<any[]>([])
const runningTasks = ref<any[]>([])
const modelMap = ref<Record<string, any>>({})
const mqttStatus = ref<any>(null)
const mqttStatusQueryFailures = ref(0)
const mqttStatusQueryUnavailable = ref(false)
const mqttStatusQueryForbidden = ref(false)
const mqttStatusQueryNotice = ref('')
const MQTT_STATUS_FAILURE_LIMIT = 3
let mqttStatusRequestInFlight = false

const currentDevice = ref<any>(null)
const liveSnapshot = computed(() => deviceSnapshotStore.snapshotOf(currentDevice.value?.instanceId))
const currentDeviceOnline = computed(() => liveSnapshot.value?.onlineStatus
  ? String(liveSnapshot.value.onlineStatus).toUpperCase() === 'ONLINE'
  : currentDevice.value?.isOnline === true || currentDevice.value?.onlineStatus === 'ONLINE')
let releaseCurrentDeviceSnapshot: (() => void) | null = null

/* 居中监控弹窗 */
const monitorVisible = ref(false)
const monitorInstance = ref<any>(null)
const monitorModels = computed(() => Object.values(modelMap.value || {}).map((m: any) => normalizeModel(m)))

const mqttStatusLabel = computed(() => {
  if (mqttStatusQueryUnavailable.value) return '状态未知'
  if (mqttStatusQueryForbidden.value) return '无权查询'
  if (mqttStatus.value == null) return mqttStatusQueryFailures.value > 0 ? '查询失败' : '查询中'
  if (mqttStatus.value.enabled === false) return '未启用'
  if (mqttStatus.value.connected === true) return '已连接'
  const status = mqttStatus.value.status || 'UNKNOWN'
  if (status === 'CONNECTING') return '连接中'
  if (status === 'NOT_STARTED') return '未启动'
  if (mqttStatus.value.connected === false || status === 'DISCONNECTED') return '未连接'
  return '状态未知'
})

const mqttStatusTagClass = computed(() => {
  if (mqttStatusQueryUnavailable.value || mqttStatusQueryForbidden.value || mqttStatus.value == null) return 'pending'
  if (mqttStatus.value.enabled === false) return 'offline'
  if (mqttStatus.value.connected === true) return 'online'
  return mqttStatus.value.connected === false ? 'busy' : 'pending'
})

const showMqttAlert = computed(() => !mqttStatusQueryUnavailable.value
  && !mqttStatusQueryForbidden.value
  && mqttStatus.value != null
  && mqttStatus.value.enabled !== false
  && mqttStatus.value.connected === false)
const showMqttQueryNotice = computed(() => mqttStatusQueryUnavailable.value || mqttStatusQueryForbidden.value)

const mqttAlertTitle = computed(() => {
  const broker = mqttStatus.value?.broker || '未配置 broker'
  const topic = mqttStatus.value?.registerTopic || 'smartlab/adapter/register'
  const reason = mqttStatus.value?.lastError ? '，原因：' + mqttStatus.value.lastError : ''
  return 'MQTT 未连接：' + broker + '。正在后台重试；注册话题：' + topic + reason
})

const updateTime = () => {
  currentTime.value = new Date().toLocaleString('zh-CN', { hour12: false })
}

const getModelLabel = (modelId: string | number) => {
  if (!modelId) return '-'
  const model = modelMap.value[String(modelId)]
  return model ? model.modelName : `模型 #${modelId}`
}

/* 场景画布网格：每行固定 5 列，卡片宽度跟随画布实际宽度计算 */
const GRID_COLUMNS = 5
const GRID_GAP_X = 36
const GRID_GAP_Y = 24
const GRID_PADDING = 16
const CARD_HEIGHT = 58
const CARD_MIN_WIDTH = 150
const CARD_MAX_WIDTH = 172

const canvasBodyRef = ref<HTMLElement | null>(null)
const canvasWidth = ref(0)

const cardWidth = computed(() => {
  const usable = canvasWidth.value - GRID_PADDING * 2 - GRID_GAP_X * (GRID_COLUMNS - 1)
  if (usable <= 0) return 164
  return Math.min(CARD_MAX_WIDTH, Math.max(CARD_MIN_WIDTH, Math.floor(usable / GRID_COLUMNS)))
})

/* 卡宽被上限约束后，整排在画布中居中，避免右侧空出一大片 */
const gridOffsetX = computed(() => {
  const rowWidth = cardWidth.value * GRID_COLUMNS + GRID_GAP_X * (GRID_COLUMNS - 1)
  const spare = canvasWidth.value - rowWidth
  return Math.max(GRID_PADDING, Math.floor(spare / 2))
})

/**
 * 卡片排序：先固定前两台，再按「通道 1 → 通道 8」逐通道铺开，其余设备排最后
 * 通道内顺序：反应釜 → 热阱 → 气密连接器 → CO流量计 → H2流量计 → 电磁阀
 * 末尾设备沿用旧规则：按型号首次出现顺序分组，组内按名称末尾数字升序
 */
const nameTailNumber = (name: string) => {
  const matched = String(name || '').match(/(\d+)\s*$/)
  return matched ? Number(matched[1]) : Number.MAX_SAFE_INTEGER
}

const LEADING_DEVICE_NAMES = ['PLC-上位机控制系统', '三轴机械臂']
const CHANNEL_DEVICE_ORDER = ['反应釜', '热阱', '气密连接器', 'CO流量计', 'H2流量计', '电磁阀']
const CHANNEL_COUNT = 8
const TAIL_RANK = 10000

/** 设备名 → 排序位次；不参与通道编排的返回 null */
const channelRankOf = (rawName: string): number | null => {
  const name = String(rawName || '').replace(/\s+/g, '')
  if (!name) return null

  const leadingIdx = LEADING_DEVICE_NAMES.findIndex(item => name === item || name.startsWith(item))
  if (leadingIdx >= 0) return leadingIdx

  const matched = name.match(/^(反应釜|热阱|气密连接器|CO流量计|H2流量计|电磁阀)#?(\d+)$/)
  if (!matched) return null

  const typeIdx = CHANNEL_DEVICE_ORDER.indexOf(matched[1])
  const channelNo = Number(matched[2])
  if (typeIdx < 0 || !Number.isInteger(channelNo) || channelNo < 1) return null

  // 通道之外的电磁阀（#9 起）紧跟在通道 8 之后、其余设备之前
  if (matched[1] === '电磁阀' && channelNo > CHANNEL_COUNT) {
    return LEADING_DEVICE_NAMES.length + CHANNEL_COUNT * CHANNEL_DEVICE_ORDER.length + (channelNo - CHANNEL_COUNT - 1)
  }
  if (channelNo > CHANNEL_COUNT) return null

  return LEADING_DEVICE_NAMES.length + (channelNo - 1) * CHANNEL_DEVICE_ORDER.length + typeIdx
}

const sortDevicesForGrid = (list: any[]) => {
  const groupOrder: Record<string, number> = {}
  let cursor = 0
  list.forEach(item => {
    const key = String(item.modelId ?? '')
    if (!(key in groupOrder)) groupOrder[key] = cursor++
  })

  return [...list].sort((a, b) => {
    const rankA = channelRankOf(a.instanceName)
    const rankB = channelRankOf(b.instanceName)
    if (rankA != null || rankB != null) {
      const left = rankA ?? TAIL_RANK
      const right = rankB ?? TAIL_RANK
      if (left !== right) return left - right
    }

    const groupA = groupOrder[String(a.modelId ?? '')]
    const groupB = groupOrder[String(b.modelId ?? '')]
    if (groupA !== groupB) return groupA - groupB

    const numA = nameTailNumber(a.instanceName)
    const numB = nameTailNumber(b.instanceName)
    if (numA !== numB) return numA - numB

    return String(a.instanceName || '').localeCompare(String(b.instanceName || ''), 'zh-CN')
  })
}

/**
 * 真实设备节点在场景中的坐标映射
 * 优先取 SCENE_DETAIL 中的 posX, posY；若无则自动在画布中流式排布
 */
const displayDeviceNodes = computed(() => {
  if (!devices.value.length) return []

  const detailMap = new Map<number, any>()
  sceneDetailList.value.forEach(detail => {
    if (detail.deviceInstanceId != null) {
      detailMap.set(Number(detail.deviceInstanceId), detail)
    }
  })

  return sortDevicesForGrid(devices.value).map((device, idx) => {
    const isOnline = device.isOnline || device.onlineStatus === 'ONLINE'
    const detail = detailMap.get(Number(device.instanceId))

    const col = idx % GRID_COLUMNS
    const row = Math.floor(idx / GRID_COLUMNS)
    const defaultX = gridOffsetX.value + col * (cardWidth.value + GRID_GAP_X)
    const defaultY = GRID_PADDING + row * (CARD_HEIGHT + GRID_GAP_Y)

    const posX = detail?.posX != null ? detail.posX : defaultX
    const posY = detail?.posY != null ? detail.posY : defaultY

    return {
      ...device,
      posX,
      posY,
      posZ: detail?.posZ,
      hasCustomPos: detail?.posX != null,
      location: device.commConfig?.location || '',
      isOnline
    }
  })
})

const selectDevice = (device: any) => {
  currentDevice.value = JSON.parse(JSON.stringify(device))
  releaseCurrentDeviceSnapshot?.()
  releaseCurrentDeviceSnapshot = device?.instanceId
    ? deviceSnapshotStore.acquire(device.instanceId)
    : null
}

/* 点击卡片：右侧当前设备栏照旧更新，同时弹出居中监控窗口 */
const onCardClick = (device: any) => {
  selectDevice(device)
  monitorInstance.value = device
  monitorVisible.value = true
}

/**
 * 路由跳转 (严格对齐 router/index.js 真实注册路径)
 */
const goToDevicePage = () => {
  router.push('/device-instance-management')
}
const goToScada = () => {
  router.push('/scada')
}

const goToTaskList = () => {
  router.push('/task-management')
}

const goToTaskDesigner = () => {
  router.push('/task-designer')
}

const fetchScenes = async () => {
  try {
    const res = await axios.get('/api/scene/list')
    if (res.data?.success) {
      sceneList.value = (res.data.data || []).filter((item: any) => !isScadaSceneRecord(item))
      if (sceneList.value.length && activeSceneId.value == null) {
        activeSceneId.value = sceneList.value[0].id
        await loadSceneDetails(activeSceneId.value)
      }
    }
  } catch {
    sceneList.value = []
  }
}

const onSceneChange = async (sceneId: number) => {
  await loadSceneDetails(sceneId)
}

const loadSceneDetails = async (sceneId: number | null) => {
  if (!sceneId) {
    sceneDetailList.value = []
    resourceStructureList.value = []
    return
  }
  try {
    const [detailRes, structRes] = await Promise.all([
      axios.get('/api/scene/detail/list', { params: { sceneId } }),
      axios.get('/api/resource/structure/list', { params: { sceneId } })
    ])
    sceneDetailList.value = detailRes.data?.data || []
    resourceStructureList.value = structRes.data?.data || []
  } catch {
    sceneDetailList.value = []
    resourceStructureList.value = []
  }
}

const fetchMqttStatus = async () => {
  if (mqttStatusRequestInFlight) return
  mqttStatusRequestInFlight = true
  try {
    const res = await axios.get('/api/adapter/protocol/mqtt/status')
    if (res.data?.success === true) {
      mqttStatus.value = res.data.data || { status: 'UNKNOWN', connected: null }
      mqttStatusQueryFailures.value = 0
      mqttStatusQueryUnavailable.value = false
      mqttStatusQueryForbidden.value = false
      mqttStatusQueryNotice.value = ''
      return
    }
    recordMqttStatusQueryFailure(res.data?.message || '状态接口未返回有效结果')
  } catch (err: any) {
    if (axios.isCancel(err) || err?.code === 'ERR_CANCELED') return
    const code = err?.response?.status
    if (code === 401) return // 全局拦截器负责登录过期和跳转
    if (code === 403) {
      mqttStatusQueryFailures.value = 0
      mqttStatusQueryUnavailable.value = false
      mqttStatusQueryForbidden.value = true
      mqttStatusQueryNotice.value = '当前账号无权查询 MQTT 状态'
      return
    }
    recordMqttStatusQueryFailure(err?.response?.data?.message || err?.message || '无法获取 MQTT 状态')
  } finally {
    mqttStatusRequestInFlight = false
  }
}

const recordMqttStatusQueryFailure = (message: string) => {
  mqttStatusQueryForbidden.value = false
  mqttStatusQueryFailures.value += 1
  mqttStatusQueryNotice.value = message
  if (mqttStatusQueryFailures.value >= MQTT_STATUS_FAILURE_LIMIT) {
    mqttStatusQueryUnavailable.value = true
    mqttStatusQueryNotice.value = `MQTT 状态查询连续失败 ${MQTT_STATUS_FAILURE_LIMIT} 次：${message}`
  }
}

const fetchData = async () => {
  try {
    const [deviceRes, modelRes, taskSummaryRes, runningTaskRes] = await Promise.all([
      axios.get('/api/device/instance/list', { params: { lifecycleStatus: 'IN_USE' } }),
      axios.get('/api/device/model/list'),
      axios.get('/api/task/summary'),
      axios.get('/api/task/page', { params: { pageNo: 1, pageSize: 10, status: 'RUNNING' } }),
    ])
    const deviceList = deviceRes.data?.data || []
    const modelList = modelRes.data?.data || []
    const taskSummary = taskSummaryRes.data?.data || {}
    const runningTaskPage = runningTaskRes.data?.data || {}

    const onlineDevices = deviceList.filter((device: any) => device.isOnline || device.onlineStatus === 'ONLINE').length
    stats.value = {
      totalDevices: deviceList.length,
      onlineDevices: onlineDevices,
      runningTasks: taskSummary.running || runningTaskPage.records?.length || 0,
    }
    devices.value = deviceList
    runningTasks.value = runningTaskPage.records || []

    const map: Record<string, any> = {}
    modelList.forEach((m: any) => (map[String(m.modelId)] = m))
    modelMap.value = map

    if (displayDeviceNodes.value.length && !currentDevice.value) {
      selectDevice(displayDeviceNodes.value[0])
    }
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.message || '加载首页数据失败')
  }
}

/* ---------- 全部设备实时状态总览 ---------- */
const REALTIME_CHANNEL_COUNT = 8
const REALTIME_DEVICE_ORDER = ['反应釜', '热阱', '气密连接器', 'CO流量计', 'H2流量计', '电磁阀']
/** 每类设备只展示的关键参数（attribute_1/2 来自设备模型定义） */
const REALTIME_FIELDS: Record<string, Array<{ key: string; unit: string; decimals: number; boolText?: [string, string] }>> = {
  反应釜: [
    { key: 'attribute_1', unit: '℃', decimals: 1 },
    { key: 'attribute_2', unit: 'MPa', decimals: 2 },
  ],
  热阱: [{ key: 'attribute_1', unit: '℃', decimals: 1 }],
  气密连接器: [{ key: 'attribute_1', unit: '', decimals: 0, boolText: ['已闭合', '已断开'] }],
  CO流量计: [{ key: 'attribute_1', unit: 'ml/min', decimals: 1 }],
  H2流量计: [{ key: 'attribute_1', unit: 'ml/min', decimals: 1 }],
  电磁阀: [{ key: 'attribute_1', unit: '', decimals: 0, boolText: ['已打开', '已关闭'] }],
}

const realtimeVisible = ref(false)
const realtimeSnapshots = ref<Record<string, any>>({})
let realtimeTimer: number | undefined

const formatRealtimeValue = (raw: any, field: { decimals: number; boolText?: [string, string] }) => {
  if (raw === undefined || raw === null || raw === '') return '--'
  if (field.boolText) {
    const truthy = raw === true || String(raw).toLowerCase() === 'true'
    return truthy ? field.boolText[0] : field.boolText[1]
  }
  const num = Number(raw)
  if (Number.isNaN(num)) return String(raw)
  return num.toFixed(field.decimals)
}

const realtimeGroups = computed(() => {
  const byName = new Map<string, any>()
  devices.value.forEach((device: any) => {
    const name = String(device.instanceName || '').trim()
    if (name) byName.set(name, device)
  })

  const groups = []
  for (let channel = 1; channel <= REALTIME_CHANNEL_COUNT; channel++) {
    const rows = REALTIME_DEVICE_ORDER.map(type => {
      const name = `${type}#${channel}`
      const device = byName.get(name)
      if (!device) return null

      const key = String(device.instanceId ?? device.id ?? '')
      const snapshot = realtimeSnapshots.value[key]
      const online = String(snapshot?.onlineStatus || '').toUpperCase() === 'ONLINE'
        || device.isOnline === true
        || device.onlineStatus === 'ONLINE'
      const attrs = snapshot?.latestAttributes || {}

      const cells = REALTIME_FIELDS[type].slice(0, 2).map(field => ({
        value: online ? formatRealtimeValue(attrs[field.key], field) : '--',
        unit: online ? field.unit : '',
      }))
      while (cells.length < 2) cells.push({ value: '', unit: '' })

      return { name, online, cells }
    }).filter(Boolean)

    groups.push({ channel, rows })
  }
  return groups
})

const realtimeColumns = computed(() => {
  const groups = realtimeGroups.value
  return [
    { no: 1, groups: groups.slice(0, 4) },
    { no: 2, groups: groups.slice(4, 8) },
  ]
})

const fetchRealtimeSnapshots = async () => {
  try {
    const res = await axios.get('/api/device/instance/snapshots')
    if (res.data?.success && Array.isArray(res.data.data)) {
      const map: Record<string, any> = {}
      res.data.data.forEach((snapshot: any) => {
        if (snapshot?.instanceId != null) map[String(snapshot.instanceId)] = snapshot
      })
      realtimeSnapshots.value = map
    }
  } catch {
    // 轮询失败时保留上一帧数据
  }
}

const stopRealtimePolling = () => {
  if (realtimeTimer) {
    window.clearInterval(realtimeTimer)
    realtimeTimer = undefined
  }
}

const openRealtimeBoard = () => {
  stopRealtimePolling()
  realtimeVisible.value = true
  void fetchRealtimeSnapshots()
  realtimeTimer = window.setInterval(fetchRealtimeSnapshots, 1500)
}

onMounted(() => {
  updateTime()
  timer = window.setInterval(updateTime, 1000)
  fetchScenes()
  fetchData()
  fetchMqttStatus()
  mqttTimer = window.setInterval(fetchMqttStatus, 10000)

  if (canvasBodyRef.value) {
    canvasWidth.value = canvasBodyRef.value.clientWidth
    canvasObserver = new ResizeObserver(entries => {
      const width = entries[0]?.contentRect?.width
      if (typeof width === 'number' && width > 0) canvasWidth.value = width
    })
    canvasObserver.observe(canvasBodyRef.value)
  }
})

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
  if (mqttTimer) window.clearInterval(mqttTimer)
  stopRealtimePolling()
  releaseCurrentDeviceSnapshot?.()
  releaseCurrentDeviceSnapshot = null
  if (canvasObserver) {
    canvasObserver.disconnect()
    canvasObserver = null
  }
})
</script>

<style scoped>
/* ==========================================================================
   首页一体化无界画卷 - 严禁任何模拟数据 · 严格遵循系统 UI 设计规范四级按钮体系
   ========================================================================== */
.dashboard-master-canvas {
  width: 100%;
  height: calc(100vh - 54px);
  background: #ffffff;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-sizing: border-box;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "微软雅黑", sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

/* 顶部指标横幅 (44px) */
.dashboard-top-bar {
  height: 44px;
  padding: 0 16px;
  border-bottom: 1px solid #e2e8f0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #ffffff;
  flex-shrink: 0;
  gap: 12px;
}

.header-left-meta {
  display: flex;
  align-items: center;
  gap: 12px;
}

.page-title {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
}

.clock-tag {
  font-size: 12px;
  color: #64748b;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

.kpi-inline-group {
  display: flex;
  align-items: center;
  gap: 20px;
}

.kpi-unit {
  display: flex;
  align-items: baseline;
  gap: 6px;
  font-size: 12px;
  color: #64748b;
}

.kpi-unit strong {
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

.kpi-unit strong.green { color: #16a34a; }
.kpi-unit strong.blue { color: #2563eb; }

.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.mqtt-inline-alert {
  padding: 6px 16px;
  background: #fffbeb;
  border-bottom: 1px solid #fde68a;
  color: #b45309;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.mqtt-inline-alert.mqtt-query-alert {
  background: #eff6ff;
  border-bottom-color: #bfdbfe;
  color: #1d4ed8;
}
.mqtt-query-alert .alert-icon { background: #3b82f6; }

.alert-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  background: #d97706;
  color: #fff;
  border-radius: 50%;
  font-size: 11px;
  font-weight: 700;
}

/* 状态药丸 */
.status-pill {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 4px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
  white-space: nowrap;
}
.status-pill.online { background: #f0fdf4; color: #16a34a; border: 1px solid #bbf7d0; }
.status-pill.busy { background: #fffbeb; color: #d97706; border: 1px solid #fde68a; }
.status-pill.offline { background: #f1f5f9; color: #64748b; border: 1px solid #cbd5e1; }
.status-pill.pending { background: #f8fafc; color: #64748b; border: 1px solid #e2e8f0; }

.pulse-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.ai-running-pulse {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #2563eb;
  box-shadow: 0 0 0 0 rgba(37, 99, 235, 0.7);
  animation: pulse-ring 1.2s infinite;
}

@keyframes pulse-ring {
  0% {
    transform: scale(0.95);
    box-shadow: 0 0 0 0 rgba(37, 99, 235, 0.7);
  }
  70% {
    transform: scale(1);
    box-shadow: 0 0 0 6px rgba(37, 99, 235, 0);
  }
  100% {
    transform: scale(0.95);
    box-shadow: 0 0 0 0 rgba(37, 99, 235, 0);
  }
}

/* ==========================================================================
   全系统统一四级按钮标准 (Strictly follows 系统ui设计规范.md 四)
   ========================================================================== */
/* 1. 实体蓝主按钮 (.btn-primary-blue) */
.btn-primary-blue {
  height: 26px;
  padding: 0 12px;
  font-size: 12px;
  font-weight: 600;
  color: #ffffff;
  background: #2563eb;
  border: 1px solid #2563eb;
  border-radius: 4px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
  user-select: none;
}
.btn-primary-blue:hover {
  background: #1d4ed8;
  border-color: #1d4ed8;
}
.btn-primary-blue:active {
  background: #1e40af;
  border-color: #1e40af;
}

/* 2. 引导/新建 CTA 按钮 (.btn-aliyun-cta) */
.btn-aliyun-cta {
  height: 26px;
  padding: 0 10px;
  font-size: 12px;
  font-weight: 600;
  color: #2563eb;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  border-radius: 4px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
  user-select: none;
}
.btn-aliyun-cta:hover {
  background: #dbeafe;
  border-color: #93c5fd;
  color: #1d4ed8;
}
.btn-aliyun-cta:active {
  background: #bfdbfe;
  color: #1e40af;
}

/* 3. 次要工具按钮 (.btn-aliyun) */
.btn-aliyun {
  height: 26px;
  padding: 0 10px;
  font-size: 12px;
  font-weight: 500;
  color: #334155;
  background: #ffffff;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
  user-select: none;
}
.btn-aliyun:hover {
  border-color: #94a3b8;
  background: #f8fafc;
  color: #0f172a;
}
.btn-aliyun:active {
  background: #f1f5f9;
}

/* 4. 行内操作链接 (.btn-link) */
.btn-link {
  font-size: 12px;
  font-weight: 500;
  color: #2563eb;
  background: transparent;
  border: none;
  cursor: pointer;
  padding: 0;
  transition: color 0.15s;
}
.btn-link:hover {
  color: #1d4ed8;
  text-decoration: underline;
}

.dashboard-center-grid {
  flex: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  min-height: 0;
  background: #ffffff;
}

.dashboard-side-pane {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border-left: 1px solid #e2e8f0;
  background: #ffffff;
}

.scene-viewport-pane {
  position: relative;
  background: #ffffff;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 180px;
}

.scene-header-control {
  height: 38px;
  padding: 0 12px;
  border-bottom: 1px solid #e2e8f0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fafbfc;
  flex-shrink: 0;
  gap: 8px;
}

.scene-select-group {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.sec-label {
  font-size: 12.5px;
  font-weight: 700;
  color: #0f172a;
}

.empty-scene-tag {
  font-size: 11.5px;
  color: #64748b;
  background: #f1f5f9;
  padding: 2px 8px;
  border-radius: 3px;
  border: 1px solid #cbd5e1;
}

.scene-canvas-body {
  position: relative;
  flex: 1;
  width: 100%;
  min-height: 0;
  background: #f8fafc;
  background-image:
    linear-gradient(rgba(203, 213, 225, 0.35) 1px, transparent 1px),
    linear-gradient(90deg, rgba(203, 213, 225, 0.35) 1px, transparent 1px);
  background-size: 24px 24px;
  overflow: auto;
}

.scene-background-image {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  pointer-events: none;
  opacity: 0.9;
}

.device-instance-node {
  position: absolute;
  width: 164px;
  min-height: 58px;
  background: #ffffff;
  border: 1px solid #2563eb;
  border-radius: 6px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 6px 8px;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
  z-index: 6;
  user-select: none;
  box-sizing: border-box;
}
.device-instance-node:hover {
  border-color: #1d4ed8;
}
.device-instance-node.selected {
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.25);
}

.node-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.node-title {
  flex: 1 1 auto;
  min-width: 0;
  font-size: 12px;
  font-weight: 700;
  color: #0f172a;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.node-sub-meta {
  font-size: 11px;
  color: #64748b;
  margin-top: 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.scene-empty-watermark {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  text-align: center;
  color: #94a3b8;
  pointer-events: none;
  max-width: 240px;
}

.empty-main-text {
  font-size: 13px;
  font-weight: 700;
  color: #64748b;
  margin-bottom: 4px;
}

.empty-sub-text {
  font-size: 12px;
  line-height: 1.5;
  color: #94a3b8;
}

.side-device-card,
.side-task-list {
  flex-shrink: 0;
  border-top: 1px solid #e2e8f0;
  padding: 8px 12px 10px;
  background: #ffffff;
}

.side-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  font-weight: 700;
  color: #0f172a;
  margin-bottom: 6px;
}

.meta-table-dense {
  width: 100%;
  font-size: 12px;
  border-collapse: collapse;
}
.meta-table-dense td {
  padding: 3px 0;
  border-bottom: 1px solid #f1f5f9;
}
.meta-table-dense td.lbl { color: #64748b; width: 48px; }
.meta-table-dense td.val { color: #0f172a; font-weight: 500; }

.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

.side-task-rows {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 132px;
  overflow-y: auto;
}

.side-task-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  text-align: left;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 4px;
  padding: 6px 8px;
  cursor: pointer;
}

.side-task-row strong {
  font-size: 12px;
  color: #0f172a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.side-task-row .mono {
  font-size: 11px;
  color: #64748b;
}

.side-empty {
  margin: 0;
  font-size: 12px;
  color: #94a3b8;
}

/* 全部设备实时状态总览 */
.rt-board {
  display: grid;
  grid-template-columns: 1fr 1fr;
  column-gap: 40px;
}
.rt-channel + .rt-channel {
  margin-top: 12px;
}
.rt-channel-head {
  font-size: 12px;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: 0.5px;
  padding: 4px 0 6px;
  margin-bottom: 4px;
  border-bottom: 1px solid #e2e8f0;
}
.rt-row {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr) 76px 46px 76px 46px;
  align-items: center;
  height: 22px;
  font-size: 12.5px;
  color: #0f172a;
}
.rt-row.is-offline {
  color: #94a3b8;
}
.rt-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #22c55e;
}
.rt-row.is-offline .rt-dot {
  background: #cbd5e1;
}
.rt-name {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  padding-right: 8px;
}
.rt-value {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.rt-unit {
  padding-left: 4px;
  font-size: 11px;
  color: #64748b;
}
.rt-row.is-offline .rt-unit {
  color: #cbd5e1;
}
</style>
