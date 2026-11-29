"""Keko Blast: todas las reglas del juego.

Lo usan igual el PC (keko.py) y el APK (MainActivity con Chaquopy).
La interfaz solo llama a `llamar(accion, json)` y pinta lo que recibe.
"""
import datetime
import json
import os
import random
import threading

N = 8                      # tablero de 8x8
PIEDRA = 8                 # color de los obstáculos (1..7 son piezas)
GRACIA = 3                 # colocaciones sin limpiar que aguanta el combo
PUNTOS_LINEA = 100
BONO_TODO_LIMPIO = 3000
NIVELES_TEMPORADA = 30


# ---------------------------------------------------------------- piezas
def _forma(*filas):
    return [[f, c] for f, fila in enumerate(filas) for c, x in enumerate(fila) if x == "X"]


# (color, peso, orientaciones). Cada orientación es una pieza distinta: no se rota.
FAMILIAS = [
    (1, 3, [("X",)]),                                                        # punto
    (2, 5, [("XX",), ("X", "X")]),                                           # línea 2
    (2, 5, [("XXX",), ("X", "X", "X")]),                                     # línea 3
    (3, 4, [("XXXX",), ("X", "X", "X", "X")]),                               # línea 4
    (3, 3, [("XXXXX",), ("X", "X", "X", "X", "X")]),                         # línea 5
    (4, 6, [("XX", "XX")]),                                                  # cuadrado 2x2
    (5, 3, [("XXX", "XXX", "XXX")]),                                         # cuadrado 3x3
    (4, 3, [("XXX", "XXX"), ("XX", "XX", "XX")]),                            # rectángulos
    (6, 6, [("X.", "XX"), (".X", "XX"), ("XX", "X."), ("XX", ".X")]),        # esquina de 3
    (7, 6, [("X.", "X.", "XX"), ("XXX", "X.."), ("XX", ".X", ".X"), ("..X", "XXX")]),  # L
    (2, 6, [(".X", ".X", "XX"), ("X..", "XXX"), ("XX", "X.", "X."), ("XXX", "..X")]),  # J
    (5, 3, [("X..", "X..", "XXX"), ("..X", "..X", "XXX"),
            ("XXX", "X..", "X.."), ("XXX", "..X", "..X")]),                  # L grande
    (1, 6, [("XXX", ".X."), (".X.", "XXX"), ("X.", "XX", "X."), (".X", "XX", ".X")]),  # T
    (6, 4, [(".XX", "XX."), ("X.", "XX", ".X")]),                            # S
    (7, 4, [("XX.", ".XX"), (".X", "XX", "X.")]),                            # Z
    (3, 1, [(".X.", "XXX", ".X.")]),                                         # cruz
]

PIEZAS, PESOS = [], []
for _color, _peso, _orients in FAMILIAS:
    for _o in _orients:
        PIEZAS.append((_color, _forma(*_o)))
        PESOS.append(_peso / len(_orients))


def nueva_pieza(rng, prob_gema=0.0):
    color, celdas = rng.choices(PIEZAS, weights=PESOS)[0]
    gema = rng.randrange(len(celdas)) if rng.random() < prob_gema else -1
    return {"color": color, "celdas": [list(x) for x in celdas], "gema": gema}


def vacio():
    return [[0] * N for _ in range(N)]


def cabe(tablero, celdas, f, c):
    return all(0 <= f + df < N and 0 <= c + dc < N and not tablero[f + df][c + dc]
               for df, dc in celdas)


def hay_hueco(tablero, celdas):
    return any(cabe(tablero, celdas, f, c) for f in range(N) for c in range(N))


# ---------------------------------------------------------------- aventura
TEMAS = [
    {"id": "selva", "nombre": "Selva", "icono": "🌴", "gema": "🍌"},
    {"id": "joyas", "nombre": "Joyas", "icono": "💎", "gema": "💎"},
    {"id": "animales", "nombre": "Animales", "icono": "🐾", "gema": "🐵"},
    {"id": "oceano", "nombre": "Océano", "icono": "🌊", "gema": "🐠"},
    {"id": "espacio", "nombre": "Espacio", "icono": "🚀", "gema": "⭐"},
    {"id": "dulces", "nombre": "Dulces", "icono": "🍭", "gema": "🍬"},
]


def temporada_actual():
    """La campaña se renueva sola cada mes, sin necesidad de conexión."""
    hoy = datetime.date.today()
    return f"{hoy.year}-{hoy.month:02d}"


