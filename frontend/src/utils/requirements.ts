import type { Batch, Citation, Draft, Requirement } from '../types/requirement.ts'

export const stages = {draft:'草稿',pending:'待审核',approved:'已确认',archived:'已归档'}
export const statuses = {uncovered:'未覆盖',review:'需复核',waiting:'已关联待验证',ready:'可执行',unknown:'暂不可核实'}
export function reference(b:Batch, asset:string, location='原件全文'):Citation {
  return {batch_id:b.id,version:b.version,source:asset,location,excerpt:''}
}
export function blank(b:Batch):Draft {
  return {title:'',module:'',description:'',origin:b.origin,sources:b.sources.map(s=>reference(b,s.asset_id)),criteria:[],questions:[]}
}
export function editable(value:Draft):Draft {
  const copy:Draft=JSON.parse(JSON.stringify(value))
  delete copy.confirmed
  copy.criteria.forEach(c=>delete c.revision)
  return copy
}
export function matches(item:Requirement,q:string,module:string,stage:string) {
  return (!module || item.module===module) && (stage?item.stage===stage:item.stage!=='archived') &&
    (item.number+' '+item.title).toLowerCase().includes(q.trim().toLowerCase())
}
export function latestRequest() {
  let generation=0
  return ()=>{ const seq=++generation; return ()=>generation===seq }
}


export function moveRule<T>(list:T[],index:number,delta:number){
  const to=index+delta
  if(index<0 || index>=list.length || to<0 || to>=list.length)return
  list.splice(to,0,...list.splice(index,1))
}
export function removeRule(doc:Draft,id:string){
  doc.criteria=doc.criteria.filter(c=>c.id!==id)
  for(const q of doc.questions)q.affected=q.affected.filter(x=>x!==id)
}
export function newRule(doc:Draft) {
  doc.criteria.push({id:crypto.randomUUID(),condition:'',expected:'',sources:doc.sources.slice(0,1).map(s=>({...s}))})
}


export function compareVersions(current:Draft,previous?:Draft) {
  const old=new Map(previous?.criteria.map(x=>[x.id,x]))
  const changes=current.criteria.map(row=>{
    const before=old.get(row.id)
    old.delete(row.id)
    const changed=before && (before.condition!==row.condition || before.expected!==row.expected)
    const evidence=before && JSON.stringify(before.sources)!==JSON.stringify(row.sources)
    return {row,before,action:!before?'新增':changed?'已调整':evidence?'依据有变化':'沿用'}
  })
  return [...changes,...[...old.values()].map(row=>({row,before:row,action:'已移除'}))]
}
export function blockers(d:Draft){
  const errors=[]
  if(!d.title.trim() || !d.module.trim() || !d.description.trim())errors.push('请补齐标题、模块及业务描述')
  if(!d.criteria.length)errors.push('请至少添加一条验收标准')
  if(d.questions.some(q=>!q.answer.trim()))errors.push('待确认问题尚未解决')
  if(d.criteria.some(x=>!d.confirmed?.includes(x.id)))errors.push('仍有标准等待人工确认')
  return errors
}
