// Cliente del hilo del motor: convierte los mensajes en promesas.
export function crearMotor({ alRegistrar, alListo, alFallar }) {
  const worker = new Worker(new URL('./motor-worker.js', import.meta.url), { type: 'module' });
  const pendientes = new Map();
  let siguiente = 1;

  worker.onmessage = ({ data }) => {
    if (data.tipo === 'registro') alRegistrar(data.mensaje, data.clase);
    else if (data.tipo === 'listo') alListo(data.datos);
    else if (data.tipo === 'fallo') alFallar(data.mensaje);
    else if (data.tipo === 'respuesta') {
      const promesa = pendientes.get(data.id);
      if (!promesa) return;
      pendientes.delete(data.id);
      if (data.error) promesa.reject(new Error(data.error));
      else promesa.resolve(data.datos);
    }
  };
  worker.onerror = (e) => alFallar(e.message || 'El navegador no pudo iniciar el motor.');

  return {
    pedir(accion, datos = {}) {
      const id = siguiente++;
      return new Promise((resolve, reject) => {
        pendientes.set(id, { resolve, reject });
        worker.postMessage({ id, accion, datos });
      });
    },
  };
}

/** Si la pagina la sirve servidor.py, hay compiladores y linters disponibles en el equipo. */
export async function estadoLocal() {
  if (!['localhost', '127.0.0.1'].includes(location.hostname)) return null;
  try {
    const respuesta = await fetch('api/estado', { cache: 'no-store' });
    if (!respuesta.ok) return null;
    const datos = await respuesta.json();
    return datos.servicio === 'codeaudit' ? datos : null;
  } catch {
    return null;
  }
}

export async function compilarLocal(archivos) {
  const respuesta = await fetch('api/compilar', {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ archivos }),
  });
  if (!respuesta.ok) throw new Error('El servidor local no pudo compilar.');
  return (await respuesta.json()).externos;
}
