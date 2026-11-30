import {DEFAULT_MODELS, PROVIDER_LABELS, concisePrompt, requestAI,listProviderModels,generatePatchedDraft,extractJson,normalizeReview,validateCorrection,checkReviewEvidence} from './ai-client.mjs';
import {baselineFromReport, parseExternalReview, reconcileReview, CONTRACT_VERSION} from './consistency.mjs';
const $=id=>document.getElementById(id);
const el=(tag,text,cls='')=>{const node=document.createElement(tag);node.textContent=text; if(cls)node.className=cls;return node;};
const snapshot=()=>window.CodeAuditBridge?.snapshot()||{code:$('code').value,language:$('language').value,type:$('projectType').value,criteria:$('criteria').value};
let abortController=null,ownerSiteKey='',turnstileWidget=null;
let correctionSnapshot='',correctionDraft='';
const baseline=()=>{const s=snapshot();return baselineFromReport(window.CodeAuditBridge?.validatedReport(),s.code);};
function loadTurnstile(){
  if(window.turnstile){maybeRenderTurnstile();return;}
  if(document.getElementById('turnstile-script'))return;
  const script=document.createElement('script');script.id='turnstile-script';script.async=true;
  script.src='https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
  script.addEventListener('load',()=>maybeRenderTurnstile());
  script.addEventListener('error',()=>{$('turnstile').textContent='No se pudo iniciar la verificación. Usa tu propia clave de API.';});
  document.head.append(script);
}
function maybeRenderTurnstile(){
  if(!ownerSiteKey || !window.turnstile || turnstileWidget!==null)return;
  turnstileWidget=window.turnstile.render('#turnstile',{sitekey:ownerSiteKey,theme:'auto'});
}
window.addEventListener('turnstile-ready',maybeRenderTurnstile);

