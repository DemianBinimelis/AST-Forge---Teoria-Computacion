"""
derivador_ast.py
Motor de derivación con AST para GLC simples (expresiones aritméticas u otras).
Versión mejorada para evitar RecursionError en gramáticas recursivas.
"""

import random
from collections import Counter
from typing import List, Tuple, Dict, Optional, Any

# ---------------------------
# Estructura de nodo AST
# ---------------------------
class ASTNode:
    def __init__(self, symbol: str, children: Optional[List['ASTNode']] = None, is_terminal: bool = False):
        self.symbol = symbol
        self.children = children or []
        self.is_terminal = is_terminal

    def add_child(self, child: 'ASTNode'):
        self.children.append(child)

    def is_leaf(self):
        return len(self.children) == 0

    def depth(self) -> int:
        if self.is_leaf():
            return 1
        return 1 + max(child.depth() for child in self.children)

    def size(self) -> int:
        total = 1
        for c in self.children:
            total += c.size()
        return total

    def to_string(self) -> str:
        leaves = []
        def collect(node: 'ASTNode'):
            if node.is_leaf() and node.is_terminal:
                leaves.append(node.symbol)
            else:
                for ch in node.children:
                    collect(ch)
        collect(self)
        s = " ".join(leaves)
        while "  " in s:
            s = s.replace("  ", " ")
        return s.strip()

    def pretty(self, indent: int = 0) -> str:
        pad = "  " * indent
        t = f"{pad}{self.symbol}{' (T)' if self.is_terminal else ''}\n"
        for c in self.children:
            t += c.pretty(indent + 1)
        return t

    def traverse(self):
        yield self
        for c in self.children:
            yield from c.traverse()

# ---------------------------
# Auxiliares
# ---------------------------
def is_terminal(sym: str, grammar: Dict[str, List[List[str]]]) -> bool:
    return sym not in grammar

# ---------------------------
# Derivación robusta que construye AST
# ---------------------------
def derive_ast(grammar: Dict[str, List[List[str]]],
               start: str,
               max_depth: int = 8,
               max_len: int = 80,
               strategy: str = "random",
               max_repeat_per_symbol: int = 2) -> Tuple[ASTNode, List[str]]:
    """
    Derivador que evita RecursionError:
    - max_repeat_per_symbol: cuántas veces permitimos expandir un mismo no-terminal antes de forzar cortes.
    - si hay producciones vacías ([]) se prefieren cuando estamos en estado de corte.
    - si no hay producciones vacías y la producción contiene recursión directa, sustituimos
      la ocurrencia recursiva por un token terminal placeholder (p.ej. 'E_T') para romper el ciclo.
    """
    if start not in grammar:
        raise ValueError(f"El símbolo de inicio '{start}' no está en la gramática.")

    symbol_depth = Counter()

    def expand_symbol(sym: str, depth: int) -> ASTNode:
        # Si es terminal -> hoja
        if is_terminal(sym, grammar):
            return ASTNode(sym, children=[], is_terminal=True)

        # incrementar contador del símbolo
        symbol_depth[sym] += 1

        prods = grammar.get(sym, [])
        if not prods:
            symbol_depth[sym] -= 1
            return ASTNode(sym, children=[], is_terminal=True)

        # Si alcanzamos límites, preferir epsilon (producción vacía) si existe
        if symbol_depth[sym] > max_repeat_per_symbol or depth > max_depth:
            # buscar producción vacía
            for p in prods:
                if len(p) == 0:
                    chosen_prod = p
                    break
            else:
                # buscar producciones sin el mismo símbolo (evitan recursión directa)
                candidates = []
                for p in prods:
                    if sym not in p:
                        candidates.append((sum(1 for x in p if is_terminal(x, grammar)), p))
                if candidates:
                    # elegir producción con mayor número de terminales
                    candidates.sort(key=lambda t: t[0], reverse=True)
                    chosen_prod = candidates[0][1]
                else:
                    # ninguna producción evita recursión directa; elegimos la que menos recursión introduzca
                    scored = []
                    for p in prods:
                        occurrences = sum(1 for x in p if x == sym)
                        term_count = sum(1 for x in p if is_terminal(x, grammar))
                        scored.append((occurrences, -term_count, p))
                    scored.sort(key=lambda t: (t[0], t[1]))
                    chosen_prod = scored[0][2]
        else:
            # selección normal según estrategia
            if strategy == "random":
                chosen_prod = random.choice(prods)
            elif strategy == "toward_terminal":
                weights = []
                for p in prods:
                    term_count = sum(1 for x in p if is_terminal(x, grammar))
                    weights.append(term_count + 1)
                chosen_prod = random.choices(prods, weights=weights, k=1)[0]
            elif strategy == "balanced":
                weights = []
                for p in prods:
                    nonterm_count = sum(1 for x in p if not is_terminal(x, grammar))
                    weights.append(1.0 / (1 + nonterm_count))
                chosen_prod = random.choices(prods, weights=weights, k=1)[0]
            else:
                chosen_prod = random.choice(prods)

        node = ASTNode(sym, children=[], is_terminal=False)

        for symb in chosen_prod:
            # Si la producción contiene el mismo símbolo recursivo y ya estamos en modo de corte,
            # evitamos expandirlo recursivamente: creamos un placeholder terminal.
            if symb == sym and (symbol_depth[sym] > max_repeat_per_symbol or depth >= max_depth):
                placeholder = f"{sym.lower()}_T"
                node.add_child(ASTNode(placeholder, children=[], is_terminal=True))
            else:
                child = expand_symbol(symb, depth + 1)
                node.add_child(child)

        # decrementar contador y retornar
        symbol_depth[sym] -= 1
        return node

    root = expand_symbol(start, 1)

    # construir lista tokens y podar si excede max_len
    token_list = root.to_string().split()
    if len(token_list) > max_len:
        cut_count = len(token_list) - max_len

        def find_and_prune(node: ASTNode, to_remove: int) -> int:
            removed = 0
            for i in range(len(node.children)-1, -1, -1):
                if removed >= to_remove:
                    break
                child = node.children[i]
                if child.is_leaf() and child.is_terminal:
                    del node.children[i]
                    removed += 1
                else:
                    removed += find_and_prune(child, to_remove - removed)
            return removed

        find_and_prune(root, cut_count)
        token_list = root.to_string().split()
        if len(token_list) > max_len:
            token_list = token_list[:max_len]

    return root, token_list

