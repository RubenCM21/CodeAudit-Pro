/* CodeAudit Pro - aplicación web estática para GitHub Pages / localhost. El código evaluado se mantiene en el navegador.
   El motor Python se descarga como WebAssembly y corre en un Web Worker aislado.
   No usar eval/exec/import del código ANALIZADO: solo se llama a analizador.analyze_*.
*/
'use strict';
const PYODIDE_BASE='https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';
let pyodide = null;
const PY_FILES=['nucleo.py','estilo_ia.py','ia.py','reglas_python.py','reglas_llaves.py','flujo_python.py','semantica_python.py','profundidad_python.py','auditoria_avanzada.py','riesgos_multilenguaje.py','revision.py','analizador.py'];
async function boot(){
  try {
    importScripts(PYODIDE_BASE+'pyodide.js');
    pyodide=await loadPyodide({indexURL: PYODIDE_BASE});
    pyodide.FS.mkdirTree('/home/pyodide/codeaudit');
    for(const name of PY_FILES){
      const resource=new URL('./python/'+name, self.location.href);
      const response=await fetch(resource, {cache:'no-cache'});
      if(!response.ok) throw new Error('No se encontró el módulo '+name);
      pyodide.FS.writeFile('/home/pyodide/codeaudit/'+name,new Uint8Array(await response.arrayBuffer()));
    }
    await pyodide.runPythonAsync("import sys\nsys.path.insert(0, '/home/pyodide/codeaudit')\nimport analizador");
    self.postMessage({type:'ready'});
  }catch(error){self.postMessage({type:'boot-error',error:String(error?.message || error)});}
}
self.onmessage=async ({data})=>{
 if(data.type!=='analyze') return;
 const {id,action,payload,context={}}=data;
 self.postMessage({type:'progress',id,percent:18,label:'Clasificando el lenguaje y preparando el análisis estático…'});
 try{
   if(!pyodide) throw new Error('Motor no inicializado');
   let expression;
   if(action==='zip'){
     const bin=payload instanceof Uint8Array?payload:new Uint8Array(payload);
     pyodide.FS.writeFile('/home/pyodide/codeaudit/temp_upload.zip',bin);
     pyodide.globals.set('context_string',JSON.stringify(context));
     expression="analizador.analyze_zip(open('/home/pyodide/codeaudit/temp_upload.zip','rb').read(), include_sources=True, context=json.loads(context_string))";
   }else{
     pyodide.globals.set('payload_string',JSON.stringify(payload));
     pyodide.globals.set('context_string',JSON.stringify(context));
     expression = action==='project'
       ? "analizador.analyze_files([(f['nombre'], f['codigo']) for f in json.loads(payload_string)['archivos']], json.loads(context_string))"
       : "analizador.analyze_code(json.loads(payload_string)['codigo'], json.loads(payload_string).get('lenguaje','auto'), json.loads(context_string))";
   }
   self.postMessage({type:'progress',id,percent:48,label:'Inspeccionando reglas, flujo estático, indicios y recomendaciones…'});
   const resultString=await pyodide.runPythonAsync('import json\nimport analizador\njson.dumps('+expression+', ensure_ascii=False)');
   self.postMessage({type:'progress',id,percent:92,label:'Ensamblando hallazgos y evidencias…'});
   self.postMessage({type:'result',id,report:JSON.parse(resultString)});
 }catch(error){self.postMessage({type:'error',id,error:String(error?.message || error).slice(0,350)});}
 finally{
   if(action==='zip' && pyodide){try{pyodide.FS.unlink('/home/pyodide/codeaudit/temp_upload.zip');}catch(_){}}
 }
};
boot();
