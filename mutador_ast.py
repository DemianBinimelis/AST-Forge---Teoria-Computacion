# mutador_ast.py
"""
Mutaciones inteligentes basadas en AST.

Se apoya en ASTNode (definido en derivador_ast.py) para generar
cadenas inválidas de forma estructurada:

- eliminar subárboles completos,
- cambiar operadores por otros o por basura,
- reordenar hijos de un nodo.

Devuelve:
  - un nuevo AST mutado (no modifica el original),
  - una lista de descripciones de las mutaciones aplicadas.
"""

import random
from typing import List, Tuple
from derivador_ast import ASTNode

OPERADORES_DEFAULT = ['+', '-', '*', '/', '%']
BASURA_TOKENS = ['@@', '###', '???']

# ---------------------------
# Utilidades sobre AST
# ---------------------------
def clonar_ast(node: ASTNode) -> ASTNode:
    """Clona recursivamente un ASTNode."""
    return ASTNode(
        node.symbol,
        [clonar_ast(h) for h in node.children],
        node.is_terminal
    )

def nodos_con_padre(root: ASTNode):
    """
    Genera tuplas (nodo, padre, índice_en_padre).
    Para la raíz, padre es None e índice es -1.
    """
    yield root, None, -1
    for i, h in enumerate(root.children):
        for n, p, idx in nodos_con_padre(h):
            if p is None:
                yield n, root, i
            else:
                yield n, p, idx

def elegir_nodo(root: ASTNode, filtro) -> Tuple[ASTNode, ASTNode, int]:
    """
    Elige aleatoriamente un nodo que cumpla el filtro.
    Retorna (nodo, padre, idx_en_padre).
    Si no hay ninguno, retorna (None, None, -1).
    """
    candidatos = [(n, p, idx) for (n, p, idx) in nodos_con_padre(root) if filtro(n, p, idx)]
    if not candidatos:
        return None, None, -1
    return random.choice(candidatos)

# ---------------------------
# Mutaciones individuales
# ---------------------------
def mut_drop_subtree(root: ASTNode) -> Tuple[ASTNode, List[str]]:
    """
    Elimina un subárbol entero (excepto la raíz).
    Provoca pérdida de paréntesis, operadores u operandos.
    """
    nuevo = clonar_ast(root)
    nodo, padre, idx = elegir_nodo(
        nuevo,
        lambda n, p, i: p is not None  # jamás eliminar la raíz
    )
    if nodo is None:
        return nuevo, ["mut_drop_subtree_sin_efecto"]
    del padre.children[idx]
    return nuevo, ["mut_drop_subtree"]

def mut_replace_leaf_with_garbage(root: ASTNode) -> Tuple[ASTNode, List[str]]:
    """
    Reemplaza una hoja terminal (number, +, etc.) por un token basura (@@, ###...).
    """
    nuevo = clonar_ast(root)
    nodo, padre, idx = elegir_nodo(
        nuevo,
        lambda n, p, i: n.is_leaf() and n.is_terminal
    )
    if nodo is None:
        return nuevo, ["mut_replace_leaf_sin_efecto"]
    nodo.symbol = random.choice(BASURA_TOKENS)
    return nuevo, ["mut_replace_leaf_with_garbage"]

def mut_change_operator(root: ASTNode,
                        operadores: List[str] = None) -> Tuple[ASTNode, List[str]]:
    """
    Cambia un operador por otro, o por basura si no hay operadores.
    """
    if operadores is None:
        operadores = OPERADORES_DEFAULT

    nuevo = clonar_ast(root)
    # hoja cuyo símbolo es un operador conocido
    nodo, padre, idx = elegir_nodo(
        nuevo,
        lambda n, p, i: n.is_leaf() and n.is_terminal and n.symbol in operadores
    )
    if nodo is None:
        # si no hay operadores, reciclamos mutación de basura
        return mut_replace_leaf_with_garbage(root)
    posibles = [op for op in operadores if op != nodo.symbol]
    if not posibles:
        posibles = operadores
    nodo.symbol = random.choice(posibles)
    return nuevo, ["mut_change_operator"]

def mut_swap_children(root: ASTNode) -> Tuple[ASTNode, List[str]]:
    """
    Intercambia dos hijos de un mismo nodo interno (cambia el orden).
    Útil para romper precedencia/orden de evaluación.
    """
    nuevo = clonar_ast(root)
    nodo, padre, idx = elegir_nodo(
        nuevo,
        lambda n, p, i: len(n.children) >= 2
    )
    if nodo is None:
        return nuevo, ["mut_swap_children_sin_efecto"]
    i, j = random.sample(range(len(nodo.children)), 2)
    nodo.children[i], nodo.children[j] = nodo.children[j], nodo.children[i]
    return nuevo, ["mut_swap_children"]

# ---------------------------
# Mutación compuesta (entrada principal)
# ---------------------------
def mutar_ast_inteligente(root: ASTNode,
                          max_mutaciones: int = 2) -> Tuple[ASTNode, List[str]]:
    """
    Aplica entre 1 y max_mutaciones mutaciones al AST original.
    Nunca modifica el AST original (siempre trabaja con una copia).
    """
    mutaciones_posibles = [
        mut_drop_subtree,
        mut_replace_leaf_with_garbage,
        mut_change_operator,
        mut_swap_children
    ]

    nuevo = clonar_ast(root)
    descripciones = []

    num = random.randint(1, max_mutaciones)
    for _ in range(num):
        f = random.choice(mutaciones_posibles)
        nuevo, desc = f(nuevo)
        descripciones.extend(desc)

    # limpieza: si el AST se queda sin hijos, al menos dejamos un token basura
    if not nuevo.children and nuevo.is_leaf() and nuevo.is_terminal and nuevo.symbol == "":
        nuevo.symbol = random.choice(BASURA_TOKENS)

    return nuevo, descripciones

# Ejemplo rápido (para pruebas manuales, no necesario en Flask)
if __name__ == "__main__":
    # Árbol mínimo de prueba: number + number
    n1 = ASTNode("E", [
        ASTNode("number", is_terminal=True),
        ASTNode("+", is_terminal=True),
        ASTNode("number", is_terminal=True)
    ], is_terminal=False)

    print("Original:", n1.to_string())
    m, desc = mutar_ast_inteligente(n1)
    print("Mutado :", m.to_string())
    print("Mutaciones:", desc)
    print("AST original:\n", n1.pretty())
    print("AST mutado:\n", m.pretty())
