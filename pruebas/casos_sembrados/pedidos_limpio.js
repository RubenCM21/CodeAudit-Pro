const CONSULTA = "SELECT id, monto FROM pedidos WHERE id = ?";
const TIPO_ENVIO = 1;
const TIPO_FACTURA = 2;

export function mostrar(elemento, nombre) {
  elemento.textContent = `Hola ${nombre}`;
}

export function buscar(db, id) {
  return db.query(CONSULTA, [id]);
}

export async function cargar(cliente, ids) {
  const respuesta = await cliente.pedidosPorLote(ids);
  return respuesta.reduce((total, pedido) => total + pedido.montoEnCentimos, 0);
}

export function atender(pedido, acciones) {
  if (!pedido.pagado) {
    return null;
  }
  switch (pedido.tipo) {
    case TIPO_ENVIO:
      return acciones.enviar(pedido);
    case TIPO_FACTURA:
      return acciones.facturar(pedido);
    default:
      throw new RangeError(`Tipo de pedido no admitido: ${pedido.tipo}`);
  }
}
