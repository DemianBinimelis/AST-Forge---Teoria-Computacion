# app.py
import sys
# sys.setrecursionlimit(2000)

from flask import Flask, render_template, request, redirect, url_for, send_file
import random
import json
import io
import time
import statistics

from derivador_ast import generate_valid_cases, ASTNode
from mutador_ast import mutar_ast_inteligente

app = Flask(__name__)
app.config['JSON_SORT_KEYS'] = False

# ============================================================
# Estrategia Adaptativa (por niveles)
# ============================================================
def choose_strategy_adaptativa(current_depth):
    """
    Estrategia combinada por niveles:
        - niveles 1-2: random
        - niveles 3-5: balanced
        - niveles >5: toward_terminal
    """
    if current_depth <= 2:
        return "random"
    elif current_depth <= 5:
        return "balanced"
    else:
        return "toward_terminal"


# ============================================================
# Mutación simple (fallback)
# ============================================================
def mutate_random(s):
    tokens = s.split()
    if not tokens:
        return s
    choice = random.choice(['remove', 'insert_garbage', 'dup', 'rm_paren'])
    if choice == 'remove' and len(tokens) > 1:
        del tokens[random.randrange(len(tokens))]
    elif choice == 'insert_garbage':
        tokens.insert(random.randrange(len(tokens) + 1), '@@')
    elif choice == 'dup':
        idx = random.randrange(len(tokens))
        tokens.insert(idx, tokens[idx])
    elif choice == 'rm_paren':
        if '(' in tokens:
            tokens.remove('(')
        elif ')' in tokens:
            tokens.remove(')')
    return " ".join(tokens)


