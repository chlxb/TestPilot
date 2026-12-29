import type {Batch, Limits} from '../types/requirement.ts'
import type {RequirementApi} from '../api/requirements.ts'

export interface Incoming {file:File; kind:string; note:string; replaces?:string; status:string; error:string}
export function incoming(file:File,kind=file.name.split('.').pop()?.toLowerCase()??''):Incoming {
  return {file,kind,note:'',status:'待保存',error:''}
}
export function validate(rows:Incoming[],limits:Limits) {
  const errors=rows.map(row=>{
    if(!limits.formats.includes(row.kind))return '格式不支持'
    if(!row.file.size)return '文件为空'
    if(row.file.size>limits.size)return '单项过大'
    return row.error
  })
  const total=rows.reduce((n,x)=>n+x.file.size,0)
  const problem=rows.length>limits.count?'单次数量超限':total>limits.total?'本次总容量超限':
    !rows.length?'请先添加资料':errors.some(Boolean)?'请检查标记的资料':''
  return {errors,total,problem}
}
export function plain(text:string){
  return incoming(new File([text],'聊天记录.txt',{type:'text/plain'}),'text')
}
async function digest(file:File){
  const bytes=await crypto.subtle.digest('SHA-256',await file.arrayBuffer())
  return [...new Uint8Array(bytes)].map(n=>n.toString(16).padStart(2,'0')).join('')
}
export async function upload(api:RequirementApi,rows:Incoming[],key:string,title:string,origin:string,b?:Batch){
  const items=[]
  for(const x of rows){
    items.push({name:x.file.name,kind:x.kind,note:x.note,size:x.file.size,digest:await digest(x.file),replaces:x.replaces})
  }
  const plan=await api.prepare({request_id:key,title,origin,batch_id:b?.id,base:b?.version??0,items})
  for(const [i,x] of rows.entries()){
    x.status='上传中'
    try {
      await api.send(key,plan.uploads[i].asset_id,x.file)
      x.status='已上传'
    }catch(e){
      x.status='待重试'
      if((e as {response?:{status:number}}).response?.status===422)x.error='内容或格式无效，请替换'
      throw e
    }
  }
  return api.publish(key)
}


export function pageNumber(value:string){
  const m=value.match(/(?:第\s*|page\s*|^)(\d{1,5})(?:\s*页|$|\b)/i)
  return m && Number(m[1])>0 ? Number(m[1]) : null
}
export function sourceMode(kind:string){
  if(['md','txt','text'].includes(kind))return 'text'
  if(['jpg','jpeg','png'].includes(kind))return 'image'
  return kind==='pdf'?'pdf':'download'
}
