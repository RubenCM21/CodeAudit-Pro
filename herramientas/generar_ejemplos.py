"""Escribe datos/ejemplos.json: programas de demostracion propios, uno por situacion."""
from __future__ import annotations

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

EJEMPLOS = [
    ("Java: préstamos de biblioteca", "Prestamos.java", '''import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;

public class Prestamos {
    public static List<String> pendientes = new ArrayList<>();
    private static final String CLAVE = "admin1234";

    public String registrar(String usuario, String libro, int dias) {
        String estado = null;
        try {
            estado = libro.trim().toUpperCase();
            Connection conexion = DriverManager.getConnection("jdbc:mysql://localhost/biblio", "root", CLAVE);
            Statement orden = conexion.createStatement();
            orden.executeUpdate("INSERT INTO prestamo VALUES ('" + usuario + "', '" + libro + "')");
        } catch (Exception e) {
        }
        if (estado.length() == 0) {
            return "sin libro";
        }
        if (usuario == "invitado") return "no permitido";
        usuario.toLowerCase();
        return estado;
    }

    public double multaPromedio(int[] multas) {
        int total = 0;
        for (int i = 0; i <= multas.length; i++) {
            total += multas[i];
        }
        return total / multas.length;
    }
}
'''),
    ("Python: reporte de ventas", "reporte_ventas.py", '''import os
import pickle
import sqlite3
import hashlib


def cargar_ventas(ruta, acumulado=[]):
    archivo = open(ruta, "rb")
    datos = pickle.load(archivo)
    acumulado.extend(datos)
    return acumulado


def buscar_cliente(nombre):
    conexion = sqlite3.connect("ventas.db")
    cursor = conexion.cursor()
    cursor.execute(f"SELECT * FROM clientes WHERE nombre = '{nombre}'")
    return cursor.fetchall()


def promedio(ventas):
    total = 0
    for v in ventas:
        total = total + v
    return total / len(ventas)


def exportar(nombre):
    try:
        os.system("tar -czf respaldo.tgz " + nombre)
    except:
        pass


def firma(clave):
    return hashlib.md5(clave.encode()).hexdigest()


def es_valido(monto):
    if monto is 0:
        return False
    if monto > 0 == True:
        return True
'''),
    ("JavaScript: API de pedidos", "pedidos.js", '''const express = require("express");
const { exec } = require("child_process");
const app = express();
const apiKey = "k9Qx-tienda-prod-2024";

var pedidos = [];

app.get("/saludo", (req, res) => {
  res.send("<h1>Hola " + req.query.nombre + "</h1>");
});

app.get("/factura", (req, res) => {
  exec("generar-pdf " + req.query.id, (err, salida) => {
    res.send(salida);
  });
});

async function totalPedidos(ids) {
  let total = 0;
  ids.forEach(async (id) => {
    const respuesta = await fetch("https://api.tienda.test/pedidos/" + id);
    const pedido = await respuesta.json();
    total += pedido.monto;
  });
  return total;
}

function descuento(cliente) {
  if (cliente.tipo = "vip") {
    return 0.2;
  }
  if (cliente.compras == "0") return 0;
  console.log(cliente);
  return eval(cliente.formula);
}

app.listen(3000);
'''),
    ("C++: manejo de memoria", "sensores.cpp", '''#include <cstring>
#include <cstdio>
#include <iostream>
using namespace std;

class Sensor {
public:
    char *nombre;
    int *lecturas;
    Sensor(const char *n) {
        nombre = new char[16];
        strcpy(nombre, n);
        lecturas = new int[100];
    }
};

int maximo(int *valores, int n) {
    int mayor;
    for (int i = 0; i <= n; i++) {
        if (valores[i] > mayor) mayor = valores[i];
    }
    return mayor;
}

int main() {
    char etiqueta[8];
    gets(etiqueta);
    Sensor *s = new Sensor(etiqueta);
    int *copia = new int[10];
    printf(etiqueta);
    delete copia;
    delete s;
    cout << s->nombre << endl;
    return 0;
}
'''),
    ("C#: reserva de salas", "Reservas.cs", '''using System;
using System.IO;
using System.Collections.Generic;
using System.Threading.Tasks;

public class Reservas
{
    public List<string> salas = new List<string>();

    public async void Guardar(string sala)
    {
        var escritor = new StreamWriter("reservas.txt");
        await escritor.WriteLineAsync(sala);
    }

    public string Buscar(string nombre)
    {
        try
        {
            foreach (var s in salas)
            {
                if (s == nombre) return s;
            }
        }
        catch (Exception ex)
        {
            throw ex;
        }
        return null;
    }

    public int Ocupacion(int reservadas)
    {
        return reservadas * 100 / salas.Count;
    }
}
'''),
    ("TypeScript: carrito de compras", "carrito.ts", '''interface Item {
  nombre: string;
  precio: number;
  cantidad: number;
}

export class Carrito {
  private items: any = [];

  agregar(item: Item) {
    this.items.push(item);
  }

  total(): number {
    let suma = 0;
    for (var i = 0; i <= this.items.length; i++) {
      suma += this.items[i].precio * this.items[i].cantidad;
    }
    return suma;
  }

  buscar(nombre: string): Item {
    return this.items.find((x: Item) => x.nombre == nombre)!;
  }

  async sincronizar(url: string) {
    try {
      fetch(url, { method: "POST", body: JSON.stringify(this.items) });
    } catch (e) {}
  }
}
'''),
    ("Python: con rastros de un asistente", "calculadora_ia.py", '''# ¡Claro! Aquí tienes el código completo para calcular el promedio de notas.

def calcular_promedio(notas):
    """
    Calcula el promedio de una lista de notas.

    Args:
        notas (list): Lista de notas numéricas.

    Returns:
        float: El promedio de las notas.
    """
    # Paso 1: Verificar que la lista no esté vacía
    if not notas:
        return 0
    # Paso 2: Sumar todas las notas
    suma_total = sum(notas)
    # Paso 3: Dividir la suma entre la cantidad de notas
    promedio = suma_total / len(notas)
    # Paso 4: Retornar el resultado
    return promedio


def obtener_estado(promedio):
    """
    Determina el estado del estudiante según su promedio.

    Args:
        promedio (float): Promedio del estudiante.

    Returns:
        str: "Aprobado" o "Desaprobado".
    """
    # Verificar si el promedio es mayor o igual a 10.5
    if promedio >= 10.5:
        return "Aprobado"
    else:
        return "Desaprobado"


# ... (el resto del código permanece igual)

# Ejemplo de uso
if __name__ == "__main__":
    # Definimos una lista de notas de ejemplo
    notas_ejemplo = [14, 11, 17]
    # Imprimimos el resultado
    print(f"Estado: {obtener_estado(calcular_promedio(notas_ejemplo))}")
'''),
    ("Python: código cuidado", "inventario.py", '''"""Control de existencias de un almacén pequeño."""
from dataclasses import dataclass

COLUMNAS = 3


@dataclass(frozen=True)
class Producto:
    codigo: str
    stock: int
    minimo: int


def por_reponer(productos):
    """Productos que quedaron por debajo de su mínimo, el más urgente primero."""
    faltantes = [p for p in productos if p.stock < p.minimo]
    return sorted(faltantes, key=lambda p: p.stock - p.minimo)


def leer(ruta):
    with open(ruta, encoding="utf-8") as archivo:
        for numero, fila in enumerate(archivo, start=1):
            partes = fila.strip().split(",")
            if len(partes) != COLUMNAS:
                raise ValueError(f"fila {numero}: se esperaban {COLUMNAS} columnas")
            yield Producto(partes[0], int(partes[1]), int(partes[2]))
'''),
]


def main() -> None:
    datos = [{"nombre": nombre, "ruta": ruta, "codigo": codigo} for nombre, ruta, codigo in EJEMPLOS]
    destino = RAIZ / "datos" / "ejemplos.json"
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(json.dumps({"ejemplos": datos}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(datos)} ejemplos")


if __name__ == "__main__":
    main()
