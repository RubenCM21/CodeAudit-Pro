"""Casos específicos de repetición y recomendaciones de procedencia."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'python'))
from ia import analyze_ai

def test_comment_templates():
    code='''def a(x):
    # Paso 1: calcular suma
    return x+1

def b(x):
    # Paso 1: calcular suma
    return x+2

def c(x):
    # Paso 1: calcular suma
    return x+3
'''
    result=analyze_ai(code,'python')
    assert any(x['senal']=='Comentario repetido en múltiples funciones' for x in result['senales'])
    assert len(result['recomendaciones_generales'])>=3

def test_docstring_templates():
    code='''def a(x):
    """Calculate value.

    Args:
      x: input value
    Returns:
      Value after calculation
    """
    return x+1

def b(x):
    """Calculate value.

    Args:
      x: input value
    Returns:
      Value after calculation
    """
    return x+2

def c(x):
    """Calculate value.

    Args:
      x: input value
    Returns:
      Value after calculation
    """
    return x+3
'''
    result=analyze_ai(code,'python')
    assert any(x['senal']=='Documentación repetida entre funciones' for x in result['senales'])

def test_clean_code_not_accused():
    code='''def calcular_total(precios):
    return sum(precios)
'''
    result=analyze_ai(code,'python')
    assert result['estado']=='no_concluyente'
    assert result['certeza'].lower().find('no existe porcentaje fiable')>=0
    assert result['borrador_calidad']['disponible'] is False

def test_explicit_declaration_preserved():
    code='''# Generated with ChatGPT

def a(x):
    # Paso 1: calcular suma
    return x+1
'''
    result=analyze_ai(code,'python')
    assert result['estado']=='declaracion_de_asistencia_ia'
    assert any(x['senal']=='Declaración explícita' for x in result['senales'])
    assert result['borrador_calidad']['disponible'] is True
    assert '# Generated with ChatGPT' in result['borrador_calidad']['codigo']

if __name__=='__main__':
    for name, fn in globals().copy().items():
        if name.startswith('test_'):
            fn()
    print('4 pruebas de IA correctas')
