<template>
  <WorkflowStageGraph
    class="runtime-graph"
    :nodes="graph.nodes"
    :models="models"
    :interface-connections="interfaceConnections"
    :port-connections="workflow?.portConnections || []"
    :selected-node-name="resolvedSelectedName"
    :overlay-for="runtimeOverlay"
    :capabilities-for="capabilitiesFor"
    :decorate-edge="decorateRuntimeEdge"
    :legend-items="legendItems"
    @node-click="handleNodeClick"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { buildRuntimeGraph, resolveRuntimeCapabilityDisplay, runtimeNodeToNodeConnections } from '../../../../utils/workflowExecution.js'
import {
  nodeNameFromEditorId,
  parseHandleId,
  workflowInterfaceEdgeTooltip,
  workflowPortEdgeTooltip,
} from '../../../../utils/workflowCanvas.js'
import WorkflowStageGraph from '../../components/WorkflowStageGraph.vue'
import { nodeStatusLabel } from '../taskExecutionPresentation.js'
import { buildLiveStateRows } from '../taskLiveState.js'

type Item = Record<string, any>
const props = withDefaults(defineProps<{
  task?: Item | null
  workflow?: Item | null
  steps?: Item[]
  parentStepId?: number | string | null
  selectedStepId?: number | null
  activeNodeName?: string | null
  models?: Item[]
  bindings?: Item[]
  liveAttributes?: Record<string, any>
  liveNow?: number
}>(), { task: null, workflow: null, steps: () => [], parentStepId: null, selectedStepId: null, activeNodeName: null, models: () => [], bindings: () => [], liveAttributes: () => ({}), liveNow: 0 })
const emit = defineEmits<{ 'select-step': [stepId: number | null, node: Item] }>()

const graph = computed(() => buildRuntimeGraph(props.workflow || {}, props.steps, { parentStepId: props.parentStepId }))
const interfaceConnections = computed(() => runtimeNodeToNodeConnections(props.workflow?.interfaceConnections))
const resolvedSelectedName = computed(() => {
  const byStep = graph.value.nodes.find((node: Item) => props.selectedStepId != null && node.stepId === props.selectedStepId)
  return byStep?.name || props.activeNodeName || null
})
const legendItems = [
  { label: '执行流', className: 'workflow' },
  { label: '数据流', className: 'data' },
  { label: '已走过', className: 'used' },
  { label: '子流程可进入内部', className: 'subflow' },
  { label: nodeStatusLabel('WAITING'), className: 'status-waiting' },
  { label: nodeStatusLabel('RUNNING'), className: 'status-running' },
  { label: nodeStatusLabel('SUCCEEDED'), className: 'status-succeeded' },
  { label: nodeStatusLabel('FAILED'), className: 'status-failed' },
]

function bindingFor(node: Item) {
  if (node?.nodeType !== 'DEV_NODE') return null
  const list = props.bindings || []
  // 子流程展开后，内层槽位形如 "137:2/136:3"，与外层 nodeName 会重名（都叫 device1），
  // 必须先按层级圈定候选，再按节点名 + 设备模型精确定位，否则会串到别的设备上。
  const inSubLayer = props.parentStepId != null
  const layered = list.filter(item => {
    const slot = String(item?.slotId || '')
    return inSubLayer ? slot.includes('/') : !slot.includes('/')
  })
  const pool = layered.length ? layered : list

  const bySlot = pool.find(item => item.slotId && node.slotId && String(item.slotId) === String(node.slotId))
  if (bySlot) return bySlot
  const byKey = pool.find(item => item.bindingKey && node.bindingKey && String(item.bindingKey) === String(node.bindingKey))
  if (byKey) return byKey

  const sameName = pool.filter(item => item.nodeName && item.nodeName === node.name)
  if (!sameName.length) return null
  return sameName.find(item => {
    const modelOk = item.deviceModelId == null || node.deviceModelId == null
      || Number(item.deviceModelId) === Number(node.deviceModelId)
    const capabilityOk = !item.capabilityName || !node.capabilityName || item.capabilityName === node.capabilityName
    return modelOk && capabilityOk
  }) || sameName[0]
}

