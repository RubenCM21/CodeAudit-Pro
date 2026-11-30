/* Contrato de evaluación compartido. IDs para correlacionar evidencia, no pruebas de autoría. */
export const CONTRACT_VERSION='codeaudit-evidence-1';
const clean=(s,n=180)=>String(s??'').trim().slice(0,n);
const validLine=n=>Number.isSafeInteger(Number(n))&&Number(n)>0?Number(n):null;
const normalizeCategory=category=>{
 const c=clean(category,60).toLowerCase();
 if(['ia','procedencia','procedencia_ia'].includes(c))return 'ia';
 if(['errores','error','riesgo','error potencial'].includes(c))return 'errores';
 if(['malas_practicas','practicas','mala práctica','mala practica'].includes(c))return 'practicas';
 return null;
};
export function baselineFromReport(report,code){
 if(!report||!Array.isArray(report.hallazgos))return null;
 const lines=String(code??'').split(/\r?\n/);
 const used=new Set();
 const record=(categoria,regla,linea,titulo,evidencia,certeza='no calibrada')=>{
  const n=validLine(linea);if(!n||n>lines.length)return null;
  let id=`${categoria}:${clean(regla,40)}@L${n}`;
  if(used.has(id)){let index=2;while(used.has(`${id}-${index}`))index++;id=`${id}-${index}`;}
  used.add(id);
  return {id,categoria,regla:clean(regla,50),linea:n,titulo:clean(titulo,140),evidencia:clean(evidencia||lines[n-1],180),certeza:clean(certeza,90)};
 };
 const result=[];
 for(const signal of report.ia?.senales||[]){for(const line of (signal.lineas||[]).slice(0,3)){const x=record('ia',signal.senal,line,signal.senal,lines[line-1],'indicio no probatorio');if(x)result.push(x);}}
 for(const h of report.hallazgos){const category=h.tipo==='Mala práctica'?'practicas':h.tipo==='Error'||h.tipo==='Error potencial'?'errores':null;
  if(!category)continue;const x=record(category,h.regla,h.linea,h.titulo,h.evidencia,h.certeza_hallazgo||h.tipo);if(x)result.push(x);
 }
 return {version:CONTRACT_VERSION,lenguaje:clean(report.lenguaje,40),total:result.length,hallazgos:result};
}
export function compactBaseline(baseline,limit=20){
 if(!baseline)return null;
 // El inventario acotado es una muestra. No se considerarán desestimados los que no caben.
 const rows=[];
 for(const cat of ['ia','errores','practicas']){
  const all=baseline.hallazgos.filter(x=>x.categoria===cat);
  const cap=cat==='ia'?8:Math.floor((limit-8)/2);
  rows.push(...all.slice(0,cap));
 }
 return {version:CONTRACT_VERSION,total:baseline.total,incluidos:rows.length,hallazgos:rows.map(x=>({id:x.id,categoria:x.categoria,linea:x.linea,titulo:x.titulo,evidencia:x.evidencia.slice(0,105)}))};
}
export function reconcileReview(model,baseline,code){
 const allRows=baseline?.hallazgos||[];
 const includedIds=new Set(compactBaseline(baseline,32)?.hallazgos.map(x=>x.id)||[]);
 const rows=allRows.filter(x=>includedIds.has(x.id));
 const byId=new Map(rows.map(x=>[x.id,x]));
 const votes=Array.isArray(model?.verificacion_base)?model.verificacion_base.slice(0,120):[];
 const verified=new Map();
 const types={confirmado:0,cuestionado:0,incierto:0};
 for(const v of votes){const id=clean(v?.id,180);if(!byId.has(id)||verified.has(id))continue;
  const state=['confirmado','cuestionado','incierto'].includes(v.dictamen)?v.dictamen:'incierto';
  verified.set(id,{...byId.get(id),dictamen:state,explicacion:clean(v.explicacion,350)});types[state]++;
 }
 const source=String(code??'').split(/\r?\n/);
 const incoming=Array.isArray(model?.nuevos_hallazgos)?model.nuevos_hallazgos.slice(0,35):[];
 const additions=[];
 for(const v of incoming){
  const category=normalizeCategory(v?.categoria),line=validLine(v?.linea),evidence=clean(v?.evidencia,180);
  if(!category||!line||line>source.length||!evidence)continue;
  // Una observación adicional debe mostrar una evidencia que exista en la línea original.
  if(!source[line-1].includes(evidence))continue;
  if(rows.some(x=>x.categoria===category&&x.linea===line))continue;
  if(additions.some(x=>x.categoria===category&&x.linea===line&&x.evidencia===evidence))continue;
  additions.push({categoria:category,linea:line,evidencia:evidence,titulo:clean(v.titulo,150),explicacion:clean(v.explicacion,400),estado:'pendiente de revisión'});
 }
  return {evaluados:verified.size,total_base:rows.length,no_enviados:allRows.length-rows.length,coincidencias:types.confirmado,cuestionados:types.cuestionado,inciertos:types.incierto,sin_respuesta:rows.length-verified.size,adicionales:additions.length,detalle:[...verified.values()],nuevos:additions,nota:'Coincidencia entre herramientas, no prueba de verdad. Los ítems no enviados o sin respuesta no se consideran rechazados.'};
}
export function parseExternalReview(text){let value=String(text||'').trim();if(value.startsWith('```'))value=value.replace(/^```(?:json)?\s*/i,'').replace(/\s*```$/,'');
 let data;try{data=JSON.parse(value);}catch{throw Error('Pega solo JSON válido devuelto por el chat, sin comentarios adicionales.');}
 if(!data||typeof data!=='object'||Array.isArray(data))throw Error('La respuesta debe ser un objeto JSON.');
 if(data.contrato&&data.contrato!==CONTRACT_VERSION)throw Error('La respuesta usa otra versión del contrato.');
 return data;
}