def definir_nivel(temporada, n):
    """Nivel n (1..30) de una temporada. Siempre sale igual para la misma pareja."""
    anio, mes = map(int, temporada.split("-"))
    tema = TEMAS[(anio * 12 + mes + (n - 1) // 5) % len(TEMAS)]
    rng = random.Random(f"{temporada}/{n}")
    tipo = ("puntos", "gemas", "piedras")[(n - 1) % 3]
    tablero, gemas = vacio(), vacio()

    def sembrar(cuantos, color_de, con_gema=False):
        libres = [(f, c) for f in range(N) for c in range(N) if not tablero[f][c]]
        rng.shuffle(libres)
        for f, c in libres:
            if cuantos == 0:
                break
            # nunca dejamos una fila o columna a menos de 2 huecos de completarse
            if sum(map(bool, tablero[f])) >= N - 2 or sum(bool(r[c]) for r in tablero) >= N - 2:
                continue
            tablero[f][c] = color_de()
            gemas[f][c] = int(con_gema)
            cuantos -= 1

    if tipo == "puntos":
        meta = 600 + 150 * n
        sembrar(min(4 + n // 2, 18), lambda: PIEDRA)
    elif tipo == "gemas":
        meta = min(5 + n // 3, 15)
        sembrar(min(4 + n // 4, 10), lambda: rng.randint(1, 7), con_gema=True)
        sembrar(min(4 + n // 3, 14), lambda: rng.randint(1, 7))
    else:
        sembrar(min(8 + n // 2, 24), lambda: PIEDRA)
        meta = sum(row.count(PIEDRA) for row in tablero)

    return {"n": n, "tipo": tipo, "meta": meta, "tema": tema,
            "tablero": tablero, "gemas": gemas}


# ---------------------------------------------------------------- partida
class Partida:
    def __init__(self, modo="clasico", nivel=0, temporada=None, rng=None):
        self.rng = rng or random.Random()
        self.modo = modo
        self.nivel = nivel
        self.temporada = temporada or temporada_actual()
        self.tablero, self.gemas = vacio(), vacio()
        self.puntos = 0
        self.combo = 0
        self.fallos = 0            # colocaciones seguidas sin limpiar
        self.recogidas = 0
        self.revivido = False
        self.estado = "jugando"    # jugando | perdido | ganado
        self.tipo, self.meta, self.tema = None, 0, None
        if modo == "aventura":
            d = definir_nivel(self.temporada, nivel)
            self.tablero, self.gemas = d["tablero"], d["gemas"]
            self.tipo, self.meta, self.tema = d["tipo"], d["meta"], d["tema"]
        self.bandeja = []
        self.repartir()

    def repartir(self):
        prob = 0.45 if self.tipo == "gemas" else 0.0
        # Evita repartir un trío del que no se pueda colocar ni una pieza.
        for _ in range(20):
            self.bandeja = [nueva_pieza(self.rng, prob) for _ in range(3)]
            if self.queda_jugada():
                break

    def queda_jugada(self):
        return any(p and hay_hueco(self.tablero, p["celdas"]) for p in self.bandeja)

    def piedras(self):
        return sum(row.count(PIEDRA) for row in self.tablero)

    def progreso(self):
        if self.tipo == "puntos":
            return self.puntos
        if self.tipo == "gemas":
            return self.recogidas
        if self.tipo == "piedras":
            return self.meta - self.piedras()
        return 0

    def colocar(self, i, f, c):
        """Coloca la pieza i de la bandeja en (f, c). Devuelve el evento o None."""
        if self.estado != "jugando" or not 0 <= i < len(self.bandeja):
            return None
        pieza = self.bandeja[i]
        if not pieza or not cabe(self.tablero, pieza["celdas"], f, c):
            return None
        for k, (df, dc) in enumerate(pieza["celdas"]):
            self.tablero[f + df][c + dc] = pieza["color"]
            self.gemas[f + df][c + dc] = int(k == pieza["gema"])
        self.bandeja[i] = None
        ganados = len(pieza["celdas"])

        filas = [r for r in range(N) if all(self.tablero[r])]
        cols = [k for k in range(N) if all(self.tablero[r][k] for r in range(N))]
        borrar = {(r, k) for r in filas for k in range(N)} | {(r, k) for k in cols for r in range(N)}
        lineas = len(filas) + len(cols)
        borradas, gemas_ahora = [], 0
        for r, k in sorted(borrar):
            borradas.append([r, k, self.tablero[r][k]])
            gemas_ahora += self.gemas[r][k]
            self.tablero[r][k] = self.gemas[r][k] = 0

        todo_limpio = False
        if lineas:
            self.combo += 1
            self.fallos = 0
            # 1 línea=100, 2=400, 3=1200, 4=3200... y todo multiplicado por el combo
            ganados += PUNTOS_LINEA * lineas * 2 ** (lineas - 1) * self.combo
            todo_limpio = not any(map(any, self.tablero))
            if todo_limpio:
                ganados += BONO_TODO_LIMPIO
        else:
            self.fallos += 1
            if self.fallos > GRACIA:
                self.combo = 0

        self.puntos += ganados
        self.recogidas += gemas_ahora

        if self.modo == "aventura" and self.progreso() >= self.meta:
            self.estado = "ganado"
        else:
            if not any(self.bandeja):
                self.repartir()
            if not self.queda_jugada():
                self.estado = "perdido"

        return {"puntos": ganados, "lineas": lineas, "filas": filas, "cols": cols,
                "borradas": borradas, "combo": self.combo, "gemas": gemas_ahora,
                "todo_limpio": todo_limpio}

    def revivir(self):
        """Vacía la zona de 5x5 más llena (en ella cabe cualquier pieza). Una vez por partida."""
        if self.estado != "perdido" or self.revivido:
            return None
        lado = 5
        zonas = [(f, c) for f in range(N - lado + 1) for c in range(N - lado + 1)]
        f0, c0 = max(zonas, key=lambda z: sum(
            bool(self.tablero[z[0] + a][z[1] + b]) for a in range(lado) for b in range(lado)))
        borradas = []
        for r in range(f0, f0 + lado):
            for k in range(c0, c0 + lado):
                if self.tablero[r][k]:
                    # las piedras eliminadas cuentan; las gemas se pierden
                    borradas.append([r, k, self.tablero[r][k]])
                    self.tablero[r][k] = self.gemas[r][k] = 0
        self.revivido = True
        self.fallos = 0
        self.estado = "jugando"
        if self.modo == "aventura" and self.progreso() >= self.meta:
            self.estado = "ganado"
        return {"borradas": borradas, "revivir": True}

    CAMPOS = ("modo", "nivel", "temporada", "tablero", "gemas", "puntos", "combo", "fallos",
              "recogidas", "revivido", "estado", "tipo", "meta", "tema", "bandeja")

    def a_dict(self):
        d = {k: getattr(self, k) for k in self.CAMPOS}
        d["progreso"] = self.progreso()
        return d

    @classmethod
    def desde_dict(cls, d):
        p = cls()
        for k in cls.CAMPOS:
            setattr(p, k, d[k])
        return p


# ---------------------------------------------------------------- guardado y API
class Juego:
    def __init__(self, ruta=None):
        self.ruta = ruta
        self.datos = {"record": 0, "vida_gratis": 1, "dia_vida": "", "aventura": {},
                      "partidas": {}}
        self.partida = None
        if ruta and os.path.exists(ruta):
            try:
                with open(ruta, encoding="utf-8") as fh:
                    self.datos.update(json.load(fh))
            except (OSError, ValueError):
                pass                      # guardado roto: se empieza de cero

    def guardar(self):
        if not self.ruta:
            return
        tmp = self.ruta + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.datos, fh)
        os.replace(tmp, self.ruta)

    def vida_diaria(self):
        hoy = datetime.date.today().isoformat()
        if self.datos["dia_vida"] != hoy:
            self.datos["dia_vida"] = hoy
            self.datos["vida_gratis"] = 1

    def _anotar(self):
        p = self.partida
        if p.modo == "clasico":
            self.datos["record"] = max(self.datos["record"], p.puntos)
        elif p.estado == "ganado":
            av = self.datos["aventura"]
            av[p.temporada] = max(av.get(p.temporada, 0), p.nivel)
        if p.estado == "ganado" or (p.estado == "perdido" and p.revivido):
            self.datos["partidas"].pop(p.modo, None)
        else:
            self.datos["partidas"][p.modo] = p.a_dict()

    def superados(self):
        return self.datos["aventura"].get(temporada_actual(), 0)

    def nueva(self, modo, nivel=0):
        if modo == "aventura":
            nivel = max(1, min(nivel, self.superados() + 1, NIVELES_TEMPORADA))
        self.partida = Partida(modo, nivel)
        self._anotar()

    def continuar(self, modo):
        d = self.datos["partidas"].get(modo)
        if d and (modo == "clasico" or d["temporada"] == temporada_actual()):
            self.partida = Partida.desde_dict(d)
        else:
            self.nueva(modo, self.superados() + 1)

    def niveles(self):
        t = temporada_actual()
        lista = []
        for n in range(1, NIVELES_TEMPORADA + 1):
            d = definir_nivel(t, n)
            lista.append({k: d[k] for k in ("n", "tipo", "meta", "tema")})
        return {"temporada": t, "superados": self.superados(), "lista": lista}

    def accion(self, nombre, args):
        self.vida_diaria()
        evento = niveles = None
        if nombre == "nueva":
            self.nueva(args["modo"], args.get("nivel", 0))
        elif nombre == "continuar":
            self.continuar(args["modo"])
        elif nombre == "colocar" and self.partida:
            evento = self.partida.colocar(args["i"], args["f"], args["c"])
            if evento:
                self._anotar()
        elif nombre == "revivir" and self.partida:
            gratis = args.get("metodo") == "gratis"
            if not gratis or self.datos["vida_gratis"] > 0:
                evento = self.partida.revivir()
                if evento:
                    if gratis:
                        self.datos["vida_gratis"] -= 1
                    self._anotar()
        elif nombre == "niveles":
            niveles = self.niveles()
        self.guardar()
        return {"record": self.datos["record"], "vida_gratis": self.datos["vida_gratis"],
                "partida": self.partida.a_dict() if self.partida else None,
                "evento": evento, "niveles": niveles}


_juego = None
_cerrojo = threading.Lock()


def iniciar(ruta):
    global _juego
    with _cerrojo:
        if _juego is None:
            _juego = Juego(ruta)


def llamar(nombre, args_json="{}"):
    with _cerrojo:
        return json.dumps(_juego.accion(nombre, json.loads(args_json or "{}")))