# ---------------------------
# Métricas
# ---------------------------
def metrics_from_ast(node: ASTNode, operator_set: Optional[set] = None) -> Dict[str, Any]:
    if operator_set is None:
        operator_set = set(['+', '-', '*', '/', '%'])
    depth = node.depth()
    size = node.size()
    leaves = [n for n in node.traverse() if n.is_leaf() and n.is_terminal]
    n_leaves = len(leaves)
    tokens = [n.symbol for n in leaves]
    from collections import Counter as C
    op_counter = C([t for t in tokens if t in operator_set])
    operands = [t for t in tokens if t not in operator_set]
    return {
        "profundidad_arbol": depth,
        "numero_nodos": size,
        "numero_hojas": n_leaves,
        "longitud_tokens": len(tokens),
        "operadores": dict(op_counter),
        "operands_count": len(operands),
        "ratio_operadores_por_hojas": (sum(op_counter.values()) / max(1, n_leaves))
    }

# ---------------------------
# Generador de casos válidos
# ---------------------------
def generate_valid_cases(grammar: Dict[str, List[List[str]]],
                         start: str,
                         n: int = 20,
                         max_depth: int = 8,
                         max_len: int = 80,
                         strategy: str = "random",
                         unique: bool = True) -> List[Dict[str, Any]]:
    results = []
    seen = set()
    attempts = 0
    max_attempts = max(2000, n * 80)

    while len(results) < n and attempts < max_attempts:
        attempts += 1
        try:
            ast_root, tokens = derive_ast(grammar, start, max_depth=max_depth, max_len=max_len, strategy=strategy)
        except RecursionError:
            # último recurso: AST hoja placeholder
            ast_root = ASTNode(f"{start.lower()}_T", children=[], is_terminal=True)
            tokens = [ast_root.symbol]

        # *** FILTRO NUEVO: saltar casos con placeholders *_T ***
        if any(tok.endswith('_T') for tok in tokens):
            continue

        cadena = " ".join(tokens)
        if unique and cadena in seen:
            continue
        seen.add(cadena)
        m = metrics_from_ast(ast_root)
        results.append({
            "id": len(results) + 1,
            "cadena": cadena,
            "ast": ast_root,
            "tokens": tokens,
            "profundidad_arbol": m["profundidad_arbol"],
            "numero_nodos": m["numero_nodos"],
            "operadores": m["operadores"],
            "metrics": m
        })
    return results

# ---------------------------
# Demo si se ejecuta directo
# ---------------------------
if __name__ == "__main__":
    sample_grammar = {
        "E": [["T", "E'"]],
        "E'": [["+", "T", "E'"], []],
        "T": [["F", "T'"]],
        "T'": [["*", "F", "T'"], []],
        "F": [["(", "E", ")"], ["number"]]
    }
    print("Generando 3 casos demostración...")
    cases = generate_valid_cases(sample_grammar, "E", n=3, max_depth=6, max_len=40, strategy="balanced")
    for c in cases:
        print("ID:", c["id"])
        print("Cadena:", c["cadena"])
        print("Profundidad:", c["profundidad_arbol"])
        print("AST:\n", c["ast"].pretty())
        print("-" * 30)