const setStatus=(s,bad=false)=>{const x=$('aiApiStatus');x.textContent=s;x.classList.toggle('api-error',bad);};
function selectPrompt(){
  try{const s=snapshot();$('promptResult').value=concisePrompt($('promptType').value,s.code,s,null);$('promptMeta').textContent=`${$('promptResult').value.length.toLocaleString('es-PE')} caracteres. Modo independiente: no incorpora hallazgos locales. Para comparar, ejecuta también el modo 1 sobre el mismo código. Revisa secretos antes de compartir.`;}
  catch(e){$('promptResult').value='';$('promptMeta').textContent=e.message;}
}
$('makePrompt').addEventListener('click',selectPrompt);
$('promptType').addEventListener('change',selectPrompt);
$('copyPromptNew').addEventListener('click',async()=>{if(!$('promptResult').value)selectPrompt();if(!$('promptResult').value)return;try{await navigator.clipboard.writeText($('promptResult').value);$('promptMeta').textContent='Prompt copiado. Tú eliges dónde compartirlo.';}catch{$('promptResult').select();$('promptMeta').textContent='Selecciona el contenido y cópialo manualmente.';}});
$('downloadPrompt').addEventListener('click',()=>{if(!$('promptResult').value)selectPrompt();if(!$('promptResult').value)return;const u=URL.createObjectURL(new Blob([$('promptResult').value],{type:'text/plain;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download='codeaudit-prompt.txt';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);});
function updateProvider(){const p=$('aiProvider').value;const owner=p==='owner';$('byokFields').hidden=owner||p==='ollama';$('customApiFields').hidden=p!=='compatible';$('ownerFields').hidden=!owner;$('aiModel').value=DEFAULT_MODELS[p];$('modelLookupResult').textContent='';$('providerNotes').textContent=owner?'Requiere despliegue con función Netlify protegida; no funciona en un ZIP estático por sí solo.':`Proveedor: ${PROVIDER_LABELS[p]}. Modelo modificable; comprueba cuáles están habilitados en tu cuenta. ${p==='ollama'?'Requiere Ollama ejecutándose en tu equipo y permisos CORS para este dominio.':'La clave no se almacena en CodeAudit.'}`;setStatus('');}
$('aiProvider').addEventListener('change',updateProvider);
$('clearAiKey').addEventListener('click',()=>{$('aiKey').value='';setStatus('Clave retirada de este formulario.');});
$('aiAbort').addEventListener('click',()=>abortController?.abort());
function renderSection(root,title,items){const panel=el('section','','ai-review-section');panel.append(el('h4',`${title} · ${items.length}`));if(!items.length)panel.append(el('p','No se recibieron hallazgos en esta categoría. Esto no garantiza ausencia de problemas.','muted-note'));else items.forEach(x=>{const card=el('article','','ai-review-result');card.append(el('strong',`${x.linea?`L${x.linea} · `:''}${x.titulo}`));if(x.evidencia)card.append(el('code',x.evidencia));card.append(el('small',x.evidencia_valida?'Evidencia: línea y texto verificados':'Evidencia NO verificable literalmente; comprobar antes de aceptar',x.evidencia_valida?'evidence-ok':'evidence-uncertain'));if(x.regla)card.append(el('small',`Referencia o regla declarada: ${x.regla}`));if(x.gravedad!=='no indicada')card.append(el('small',`Gravedad estimada: ${x.gravedad}`));if(x.explicacion)card.append(el('p',x.explicacion));if(x.sugerencia)card.append(el('p',`Corrección sugerida: ${x.sugerencia}`));if(x.confianza!=='no especificada')card.append(el('small',`Confianza declarada por el modelo: ${x.confianza}`));panel.append(card);});root.append(panel);}
function renderReview(r){const root=$('aiReviewOutput');root.replaceChildren();root.append(el('p',`Proveedor: ${r.proveedor||'Chat externo'} · Modelo solicitado: ${r.modelo_solicitado||'no indicado'} · Modelo informado: ${r.modelo_reportado||'no informado'}`,'model-provenance')); const ia=el('section','','ai-review-section');ia.append(el('h4','01 · Procedencia e indicios de IA'));ia.append(el('p',r.ia.conclusion));ia.append(el('small',r.ia.advertencia));if(!r.ia.senales.length)ia.append(el('p','El modelo no detalló señales comprobables.','muted-note'));r.ia.senales.forEach(s=>{const line=s.linea?`L${s.linea} · `:'';const card=el('article','','ai-review-result');card.append(el('strong',line+s.evidencia));card.append(el('p',s.interpretacion));if(s.mejora)card.append(el('p',`Mejora recomendada: ${s.mejora}`));card.append(el('small',s.evidencia_valida?'Texto contrastado con la línea original':'Señal sin coincidencia literal; verificar contexto',s.evidencia_valida?'evidence-ok':'evidence-uncertain')); ia.append(card);});root.append(ia);renderSection(root,'02 · Errores y riesgos',r.errores);renderSection(root,'03 · Malas prácticas',r.practicas);if(r.conclusion)root.append(el('p',r.conclusion,'ai-conclusion'));if(r.evidencia_verificada)root.append(el('p',`${r.evidencia_verificada.verificables} evidencias con coincidencia literal y ${r.evidencia_verificada.no_verificables} sin coincidencia. Esta verificación no demuestra que la conclusión de la IA sea correcta.`, 'mode-small'));renderCorrections(root,r);if(r.comparacion)renderComparison($('comparisonOutput'),r.comparacion);else $('comparisonOutput').replaceChildren(el('p','Sin análisis local reciente no es posible calcular coincidencias.','muted-note'));}

function renderComparison(root,data){
 root.replaceChildren();
 const heading=el('h3','Matriz de concordancia entre modalidades');root.append(heading);
 const summary=el('div','','comparison-grid');
 for(const [title,number] of [['Confirmados por IA',data.coincidencias],['Cuestionados',data.cuestionados],['Indeterminados',data.inciertos],['Sin evaluar',data.sin_respuesta],['No enviados',data.no_enviados],['Novedades verificables',data.adicionales]]){
  const card=el('div','','comparison-stat');card.append(el('strong',String(number)),el('span',title));summary.append(card);
 }root.append(summary);
 root.append(el('p',`De ${data.total_base} hallazgos del motor, la IA emitió un dictamen vinculable para ${data.evaluados}. ${data.nota}`,'mode-small'));
 if(data.detalle.length){const table=el('table','','comparison-table');const head=el('thead');const header=el('tr');for(const n of ['ID de evidencia','Resultado','Justificación'])header.append(el('th',n));head.append(header);table.append(head);const body=el('tbody');for(const row of data.detalle){const tr=el('tr');tr.append(el('td',row.id),el('td',row.dictamen),el('td',row.explicacion));body.append(tr);}table.append(body);const wrapper=el('div','','table-scroll');wrapper.append(table);root.append(wrapper);}
 if(data.nuevos.length){root.append(el('h4','Novedades propuestas por IA, pendientes de revisión'));for(const x of data.nuevos){const card=el('article','','ai-review-result');card.append(el('strong',`${x.categoria.toUpperCase()} · L${x.linea} · ${x.titulo}`),el('code',x.evidencia),el('p',x.explicacion));root.append(card);}}
}
function downloadText(file,text){const u=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
function renderCorrections(root,r){
 const s=snapshot(); const review=r.propuesta||validateCorrection(r,s.code);
 const panel=el('section','','ai-review-section v9-corrections');panel.append(el('h4','04 · Solución y código corregido (borrador)'));
 panel.append(el('p','Los modelos pueden proponer correcciones incorrectas. Revisa diferencias, ejecuta pruebas en tu entorno y aprueba cada cambio. No se aplica nada de forma automática.'));
 panel.append(el('p',`${review.parches_validos.length} parches con línea original coincidente; ${review.parches_rechazados.length} rechazados. ${review.nota}`,'mode-small'));
 correctionSnapshot=s.code;correctionDraft=review.codigo_completo|| (review.parches_validos.length?generatePatchedDraft(s.code,review.parches_validos):'');
 if(correctionDraft){
  const pre=el('textarea','','corrected-code-view');pre.value=correctionDraft;pre.readOnly=true;pre.rows=15;pre.setAttribute('aria-label','Borrador de código corregido');panel.append(pre);
  const actions=el('div','','mode-actions');
  const copy=el('button','Copiar código corregido','secondary-btn');copy.type='button';copy.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(pre.value);setStatus('Borrador copiado. Revisa y prueba antes de usar.');}catch{pre.select();setStatus('Selecciona y copia el código manualmente.');}});
  const download=el('button','Descargar borrador','secondary-btn');download.type='button';download.addEventListener('click',()=>downloadText('codeaudit-borrador-corregido.txt',pre.value));
  actions.append(copy,download);panel.append(actions);
 }else panel.append(el('p','El modelo no entregó código completo ni parches con correspondencia exacta. Revisa sus sugerencias por línea.','muted-note'));
 if(r.pruebas_sugeridas?.length){panel.append(el('h4','Pruebas recomendadas'));for(const x of r.pruebas_sugeridas)panel.append(el('p',`• ${x}`));}
 root.append(panel);
}
$('lookupModels').addEventListener('click',async()=>{
 const p=$('aiProvider').value;const btn=$('lookupModels');btn.disabled=true;$('modelLookupResult').textContent='Consultando modelos habilitados para tu cuenta...';
 try{const entries=await listProviderModels(p,$('aiKey').value);if(!entries.length)throw Error('La API no devolvió modelos disponibles.');
 const dl=$('modelOptions');dl.replaceChildren();for(const x of entries.slice(0,180)){const o=document.createElement('option');o.value=x.id;o.label=x.name;dl.append(o);}
 $('modelLookupResult').textContent=`${entries.length} modelos informados por ${PROVIDER_LABELS[p]}; escribe o selecciona el ID en el campo Modelo. Las cuotas dependen de tu cuenta.`;
 }catch(e){$('modelLookupResult').textContent=e.message;}finally{btn.disabled=false;}
});
$('compareExternal').addEventListener('click',()=>{
 try{
  const raw=parseExternalReview($('externalReviewJson').value);
  const nr=normalizeReview(raw,16);
  nr.proveedor='Chat externo';
  nr.modelo_solicitado='No comunicado';
  nr.modelo_reportado='No comunicado';
  nr.propuesta=validateCorrection(nr,snapshot().code);
  nr.evidencia_verificada=checkReviewEvidence(nr,snapshot().code);
  nr.contrato=raw.contrato||null;
  const b=baseline();
  if(b)nr.comparacion=reconcileReview(raw,b,snapshot().code);
  renderReview(nr);
  setStatus(b?`Respuesta del chat: ${nr.comparacion.evaluados} dictámenes cotejados con el motor local.`:'Respuesta del chat cargada: revisa señales, fallas, prácticas y código propuesto. Ejecuta la modalidad local si deseas comparar.');
 }catch(e){setStatus(e.message,true);}
});

async function enableOwner(){try{const r=await fetch('/.netlify/functions/ai-review',{method:'GET',headers:{accept:'application/json'}});if(!r.ok)throw Error();const data=await r.json();if(!data.enabled)throw Error();ownerSiteKey=data.siteKey||'';if(!ownerSiteKey)throw Error();const option=document.createElement('option');option.value='owner';option.textContent='Clave del propietario · acceso protegido';$('aiProvider').prepend(option);$('aiProvider').value='owner';updateProvider();loadTurnstile();}catch{/* No habilitar modo del propietario en despliegue estático */}}
$('startAiReview').addEventListener('click',async()=>{
  if(abortController)return;
  const s=snapshot();if(!s.code.trim()){setStatus('Primero pega o carga código en el editor.',true);return;}const local=baseline();if(!local){setStatus('El modo híbrido requiere primero ejecutar el análisis automático sobre el código y contexto actuales.',true);return;}
  if(!$('consentAi').checked){setStatus('Confirma que deseas enviar este código al proveedor seleccionado.',true);return;}
  const provider=$('aiProvider').value,button=$('startAiReview');
  abortController=new AbortController();const timeout=setTimeout(()=>abortController?.abort(),55000);button.disabled=true;$('aiAbort').hidden=false;setStatus('Consultando el modelo. No se ejecuta tu código.');
  try{let token='';if(provider==='owner'){token=window.turnstile?.getResponse(turnstileWidget)||'';if(!token)throw Error('Completa la comprobación antiabuso.');}
    const review=await requestAI({provider,key:$('aiKey').value,model:$('aiModel').value,depth:$('aiDepth').value,endpoint:$('aiEndpoint').value,code:s.code,context:s,baseline:local,signal:abortController.signal,turnstileToken:token});renderReview(review);setStatus(`Auditoría híbrida completada con ${review.proveedor}. Modelo informado: ${review.modelo_reportado}. Revisa los hallazgos y el borrador de corrección.`);
  }catch(e){setStatus(e.message,true);}finally{clearTimeout(timeout);abortController=null;button.disabled=false;$('aiAbort').hidden=true;if(provider==='owner'&&window.turnstile&&turnstileWidget!==null)window.turnstile.reset(turnstileWidget);}
});
updateProvider();enableOwner();
