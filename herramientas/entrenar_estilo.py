"""Entrena y mide el clasificador de estilo con GPTSniffer (requiere scikit-learn).

Uso: python herramientas/entrenar_estilo.py <ruta a GPTSniffer/DATASETS/RQ1/C1/CONF>
Etiquetas del dataset: prefijo 0_ = ChatGPT, 1_ = humano. Solo se leen los archivos.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "motor"))

from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import confusion_matrix, roc_auc_score  # noqa: E402
from sklearn.model_selection import StratifiedKFold, cross_val_predict  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from codeaudit.infraestructura.sintaxis import Arbol  # noqa: E402
from codeaudit.negocio.modelo_estilo import MINIMO_LINEAS, PESOS, caracteristicas  # noqa: E402

MAXIMO_LINEAS = 300
ALTO, BAJO = 0.8, 0.2


def huella(codigo: str) -> str:
    return hashlib.sha256(re.sub(r"(?m)^\s*(package|import)\b.*$|\s", "", codigo).encode()).hexdigest()


def cargar(carpeta: Path, excluir: set[str]):
    filas, etiquetas, huellas = [], [], set()
    for ruta in sorted(carpeta.glob("*.java")):
        codigo = ruta.read_text(errors="replace").replace("\r\n", "\n")
        utiles = sum(1 for ln in codigo.split("\n") if ln.strip())
        marca = huella(codigo)
        if not MINIMO_LINEAS <= utiles <= MAXIMO_LINEAS or marca in excluir or marca in huellas:
            continue
        huellas.add(marca)
        filas.append(caracteristicas(Arbol(ruta.name, codigo, "java")))
        etiquetas.append(1 if ruta.name.startswith("0_") else 0)
    return filas, etiquetas, huellas


def informar(titulo: str, reales, puntajes) -> None:
    tn, fp, fn, tp = confusion_matrix(reales, [p >= 0.5 for p in puntajes]).ravel()
    humanos, ia = tn + fp, fn + tp
    print(f"{titulo}: {ia} ChatGPT, {humanos} humanos | exactitud {(tn + tp) / len(reales):.3f} | "
          f"AUC {roc_auc_score(reales, puntajes):.3f}")
    print(f"  umbral 0.5: detecta {tp}/{ia} de ChatGPT; falsa alarma en {fp}/{humanos} humanos")
    altos_ia = sum(p >= ALTO for p, r in zip(puntajes, reales) if r)
    altos_h = sum(p >= ALTO for p, r in zip(puntajes, reales) if not r)
    print(f"  umbral {ALTO}: detecta {altos_ia}/{ia} de ChatGPT; falsa alarma en {altos_h}/{humanos} humanos")


def main() -> None:
    base = Path(sys.argv[1])
    filas, y, vistas = cargar(base / "training_data", set())
    nombres = sorted(filas[0])
    x = [[fila[n] for n in nombres] for fila in filas]
    modelo = make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=5000))
    cruzada = cross_val_predict(modelo, x, y, cv=StratifiedKFold(5, shuffle=True, random_state=0),
                                method="predict_proba")[:, 1]
    informar("Validación cruzada (entrenamiento)", y, cruzada)
    modelo.fit(x, y)
    escalador, regresion = modelo[0], modelo[1]
    PESOS.write_text(json.dumps({
        "origen": "GPTSniffer (Nguyen et al., JSS 2024), conjunto C1 de entrenamiento",
        "maximo_lineas": MAXIMO_LINEAS, "nombres": nombres, "sesgo": float(regresion.intercept_[0]),
        "coeficientes": [float(c) for c in regresion.coef_[0]],
        "medias": [float(m) for m in escalador.mean_], "escalas": [float(s) for s in escalador.scale_],
    }, indent=1), encoding="utf-8")
    prueba, reales, _ = cargar(base / "testing_data", vistas)
    informar("Prueba (no vista)", reales, modelo.predict_proba([[f[n] for n in nombres] for f in prueba])[:, 1])
    pesos = sorted(zip(regresion.coef_[0], nombres), key=lambda p: -abs(p[0]))[:8]
    print("Rasgos con más peso (+ ChatGPT, - humano):", ", ".join(f"{n} {c:+.2f}" for c, n in pesos))


if __name__ == "__main__":
    main()
