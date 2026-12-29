import type { AxiosInstance } from 'axios'
import type { Batch, Citation, Coverage, Detail, Draft, Formal, Limits, Requirement, Source, Submission } from '../types/requirement.ts'

export function requirementApi(client:AxiosInstance, pid:string) {
  const root='/projects/'+encodeURIComponent(pid)
  const base=root+'/requirement-batches'
  const path=root+'/requirements'
  const segment=encodeURIComponent
  const batch=(bid:string)=>base+'/'+segment(bid)
  const item=(rid:string)=>path+'/'+segment(rid)
  const links=(rid:string,v:number)=>item(rid)+'/versions/'+v+'/coverage'
  const get=async<T>(url:string,params={})=>(await client.get<T>(url,{params})).data
  const post=async<T>(url:string,data:unknown)=>(await client.post<T>(url,data)).data
  return {
    batches:()=>get<{items:Batch[];limits:Limits}>(base),
    batch:(bid:string,version?:number)=>get<Batch>(batch(bid),{version}),
    list:(filters:Record<string,string>)=>get<Requirement[]>(path,filters),
    detail:(id:string)=>get<Detail>(item(id)),
    create:(doc:Draft)=>post<Requirement>(path,doc),
    save:async(id:string,edit:number,doc:Draft)=>
      (await client.put<Requirement>(item(id),{base:edit,document:doc})).data,
    review:(id:string,baseEdit:number,action:string,criterion?:string,reason='')=>
      post<Requirement>(item(id)+'/reviews',{base:baseEdit,action,criterion,reason}),
    prepare:(data:unknown)=>post<{uploads:Source[]}>(base+'/uploads',data),
    send:(key:string,aid:string,file:Blob)=>client.put(base+'/uploads/'+segment(key)+'/'+segment(aid),file,
      {headers:{'Content-Type':'application/octet-stream'},timeout:60000}),
    publish:(key:string)=>post<Batch>(base+'/uploads/'+segment(key)+'/publish',{}),
    original:async(ref:Citation)=>(await client.get<Blob>(batch(ref.batch_id)+'/versions/'+ref.version+
      '/sources/'+segment(ref.source),{responseType:'blob',timeout:60000})).data,
    handoff:(b:Batch)=>get<{instruction:string}>(batch(b.id)+'/drafting/'+b.version),
    history:(bid:string)=>get<Submission[]>(batch(bid)+'/suggestions'),
    decide:(bid:string,sid:string,body:unknown)=>post<{rid:string|null}>(batch(bid)+'/suggestions/'+segment(sid),body),
    cases:(params:Record<string,string>)=>get<Formal[]>(root+'/requirement-cases',params),
    coverage:(rid:string,v:number)=>get<Coverage>(links(rid,v)),
    associate:(rid:string,v:number,body:unknown)=>post<{edit:number}>(links(rid,v),body),
  }
}
export type RequirementApi = ReturnType<typeof requirementApi>
