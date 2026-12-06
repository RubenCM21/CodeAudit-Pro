// Pruebas de lo que protege la modalidad con IA. Uso: node --test pruebas/test_ia.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { ocultarSecretos } from '../web/ia/secretos.js';
import { extraerJson, normalizar, conciliar } from '../web/ia/contrato.js';

test('oculta credenciales y las repone en la respuesta', () => {
  const codigo = 'password = "S3creta!2024"\nurl = "postgres://app:clave123@db/x"\nk = "ghp_abcdefghijklmnopqrstuvwxyz0123"\n';
  const { texto, cantidad, reponer } = ocultarSecretos(codigo);
  assert.equal(cantidad, 3);
  for (const secreto of ['S3creta!2024', 'clave123', 'ghp_abcdefghijklmnopqrstuvwxyz0123']) assert.ok(!texto.includes(secreto));
  assert.equal(reponer({ a: [texto] }).a[0], codigo);
});

test('no toca el código sin credenciales', () => {
  const codigo = 'int total = 0;\nString nombre = "Ana";\n';
  assert.deepEqual(ocultarSecretos(codigo).texto, codigo);
});

test('acepta JSON con cerca y rechaza otra versión', () => {
  assert.equal(extraerJson('```json\n{"conclusion":"ok"}\n```').conclusion, 'ok');
  assert.throws(() => extraerJson('{"contrato":"otro-9"}'), /versión/);
  assert.throws(() => extraerJson('no es json'), /JSON/);
});

test('solo acepta parches cuya línea original coincide', () => {
  const revision = normalizar({ parches: [{ linea: 1, antes: 'a = 1', despues: 'a = 2' }, { linea: 2, antes: 'inventada', despues: 'x' }] }, 'a = 1\nb = 2');
  assert.equal(revision.borrador, 'a = 2\nb = 2');
  assert.equal(revision.rechazados.length, 1);
});

test('descarta un archivo corregido que omite partes', () => {
  const revision = normalizar({ codigo_corregido: 'def f():\n    pass\n# ... resto del código', alcance_correccion: 'completo' }, 'x = 1\n');
  assert.equal(revision.borrador, '');
});

test('marca las citas que no existen y cuenta la concordancia', () => {
  const codigo = 'x = 1\ny = x / 0';
  const revision = normalizar({ errores: [{ linea: 2, titulo: 'a', evidencia: 'x / 0' }, { linea: 1, titulo: 'b', evidencia: 'nada' }] }, codigo);
  assert.deepEqual(revision.errores.map((e) => e.verificada), [true, false]);
  const base = { total: 1, incluidos: [{ id: 'errores:ERR@L2', categoria: 'errores', linea: 2, titulo: 't' }] };
  const c = conciliar({ verificacion_base: [{ id: 'errores:ERR@L2', dictamen: 'confirmado' }, { id: 'otro', dictamen: 'confirmado' }] }, base, codigo);
  assert.equal(c.confirmado, 1);
  assert.equal(c.sinRespuesta, 0);
});