# ============================================================
# Casos extremos
# ============================================================
def extreme_from(grammar, start, depth=8, length=80):
    try:
        any_paren = any(
            '(' in " ".join(prod) or ')' in " ".join(prod)
            for prods in grammar.values()
            for prod in prods
        )
    except Exception:
        any_paren = True

    if any_paren:
        inner = "1"
        for _ in range(depth):
            inner = "( " + inner + " )"
        chain = " + ".join(["1"] * min(length // 2, 50))
        return f"{inner} + {chain}"
    else:
        return " + ".join(["1"] * min(length // 2, 200))


# ============================================================
# parse_grammar (soporta ε / eps / epsilon)
# ============================================================
def parse_grammar(text: str):
    """
    Formato:
      NO_TERMINAL -> RHS1 | RHS2
      RHS: tokens separados por espacio.
      'ε', 'eps', 'epsilon' se interpretan como producción vacía.
    """
    grammar = {}
    lines = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip() and not ln.strip().startswith('#')
    ]
    for ln in lines:
        if '->' not in ln:
            continue
        lhs, rhs = ln.split('->', 1)
        lhs = lhs.strip()
        parts = [p.strip() for p in rhs.split('|')]
        prods = []
        for p in parts:
            toks = p.split()
            if len(toks) == 1 and toks[0] in ('ε', 'eps', 'epsilon'):
                prods.append([])
            else:
                toks = [t for t in toks if t not in ('ε', 'eps', 'epsilon')]
                prods.append(toks)
        grammar.setdefault(lhs, []).extend(prods)
    return grammar


# ============================================================
# Traducciones de mutaciones a español
# ============================================================
def traducir_mutaciones(lista):
    """
    Recibe una lista de códigos de mutación internos (en inglés)
    y devuelve una lista de descripciones legibles en español.
    """
    traducciones = {
        "mut_replace_leaf_with_garbage": "Reemplazo de hoja por basura",
        "mut_drop_subtree": "Eliminación de subárbol",
        "mut_swap_children": "Intercambio de hijos",
        "mut_replace_leaf": "Reemplazo de hoja",
        "mut_insert_garbage": "Inserción de basura",
        "fallback_string": "Mutación simplificada",
        "fallback_string_mutation": "Mutación simple por texto",
        "fallback_empty_string": "Resultado vacío por mutación",
        "mut_drop_subtree_sin_efecto": "Eliminación de subárbol (sin efecto)",
        "mut_replace_leaf_sin_efecto": "Reemplazo de hoja (sin efecto)",
        "mut_swap_children_sin_efecto": "Intercambio de hijos (sin efecto)",
    }

    traducidas = []
    for m in lista:
        traducidas.append(traducciones.get(m, m))
    return traducidas


# ============================================================
# Rutas
# ============================================================
@app.route('/', methods=['GET'])
def index():
    # Gramática de ejemplo sin recursión izquierda
    example_grammar = """E -> T E'
E' -> + T E' | ε
T -> F T'
T' -> * F T' | ε
F -> ( E ) | number"""
    return render_template('index.html', example_grammar=example_grammar)


@app.route('/generate', methods=['POST'])
def generate():
    # 1) Gramática desde textarea
    grammar_text = request.form.get('grammar_text', '').strip()

    # 2) Archivo .txt subido tiene prioridad
    file = request.files.get('grammar_file_upload')
    if file and file.filename:
        grammar_text = file.read().decode('utf-8', errors='ignore').strip()

    start_symbol = request.form.get('start_symbol', '').strip() or None

    try:
        n_cases = int(request.form.get('n_cases', 20))
    except Exception:
        n_cases = 20

    try:
        max_depth = int(request.form.get('max_depth', 6))
    except Exception:
        max_depth = 6

    try:
        max_len = int(request.form.get('max_len', 40))
    except Exception:
        max_len = 40

    selected_strategy = request.form.get('strategy', 'balanced')

    include_invalid = request.form.get('include_invalid', 'on') == 'on'
    include_extreme = request.form.get('include_extreme', 'on') == 'on'

    # Parseo de gramática
    grammar = parse_grammar(grammar_text)
    if not grammar:
        return "Gramática inválida o vacía. Revisa el formato.", 400

    if not start_symbol:
        start_symbol = next(iter(grammar.keys()))

    results = []
    idc = 1
    start_time = time.time()

    # ----------------------------
    # Wrapper de estrategia
    # ----------------------------
    def wrapper_strategy(depth):
        if selected_strategy == "adaptativa":
            return choose_strategy_adaptativa(depth)
        else:
            # random, balanced, toward_terminal
            return selected_strategy

    # -------------------------------------------------------
    # 1 — Casos válidos (motor AST)
    # -------------------------------------------------------
    n_valid = max(1, int(n_cases * 0.7))
    try:
        valid_cases = generate_valid_cases(
            grammar,
            start_symbol,
            n=n_valid,
            max_depth=max_depth,
            max_len=max_len,
            strategy=wrapper_strategy,  # en tu derivador puedes usar esto o ignorar depth
            unique=True
        )
    except Exception as e:
        return f"Error motor AST: {e}", 500

    for vc in valid_cases:
        ast = vc['ast']
        m = vc['metrics']
        results.append({
            "id": idc,
            "cadena": vc['cadena'],
            "categoria": "valida",
            "longitud": m.get('longitud_tokens', 0),
            "profundidad_arbol": m.get('profundidad_arbol', 0),
            "operadores": m.get('operadores', {}),
            "ast_text": ast.pretty(),
            "mutaciones_aplicadas": [],  # válidas no tienen mutaciones
        })
        idc += 1

    # -------------------------------------------------------
    # 2 — Casos inválidos (mutaciones inteligentes)
    # -------------------------------------------------------
    if include_invalid:
        n_invalid = max(1, int(n_cases * 0.2))

        for _ in range(n_invalid):
            base = random.choice(valid_cases)
            base_ast = base['ast']

            try:
                mutated_ast, desc = mutar_ast_inteligente(base_ast, max_mutaciones=2)
                s = mutated_ast.to_string()
                ast_text = mutated_ast.pretty()
            except Exception:
                s = mutate_random(base['cadena'])
                ast_text = None
                desc = ["fallback_string_mutation"]

            # 🔵 AQUÍ traducimos las mutaciones a español
            desc_es = traducir_mutaciones(desc)

            results.append({
                "id": idc,
                "cadena": s,
                "categoria": "invalida",
                "longitud": len(s.split()),
                "profundidad_arbol": None,
                "operadores": {},
                "ast_text": ast_text,
                "mutaciones_aplicadas": desc_es,
            })
            idc += 1

    # -------------------------------------------------------
    # 3 — Casos extremos
    # -------------------------------------------------------
    if include_extreme:
        n_extreme = max(1, int(n_cases * 0.1))
        for _ in range(n_extreme):
            s = extreme_from(grammar, start_symbol, depth=max_depth, length=max_len)
            results.append({
                "id": idc,
                "cadena": s,
                "categoria": "extrema",
                "longitud": len(s.split()),
                "profundidad_arbol": None,
                "operadores": {},
                "ast_text": None,
                "mutaciones_aplicadas": [],
            })
            idc += 1

    # -------------------------------------------------------
    # Estadísticas generales y ranking
    # -------------------------------------------------------
    valid_only = [r for r in results if r["categoria"] == "valida"]
    lengths = [r["longitud"] for r in valid_only]
    depths = [r["profundidad_arbol"] for r in valid_only]

    stats = {
        "total": len(results),
        "validos": len(valid_only),
        "invalidos": len([r for r in results if r["categoria"] == "invalida"]),
        "extremos": len([r for r in results if r["categoria"] == "extrema"]),

        "len_min": min(lengths) if lengths else 0,
        "len_max": max(lengths) if lengths else 0,
        "len_avg": round(statistics.mean(lengths), 2) if lengths else 0,

        "depth_min": min(depths) if depths else 0,
        "depth_max": max(depths) if depths else 0,
        "depth_avg": round(statistics.mean(depths), 2) if depths else 0,
    }

    ranking = {}
    if valid_only:
        ranking["mas_largo"] = max(valid_only, key=lambda r: r["longitud"])
        ranking["mas_profundo"] = max(valid_only, key=lambda r: r["profundidad_arbol"])

    total_time = (time.time() - start_time) * 1000

    return render_template(
        'results.html',
        results=results,
        stats=stats,
        ranking=ranking,
        total_time_ms=round(total_time, 2)
    )


@app.route('/export_json')
def export_json():
    # Si quieres, luego podemos implementar exportación real de JSON.
    return "Exportación JSON aún no implementada en esta versión."


if __name__ == '__main__':
    print("🔥 AST-Forge con estrategia adaptativa y mutaciones en español…")
    app.run(debug=True)
