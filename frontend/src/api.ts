export type Settings = {id:number;timezone:string;budget_jpy:number;external_paused:boolean|number;provider:'mock'|'template';version:number};
export type Registry = 'providers'|'channels'|'categories';
export type Row = {id:string;version:number;[key:string]:unknown};
export type Audit = {id:string;action:string;entity_type:string;result:string;timestamp:string};
let csrf = '';
export function setCsrf(value:string){csrf=value}
export async function api<T>(path:string,method='GET',body?:unknown):Promise<T>{
  const res=await fetch('/api/v1'+path,{method,credentials:'same-origin',headers:{...(body instanceof FormData?{}:{'Content-Type':'application/json'}),...(csrf?{'X-CSRF-Token':csrf}:{})},...(body===undefined?{}:{body:body instanceof FormData?body:JSON.stringify(body)})});
  const data=await res.json();
  if(!res.ok) throw new Error(data.error?.message??'処理に失敗しました。');
  return data as T;
}
export function japanDate(iso:string){return new Intl.DateTimeFormat('ja-JP',{dateStyle:'short',timeStyle:'medium',timeZone:'Asia/Tokyo'}).format(new Date(iso))}
