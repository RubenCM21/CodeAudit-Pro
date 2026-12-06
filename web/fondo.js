// Fondo de la portada: un arbol sintactico que se ramifica, recorrido por pulsos.
import { sinMovimiento } from './dom.js';

export function iniciarFondo(lienzo) {
  const g = lienzo.getContext('2d');
  let nodos = [];
  let aristas = [];
  let ancho = 0;
  let alto = 0;
  let cuadro = 0;

  function sembrar() {
    const escala = devicePixelRatio || 1;
    ancho = lienzo.clientWidth;
    alto = lienzo.clientHeight;
    lienzo.width = ancho * escala;
    lienzo.height = alto * escala;
    g.setTransform(escala, 0, 0, escala, 0, 0);
    nodos = [];
    aristas = [];
    let semilla = 7;
    const azar = () => { semilla = (semilla * 48271) % 2147483647; return semilla / 2147483647; };
    const ramificar = (x, y, abertura, nivel) => {
      const yo = nodos.push({ x, y, nivel }) - 1;
      if (nivel >= 5) return yo;
      const hijos = nivel < 2 ? 3 : azar() > 0.45 ? 2 : 1;
      for (let i = 0; i < hijos; i++) {
        const dx = abertura * (hijos === 1 ? azar() - 0.5 : i / (hijos - 1) - 0.5) + (azar() - 0.5) * 26;
        const hijo = ramificar(x + dx, y + alto / 6.2 + (azar() - 0.5) * 14, abertura / 2.15, nivel + 1);
        aristas.push([yo, hijo]);
      }
      return yo;
    };
    ramificar(ancho * 0.36, 16, Math.min(ancho * 0.62, 760), 0);
  }

  function pintar(t) {
    g.clearRect(0, 0, ancho, alto);
    g.lineWidth = 1;
    aristas.forEach(([a, b], i) => {
      const p = nodos[a];
      const q = nodos[b];
      g.strokeStyle = 'rgba(83,224,255,0.16)';
      g.beginPath();
      g.moveTo(p.x, p.y);
      g.lineTo(q.x, q.y);
      g.stroke();
      if (i % 4 === 0) {
        const f = ((t / 2600) + (i * 0.137)) % 1;
        g.fillStyle = 'rgba(83,224,255,0.9)';
        g.fillRect(p.x + (q.x - p.x) * f - 1, p.y + (q.y - p.y) * f - 1, 2.5, 2.5);
      }
    });
    nodos.forEach((n, i) => {
      const senalado = i % 17 === 5;
      g.fillStyle = senalado ? (i % 2 ? 'rgba(255,107,129,0.85)' : 'rgba(255,181,71,0.85)') : 'rgba(152,165,202,0.5)';
      g.fillRect(n.x - 3, n.y - 3, 6, 6);
    });
  }

  function animar(t) {
    if (lienzo.offsetParent !== null && !document.hidden) pintar(t);
    cuadro = requestAnimationFrame(animar);
  }

  const reiniciar = () => {
    cancelAnimationFrame(cuadro);
    if (!lienzo.clientWidth) return;
    sembrar();
    if (sinMovimiento()) pintar(0);
    else cuadro = requestAnimationFrame(animar);
  };
  new ResizeObserver(reiniciar).observe(lienzo);
}
