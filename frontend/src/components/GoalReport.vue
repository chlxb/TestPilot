<script setup lang="ts">
import { stateLabels } from '../types/task'
import { computed } from 'vue'
import type { TestReport, ScenarioResult, Scenario } from '../types/task'

const props=defineProps<{ report:TestReport }>()
const labels:Record<ScenarioResult,string>={
  matched:'符合预期',mismatch:'不符合预期',pending:'预期待确认',blocked:'执行受阻',uncovered:'未覆盖'
}
const reasons:Record<string,string>={operations:'操作次数耗尽',time:'时间耗尽',finished:'Agent 已提交探索结果'}
const snapshot=computed(()=>props.report.task.goal)
const data=computed(()=>props.report.goal)
const steps=computed(()=>new Map(data.value?.steps.map(row=>[row.seq,row])))
function source(s:Scenario) {
  if(s.source?.startsWith('standard:')){
    const ref=snapshot.value?.standards[Number(s.source.slice(9))]
    if(ref) return '标准 V'+ref.version+' · '+ref.condition+' · '+ref.expected
  }
  return ({user:'用户说明',suggested:'建议预期',conflict:'依据冲突',unknown:'缺少依据'} as Record<string,string>)[s.source || ''] || '暂无依据'
}
</script>
<template>
  <section v-if="snapshot" aria-label="目标场景">
    <h3>本次目标</h3>
    <p>{{ snapshot.objective }}</p>
    <p>入口 {{ snapshot.url }} · {{snapshot.auth_mode}} · {{snapshot.used ?? 0}} 次 · {{snapshot.elapsed ?? 0}} 秒</p>
    <p v-if="report.task.diagnostic_message" role="status">{{report.task.diagnostic_message}}</p>
    <p v-if="snapshot.expected">预期 {{snapshot.expected}}</p>
    <p v-if="snapshot.constraints">约束 {{snapshot.constraints}}</p>
    <p>停止原因 {{reasons[snapshot.stop || ''] || stateLabels[report.task.state]}}</p>
    <p v-if="!data?.verified" role="alert" class="workflow-error">本次证据不完整，请核对缺失项。历史判断仅供参考。</p>
    <p v-else-if="data.all_matched" class="good">本次计划中的目标均有证据符合预期</p>
    <div class="metrics">
      <div v-for="(label,k) in labels" :key="k" :class="k"><strong>{{data?.counts?.[k] ?? '—'}}</strong>{{label}}</div>
    </div>
    <article v-for="s in data?.scenarios || snapshot.plan" :key="s.id || s.target" :id="'scenario-'+s.id">
      <h4>{{s.title}} · {{labels[s.outcome || 'uncovered']}}</h4>
      <p>目标 {{ s.target+1 }} · {{snapshot.objective.split('\n')[s.target]}}</p>
      <p v-if="s.precondition">前提 · {{s.precondition}}</p>
      <p v-if="s.steps">计划步骤 · {{s.steps}}</p>
      <p>预期 · {{s.expected || '待补充'}}（{{source(s)}}）</p>
      <p>实际 · {{s.observed || '暂无可复核观察'}}</p>
      <p>Codex 判断 · {{s.reason || '尚未完成'}}</p>
      <p v-if="s.change">路径调整 · {{s.change}}</p>
      <p v-if="s.missing?.length" class="workflow-error">证据缺失或已变更，无法复核步骤 {{s.missing.join('、')}}</p>
      <details v-for="i in s.evidence" :key="i">
        <summary>步骤 {{i}} · {{steps.get(i)?.action?.op || '证据不可用'}}</summary>
        <template v-if="steps.has(i)">
          <p>{{steps.get(i)?.observation.path}} {{steps.get(i)?.observation.text}}</p>
          <p v-for="(dialog,n) in steps.get(i)?.observation.dialogs" :key="n">弹窗 · {{ dialog }}</p>
        </template>
        <p v-else>当前缺少可核验的步骤，无法复核该结论。</p>
      </details>
      <RouterLink v-if="data?.verified && (s.outcome==='matched'||s.outcome==='mismatch')" class="workflow-link"
        :to="{path:'/assets/cases',query:{task:report.task.id,scenario:s.id}}">查看来源用例</RouterLink>
    </article>
    <details v-if="data?.steps.length">
      <summary>完整操作路径（{{data.steps.length}} 步）</summary>
      <p v-for="s in data.steps" :key="s.seq">#{{s.seq}} {{s.action.op}} {{s.action.ref}} · {{s.observation.path}} {{s.observation.blocked}} {{s.observation.text}}</p>
    </details>
  </section>
</template>
<style scoped>
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(100px,1fr));gap:8px}
.metrics div{padding:12px;border-radius:9px;background:#edf2fb}
.metrics strong{display:block;font-size:22px}
.metrics .mismatch{background:#fff0ec;color:#a13524}
.metrics .matched{background:#e7f6ef;color:#096447}
article{border-bottom:1px solid #e2e8f3;padding:16px 0}
h4,p{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6;margin:7px 0}
details{background:#f6f8fc;padding:10px;margin:8px 0}
summary{cursor:pointer}
.workflow-link{color:#2456d7}
</style>
