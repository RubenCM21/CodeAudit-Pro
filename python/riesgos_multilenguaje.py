"""Reglas defensivas, conservadoras y parciales para lenguajes con llaves.

No es parser ni compilador. Se aplican a fuentes con comentarios/literales
mascarados, y cada hallazgo incluye una condición de uso potencial.
"""
from __future__ import annotations
import re
from nucleo import issue, masked_source


def analyze_cross_language(code, lines, language, issues):
    if language not in {'javascript','cpp','csharp'}:
        return
    clean, _ = masked_source(code)
    for n, row in enumerate(clean.splitlines(),1):
        if not row.strip():
            continue
        if language == 'javascript':
            if re.search(r'\b(?:innerHTML|outerHTML)\s*=\s*(?!["\'`]|\s*null\b)(?:[\w$.(])', row):
                issue(issues, lines, 'JS-03','Mala práctica','media',n,
                      'Asignación dinámica a HTML sin sanitización visible',
                      'Si el valor proviene de una fuente no confiable, insertar HTML dinámico puede permitir XSS. No se confirma el flujo de entrada.',
                      'Utilizar textContent cuando sea texto o sanitizar HTML confiablemente antes de insertarlo.','OWASP XSS · análisis por patrón')
            if re.search(r'\b(?:token|otp|secret|nonce|sessionKey|resetCode)\b\s*=\s*Math\.random\s*\(',row,re.I):
                issue(issues,lines,'JS-04','Mala práctica','alta',n,
                      'Aleatoriedad no criptográfica para un dato sensible',
                      'Math.random() no ofrece aleatoriedad criptográfica para tokens o códigos de autenticación.',
                      'Utilizar crypto.getRandomValues() o crypto.randomUUID() según el uso.','CWE-330 · Web Crypto')
        elif language == 'cpp':
            if re.search(r'\bgets\s*\(',row):
                issue(issues,lines,'CPP-02','Mala práctica','crítica',n,
                      'Lectura de búfer sin límite con gets',
                      'gets no recibe longitud máxima y puede sobreescribir memoria; fue retirada de C11.',
                      'Sustituir por std::getline en C++ o fgets con longitud explícita en C.','CWE-120 · entrada sin límites')
            if re.search(r'\bstrcpy\s*\(',row):
                issue(issues,lines,'CPP-03','Error potencial','alta',n,
                      'Copia de cadena sin comprobar el tamaño de destino',
                      'strcpy no recibe el tamaño del búfer. Podría desbordar el destino si la fuente no cabe.',
                      'Preferir std::string o comprobar explícitamente las capacidades de ambos búferes.','CWE-120 · revisión contextual')
        elif language == 'csharp':
            if re.search(r'\b(?:token|otp|secret|nonce|sessionKey|resetCode)\b\s*=\s*new\s+Random\s*\(',row,re.I):
                issue(issues,lines,'CS-01','Mala práctica','alta',n,
                      'Random usado para posible token de autenticación',
                      'System.Random no está diseñado para generar material criptográfico.',
                      'Usar RandomNumberGenerator según la versión de .NET.','CWE-330 · .NET criptografía')
