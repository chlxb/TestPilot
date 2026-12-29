import type { CandidateCase } from '../types/case.ts'

export function groupCases(items: CandidateCase[], module: string, types: string[], search: string) {
  const result = new Map<string, CandidateCase[]>()
  for (const item of items) {
    if (!item.case_id || !item.official) continue
    const current = item.official
    if (module && module !== current.module) continue
    if (types.length && !types.some(t => current.types.includes(t))) continue
    if (![current.title, current.steps, current.module, ...current.types].join(' ').toLowerCase()
      .includes(search.trim().toLowerCase())) continue
    const bucket = result.get(current.module) ?? []
    bucket.push(item)
    result.set(current.module, bucket)
  }
  return [...result].map(([name,rows]) => ({ name, rows }))
}

export function selectCases(current: Map<string,number>, rows: CandidateCase[], add: boolean) {
  const next = new Map(current)
  for (const row of rows) {
    if (!row.case_id) continue
    if (!add) next.delete(row.case_id)
    else if (row.executable && row.case_version && !next.has(row.case_id)) next.set(row.case_id,row.case_version)
  }
  return next
}

export function regressionInput(name:string, config:string, headed:boolean, selected:Map<string,number>) {
  return { name:name.trim(), configuration_id:config, headed, mode:'regression' as const,
    case_ids:[...selected.keys()], versions:Object.fromEntries(selected) }
}