function runtimeOverlay(node: Item) {
  const status = node.status || 'WAITING'
  const binding = bindingFor(node)
  const bound = Boolean(binding?.deviceInstanceId)
  const capabilityDisplay = node?.nodeType === 'DEV_NODE'
    ? resolveRuntimeCapabilityDisplay(node, {
      capabilities: capabilitiesFor(node),
      step: node.step || null,
      binding,
      task: props.task,
    })
    : null
  const liveState = capabilityDisplay && binding?.deviceInstanceId != null
    ? buildLiveStateRows({
      capabilityName: capabilityDisplay.capabilityName,
      capabilityTitle: capabilityDisplay.title,
      parameters: capabilityDisplay.parameters,
      attributes: props.liveAttributes?.[String(binding.deviceInstanceId)],
      step: node.step,
      now: props.liveNow,
    })
    : null
  // 加热按实际执行段显示目标温度/时间，其余能力沿用原参数
  const targetRows = liveState?.targetRows || []
  const paramChips = targetRows.length
    ? targetRows.map((row: Item, index: number) => ({
      key: `target-${index}`,
      label: row.label,
      value: row.value,
      text: `${row.label}: ${row.value}`,
    }))
    : (capabilityDisplay
      ? capabilityDisplay.parameters.map(param => ({
        key: param.name,
        label: param.label,
        value: param.hasValue ? param.displayValue : '',
        text: param.hasValue ? `${param.label}: ${param.displayValue}` : param.label,
      }))
      : null)
  return {
    mode: 'runtime',
    status,
    statusLabel: nodeStatusLabel(status),
    showBinding: node?.nodeType === 'DEV_NODE',
    bound,
    boundLabel: bound ? (binding?.instanceName || binding?.deviceInstanceName || '已绑定') : '',
    paramChips,
    liveChips: liveState?.rows || [],
    liveLines: liveState?.lines || [],
  }
}

function capabilitiesFor(node: Item) {
  if (node?.nodeType !== 'DEV_NODE') return []
  return props.models.find(model => Number(model.id ?? model.modelId) === Number(node.deviceModelId))?.capabilities || []
}

function decorateRuntimeEdge(edge: Item, nodesByName: Map<string, Item>) {
  if (!edge.sourceHandle || !edge.targetHandle) return edge
  const sourceName = nodeNameFromEditorId(edge.source)
  const targetName = nodeNameFromEditorId(edge.target)
  const target = nodesByName.get(targetName)
  const source = nodesByName.get(sourceName)
  let used = false
  let tooltip = edge.data?.tooltip
  let targetHandle
  let sourceHandle
  try {
    targetHandle = parseHandleId(edge.targetHandle)
    sourceHandle = parseHandleId(edge.sourceHandle)
  } catch {
    return edge
  }
  const connection = {
    source: { nodeName: sourceName, interfaceName: sourceHandle.kind === 'INTERFACE' ? sourceHandle.name : undefined, portName: sourceHandle.kind === 'PORT' ? sourceHandle.name : undefined },
    target: { nodeName: targetName, interfaceName: targetHandle.kind === 'INTERFACE' ? targetHandle.name : undefined, portName: targetHandle.kind === 'PORT' ? targetHandle.name : undefined },
  }
  if (targetHandle.kind === 'INTERFACE') {
    const snapshot = Array.isArray(target?.step?.interfaceInSnapshot) ? target.step.interfaceInSnapshot : []
    const outSnapshot = Array.isArray(source?.step?.interfaceOutSnapshot) ? source.step.interfaceOutSnapshot : []
    const accepted = snapshot.find((item: Item) => item?.interfaceName === targetHandle.name)
      || outSnapshot.find((item: Item) => item?.interfaceName === sourceHandle.name)
    used = typeof accepted?.signalName === 'string' && accepted.signalName.length > 0
    tooltip = workflowInterfaceEdgeTooltip(connection, graph.value.nodes, {
      signalName: accepted?.signalName ?? null,
      payload: accepted?.payload,
    })
  } else {
    const snapshot = Array.isArray(target?.step?.portInSnapshot) ? target.step.portInSnapshot : []
    const accepted = snapshot.find((item: Item) => item?.portName === targetHandle.name)
    used = accepted != null && accepted.value !== null && accepted.value !== undefined
    tooltip = workflowPortEdgeTooltip(connection, graph.value.nodes, used ? accepted.value : null)
  }
  return {
    ...edge,
    animated: used && target?.status === 'RUNNING' && targetHandle.kind === 'INTERFACE',
    class: [edge.class, used && targetHandle.kind === 'INTERFACE' ? 'used-runtime-edge' : ''].filter(Boolean).join(' '),
    data: { ...edge.data, used, tooltip },
  }
}

function handleNodeClick(node: Item) {
  emit('select-step', node.stepId ?? null, node)
}
</script>

<style scoped>
.runtime-graph {
  width: 100%;
  height: 100%;
  min-height: 0;
}
</style>
