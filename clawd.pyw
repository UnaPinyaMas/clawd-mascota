"""Clawd, mascota de escritorio: anda por el suelo, trepa por los bordes de la pantalla y por el techo,
se sube a las ventanas, reacciona al ratón y a lo que haces, juega con juguetes, se disfraza…
Clic izquierdo: hablar (o despertarlo). Arrastrar: cogerlo y lanzarlo (se agarra si choca fuerte
contra una pared o el techo). Clic derecho: menú. Icono junto al reloj: ajustes, pausa y salir.

Todo se anima de forma continua a ~60 fps: cada fotograma se calcula una "pose" en coordenadas
locales (Clawd de pie sobre un suelo) y se dibuja girada 0/90/180/270° según la superficie."""
import ctypes
import math
import os
import random
import re
import sys
import time
import tkinter as tk
import traceback
from datetime import date
from pathlib import Path
from tkinter import simpledialog

import sistema as so

SCRIPT = str(Path(__file__).resolve())
RECURSOS = Path(getattr(sys, "_MEIPASS", Path(SCRIPT).parent))       # en el .exe: archivos empaquetados dentro
CARPETA = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(SCRIPT).parent  # donde está el .exe

# ---------- medidas ----------
# Coordenadas locales en "celdas" (1 celda = PX píxeles): el cuerpo ocupa y 0..7, las patas 7..9
# y el suelo (o la pared, o el techo) está en y=9. La ventana es cuadrada para poder girarla.
COLS = 14
PX = 6
S = 28                         # lado de la ventana en celdas
MX, MY = 7, 19                 # dónde cae la celda (0, 0) local dentro de la ventana
SZ = S * PX                    # lado de la ventana en píxeles
M = MX * PX                    # cuánto puede salirse la ventana para que el cuerpo toque las esquinas
FOTOGRAMA_MS = 16              # ~60 fps
FOTOGRAMA = 1 / 60             # duración exacta de un fotograma (s)

ORANGE, SOMBRA, LADO, OSCURO, EYE = "#D97757", "#B9603F", "#C96A49", "#93472B", "#1F1E1D"
LUZ_DE = {ORANGE: "#E99476", SOMBRA: "#CB7454", LADO: "#DA8262", OSCURO: "#A6563A"}      # cara de arriba
SOMBRA_DE = {ORANGE: "#C4684A", SOMBRA: "#A55437", LADO: "#B35D3F", OSCURO: "#7F3D24"}  # borde de abajo
KEY = "#FF00FE"                # color que Windows vuelve transparente
GRIS, GRIS_CLARO, CHISPA, AGUA, ZETA, ARO = "#55524E", "#9A9690", "#FFF3B0", "#7FC8F8", "#F0EEE6", "#E84393"

GRAVEDAD = 2400                # px/s²
VEL_ANDAR = 70                 # px/s
PI = math.pi

# Hacia dónde se mueve en pantalla al andar "hacia delante" (dir=1) en cada superficie.
# Con dir=1 recorre la pantalla: suelo → pared derecha (sube) → techo → pared izquierda (baja) → suelo.
VEC = {"suelo": (1, 0), "pared_der": (0, -1), "techo": (-1, 0), "pared_izq": (0, 1), "ventana": (1, 0)}
PISOS = ("suelo", "ventana")
ANGULO = {"suelo": 0, "ventana": 0, "pared_der": -90, "pared_izq": 90, "techo": 180}
GIRO_SUPERFICIE = 0.2          # segundos que tarda en girarse al pasar de una superficie a otra   # superficies en las que está de pie (el borde de arriba de una ventana cuenta)
ESQUINA = {  # (superficie, extremo al que llega) → (nueva superficie, extremo en el que aparece)
    ("suelo", "max"): ("pared_der", "max"), ("suelo", "min"): ("pared_izq", "max"),
    ("pared_der", "min"): ("techo", "max"), ("pared_der", "max"): ("suelo", "max"),
    ("techo", "min"): ("pared_izq", "min"), ("techo", "max"): ("pared_der", "min"),
    ("pared_izq", "max"): ("suelo", "min"), ("pared_izq", "min"): ("techo", "min"),
}


def girar_punto(sup, u, v):
    """Celda de la ventana (sin girar) → celda en pantalla según la superficie."""
    if sup == "techo":
        return S - u, S - v
    if sup == "pared_izq":
        return S - v, u
    if sup == "pared_der":
        return v, S - u
    return u, v


# Vistas mirando a la derecha (a la izquierda se reflejan).
# cuerpo: rectángulos (x0, y0, x1, y1, color); ojos: columnas; brazos: (rect, color) o None;
# patas: (x, color, desfase), de la más lejana a la más cercana.
VISTAS = {
    "frente": {
        "cuerpo": [(2, 0, 12, 7, ORANGE)],
        "ojos": [3, 10],
        "brazo_a": ((0, 3, 2, 5), ORANGE),
        "brazo_b": ((12, 3, 14, 5), ORANGE),
        "patas": [(3, ORANGE, 0), (5, ORANGE, PI), (8, ORANGE, 0), (10, ORANGE, PI)],
    },
    "espalda": {
        "cuerpo": [(2, 0, 12, 7, ORANGE)],
        "ojos": [],
        "brazo_a": ((0, 3, 2, 5), ORANGE),
        "brazo_b": ((12, 3, 14, 5), ORANGE),
        "patas": [(3, ORANGE, 0), (5, ORANGE, PI), (8, ORANGE, 0), (10, ORANGE, PI)],
    },
    "3/4": {
        "cuerpo": [(2, 0, 4, 7, SOMBRA), (4, 0, 12, 7, ORANGE)],
        "ojos": [5, 10],
        "brazo_a": ((1, 3, 2, 5), SOMBRA),
        "brazo_b": ((12, 3, 14, 5), ORANGE),
        "patas": [(3, SOMBRA, 0), (5, ORANGE, 0), (9, ORANGE, PI), (11, ORANGE, PI)],
    },
    "lado": {  # costado más ancho y con luz propia, franja de la cara, ojo en el borde y brazo-cubo
        "cuerpo": [(3.5, 0, 9.5, 7, LADO), (9.5, 0, 11, 7, ORANGE)],
        "ojos": [9.9],
        "brazo_a": None,
        "brazo_b": ((5.2, 3, 7.8, 5.4), ORANGE),       # el brazo de este lado sale hacia ti: más claro
        "patas": [(4.3, OSCURO, PI), (8.3, OSCURO, 0), (5.1, SOMBRA, 0), (9.1, SOMBRA, PI)],
    },
}
DISFRACES = ["caballero", "pirata", "fiesta"]
NEGRO, BIGOTE, ORO, ROJO = "#1F1E1D", "#3B2A20", "#E0C068", "#C0392B"
MADERA, MADERA_OSC, PUERTA, INTERIOR = "#8B5A3C", "#6E4429", "#9C6846", "#2B1F18"
ROPA = ["#4F9DDE", "#E84393", "#F2C14E", "#6BBF59"]
FRASES_DISFRAZ = {
    "caballero": ["Muy distinguido, ¿no cree usted?", "¿Una tacita de té?", "Mi monóculo y yo le saludamos.",
                  "Caballero Clawd, a su servicio.", "Qué tiempo tan agradable, ¿verdad?", "Hmm, interesante. Muy interesante.",
                  "Este bigote lleva años de cuidados.", "Se me ha empañado el monóculo.", "Permítame que le haga una reverencia.",
                  "En mis tiempos los ordenadores eran de vapor.", "¿Le apetece una partida de ajedrez?",
                  "Un caballero nunca corre. Bueno, casi nunca.", "Mi chistera es más alta que yo."],
    "pirata": ["¡Arrr! ¿Dónde está el tesoro?", "¡Al abordaje!", "Este escritorio ahora es mi barco.",
               "¡Tierra a la vista!", "¡Que alguien me traiga un loro!", "X marca el lugar… ¿dónde está la X?",
               "¡Mil rayos y truenos!", "Los piratas no se lavan los dientes. Es broma, sí.",
               "¡Todos a cubierta!", "Este parche me hace ver la mitad de cosas.", "¡Izad las velas!",
               "Mi tesoro es tu carpeta de descargas.", "¡Hombre al agua! Ah, no, que no hay agua."],
    "fiesta": ["¡Fiesta!", "¿Dónde está la tarta?", "¡Que suene la música!", "¿Quién ha traído los globos?",
               "¡Esto hay que celebrarlo!", "No sé qué celebramos, pero me apunto.", "¡Confeti para todos!",
               "Este gorro me hace sentir importante.", "¡Que no pare la fiesta!", "¿Bailamos?",
               "Hoy es un día especial. Todos lo son.", "¡Sorpresa!"],
}
MANO_ARRIBA = (12, -2.5, 13.4, 3)    # brazo de delante estirado hacia arriba (para el hilo)
Z = [(k, 0) for k in range(5)] + [(3, 1), (2, 2), (1, 3)] + [(k, 4) for k in range(5)]

FRASES = [
    "¡Hola! Soy Clawd.",
    "¿Has bebido agua hoy?",
    "Estira un poco la espalda.",
    "Ese código no se va a escribir solo… ¿o sí?",
    "*clac clac*",
    "Me gusta tu escritorio.",
    "¿Un descanso de 5 minutos?",
    "Guarda el archivo. Por si acaso.",
    "Tengo pinzas, pero no las uso.",
    "¿En qué estamos trabajando?",
    "Pasito a pasito.",
    "Bonito día para compilar.",
]
try:  # más frases en frases.txt: una por línea; las vacías y las que empiezan por # se ignoran
    _frases = CARPETA / "frases.txt" if (CARPETA / "frases.txt").exists() else RECURSOS / "frases.txt"
    FRASES += [l.strip() for l in _frases.read_text(encoding="utf-8").splitlines()
               if l.strip() and not l.startswith("#")]
except OSError:
    pass
FRASES_ALTURA = ["¡Qué vistas desde aquí!", "No mires abajo, no mires abajo…", "Soy un Clawd araña.",
                 "La gravedad es opcional.", "¿Me ves bien desde ahí?", "¡Mira, sin manos! Bueno, con patas.",
                 "Desde aquí arriba se ve todo.", "Tengo un poco de vértigo.", "¡Soy el rey del monitor!",
                 "Esto es escalada de alto nivel.", "¿Quién necesita escaleras?", "Si me caigo, recógeme.",
                 "Las paredes son suelos que se han puesto de pie.", "¡Ventosas activadas!",
                 "Ahora entiendo a las moscas.", "Cuidado, que voy por encima.", "Patas de cangrejo, agarre de araña.",
                 "¡Hola desde las alturas!", "El mundo al revés también mola.", "Que nadie mueva la pantalla."]
ACTIVIDADES = {  # estado: (duración en segundos, frases al empezar)
    "dormir": ((12, 27), ["Me echo una siestecita…", "Cinco minutitos más…", "zzz…", "No me despiertes, ¿vale?",
                          "Voy a soñar con píxeles.", "Siesta de cangrejo, la mejor.", "Me pesan los ojitos…",
                          "Modo suspensión activado.", "Buenas noches… o días… lo que sea.", "Un ratito nada más."]),
    "ejercicio": ((6, 12), ["¡A entrenar!", "¡Uno, dos! ¡Uno, dos!", "Hay que mantenerse en forma.", "¡Sin dolor no hay gloria!",
                            "¡Estos píxeles no se tonifican solos!", "¡Diez más y paro!", "¡Vamos, vamos, vamos!",
                            "¡Muévete conmigo!", "Mañana tendré agujetas.", "¡Cardio de escritorio!"]),
    "portatil": ((12, 27), ["Un momento, que estoy programando.", "Revisando unos pull requests…",
                            "*tecleo furioso*", "Creo que ya sé dónde está el bug.", "Solo un commit más…",
                            "¿Quién ha escrito esto? Ah, fui yo.", "Compilando… compilando…", "Leyendo la documentación. De verdad.",
                            "Ahora sí que funciona. Creo.", "Respondiendo correos importantes.", "Estoy en una reunión.",
                            "Mira qué rápido tecleo."]),
    "hula": ((6, 13), ["¡Mira cómo muevo las caderas!", "¡Hula-hoop time!", "Esto es más difícil de lo que parece.",
                       "¡No se me cae, no se me cae!", "Llevo años practicando.", "¡Vueltas y más vueltas!",
                       "Que alguien cuente cuántas llevo.", "Esto es puro talento.", "¡Me estoy mareando un poquito!"]),
    "palomitas": ((15, 30), ["¡Palomitas! ¿Qué vemos?", "Esto se pone interesante…", "¡No me hagas spoilers!",
                             "¡Uy, qué tensión!", "Este personaje me cae fatal.", "Ya sé quién es el malo.",
                             "Un capítulo más y lo dejo.", "¿Le das al play o qué?", "Estas palomitas están buenísimas.",
                             "¡No! ¡No abras esa puerta!"]),
    "bailar": ((10, 20), ["¡Temazo!", "¡A bailar!", "Esta me la sé.", "¡Que suba el volumen!", "¡Mira qué pasos!",
                          "¡Esta canción es lo más!", "Bailo como nadie me mira.", "¡Arriba esas pinzas!",
                          "¡Ritmo en las patas!", "¡Pon otra igual!"]),
    "abanico": ((6, 10), ["¡Uf, tu PC está echando humo!", "¡Qué calor hace aquí dentro!", "¡Esto parece un horno!",
                          "Los ventiladores no dan abasto.", "¿Qué estás ejecutando? ¡Arde!", "Necesito un poco de aire.",
                          "Voy a derretirme.", "¡Abre una ventana! De las de verdad."]),
    "saludar": ((1.8, 1.8), ["¡Hola, hola!", "¡Eh, hola!", "¡Ey, por aquí!", "¡Hola, guapo!", "¿Qué tal todo?",
                             "¡Saludos desde el escritorio!", "¡Buenas!"]),
    "caricia": ((2.5, 2.5), ["¡Jiji, cosquillas!", "Mmm, qué gustito.", "¡Más, más!", "¡Ahí, ahí, justo ahí!",
                             "Me encantan los mimos.", "Prrr… ah, no, que no soy un gato.", "¡Qué suave!",
                             "Esto es lo mejor del día.", "Sigue, sigue…"]),
    "cafe": ((5, 5), ["¡Un cafecito!", "Café: el combustible del código.", "Sin café no soy persona. Ni cangrejo.",
                      "Este huele de maravilla.", "Cuidado, que quema.", "El tercero de hoy. O el cuarto.",
                      "¿Con leche o solo? Solo, como yo."]),
    "caja": ((7, 11), ["¡Una caja! Tengo que entrar.", "Si quepo, me quedo.", "Las cajas son mi debilidad.",
                       "No estoy aquí. Soy una caja.", "Shhh, me escondo.", "Esta caja es perfecta.",
                       "A ver si me encuentras."]),
    "galleta": ((4.6, 4.6), ["¡Una galleta!", "¿Es para mí?", "¡Lluvia de galletas!", "¡Gracias, gracias!",
                             "Huele a chocolate.", "¿Hay más?", "Mi comida favorita."]),
    "tarta": ((6, 6), ["¡Feliz cumpleaños!", "¡Pide un deseo!", "¡Que cumplas muchos más!", "¡Tarta para todos!"]),
    "bostezo": ((2.2, 2.2), ["*bostezo*", "Qué sueño…", "Uaaaah…", "Necesito una siesta.", "Se me cierran los ojos.",
                             "¿Es tarde ya?"]),
}
SOLO_EN_EL_SUELO = {"palomitas", "bailar", "abanico", "cafe", "caja", "galleta", "tarta"}
POSES_EXTRA = {"palomitas", "bailar", "abanico", "saludar", "caricia", "cafe", "caja", "galleta", "tarta", "bostezo"}
FRASES_TEMPORADA = {
    "navidad": ["¡Jo, jo, jo!", "¿Has escrito ya la carta a los Reyes?", "¡Qué frío hace!", "Huele a turrón.",
                "¿Ya has puesto el árbol?", "¡Que me toque la lotería!", "Este año me he portado bien. Casi.",
                "Quiero un polvorón.", "¿Me vas a regalar algo?", "¡Feliz Navidad, aunque sea pronto!",
                "Las uvas, ¿con o sin pepitas?", "Hace un frío que pela.", "¡Villancico time!",
                "Me he comido un mazapán de más.", "¿Dónde dejo el zapato para los Reyes?"],
    "halloween": ["¡Buuu!", "¿Truco o trato?", "Este gorro me da poderes.", "¿Has visto un fantasma?",
                  "Dame caramelos o te escondo el ratón.", "¡Qué miedito!", "Esta noche salen los bugs.",
                  "Me he disfrazado de mí mismo.", "¡Calabazas por todas partes!", "Uuuuh…"],
    "cumple": ["¡Feliz cumpleaños!", "¿Cuántas velas este año?", "Hoy mandas tú.", "¡Hoy es tu día!",
               "¡Que cumplas muchísimos más!", "¿Dónde está la fiesta?", "Te he guardado un trozo de tarta.",
               "Un año más sabio.", "¡Pide un deseo!", "Hoy no se trabaja. Bueno, un poquito."],
}
FRASES_APP = {
    "codigo": ["¡Programamos juntos!", "Yo reviso, tú escribes.", "¿Compila? ¿Seguro?", "Esa función es muy larga, ¿eh?",
               "Me encanta verte programar.", "¿Has probado a reiniciarlo?", "Recuerda guardar.",
               "Ese nombre de variable es precioso.", "Un test más no hace daño.", "¿Commit o no commit?",
               "Ojo con ese bucle.", "Si funciona, no lo toques."],
    "video": ["¿Qué vemos?", "¡Me traigo palomitas!", "¿Otro capítulo?", "Este vídeo tiene buena pinta.",
              "No me lo cuentes, que lo estoy viendo.", "Subtítulos, por favor.", "¡Dale al like!", "Uno más y a dormir."],
    "musica": ["¡Sube el volumen!", "¡Esta canción me encanta!", "¡Qué buen gusto tienes!", "Esta la tarareo yo también.",
               "¡Que alguien me pare los pies!", "Ponme una de las tuyas.", "Mis patas se mueven solas."],
    "chat": ["¿Con quién hablas?", "Saluda de mi parte.", "No estoy leyendo, lo prometo.", "¡Contesta ya, que te esperan!",
             "Dile que tienes una mascota genial.", "¿Hay cotilleo?", "Pon un emoji de cangrejo."],
    "juegos": ["¿A qué jugamos?", "¡Déjame jugar a mí!", "¡Una partida rápida!", "Yo te animo desde aquí.",
               "¡Tú puedes ganar!", "Ese juego tiene buena pinta.", "¿Me dejas el mando?"],
}
GALLETA, CHIPS, CARTON, CARTON_OSC, CARTON_CLARO = "#C68E4E", "#5B3A1E", "#C8A26B", "#A9834F", "#DDB880"
TAZA, CAFE_C, BLANCO = "#F4F1EA", "#5B3A1E", "#F4F1EA"
NOTAS = ["#F2C14E", "#E84393", "#7FC8F8"]
CORAZON = [(1, 0), (3, 0), (0, 1), (1, 1), (2, 1), (3, 1), (4, 1), (1, 2), (2, 2), (3, 2), (2, 3)]
NOMBRES_AJUSTES = {"textos": "Frases", "raton": "Reacciones al ratón", "reaccionar_apps": "Reaccionar a lo que haces",
                   "ventanas": "Subirse a las ventanas", "esconder_pantalla_completa": "Esconderse con pantalla completa",
                   "disfraces": "Disfrazarse solo (y gorros de temporada)"}
MULT_ACTIVIDAD = {"tranquilo": 0.45, "normal": 1.0, "hiperactivo": 2.2}


def lerp(a, b, k):
    return a + (b - a) * k


def lerp_rect(r1, r2, k):
    return tuple(lerp(a, b, k) for a, b in zip(r1, r2))


def mover_rect(r, dx=0.0, dy=0.0):
    return (r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy)


def onda(t, hz, desfase=0.0):
    return math.sin(2 * PI * hz * t + desfase)


def frase_por_hora():
    h = time.localtime().tm_hour
    if h < 6:
        return random.choice(["¿Qué haces despierto a estas horas?", "Es muy tarde… o muy pronto.",
                              "Los búhos y nosotros, despiertos.", "Deberías estar durmiendo, ¿eh?"])
    if h < 13:
        return random.choice(["¡Buenos días!", "¡Arriba, que el día empieza!", "¿Ya has desayunado?",
                              "¡Buenos días, solecito!", "Hoy va a ser un gran día.", "¡A por la mañana!"])
    if h < 21:
        return random.choice(["¡Buenas tardes!", "¿Qué tal la tarde?", "¿Ya has comido?",
                              "¡Hola! La tarde es nuestra.", "Buena hora para un café."])
    return random.choice(["Se está haciendo tarde…", "¡Buenas noches!", "¿Trasnochamos hoy?",
                          "No te acuestes muy tarde.", "La noche es joven. Tú también."])


def ventana_transparente(root, w, h):
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.attributes("-transparentcolor", KEY)
    canvas = tk.Canvas(win, width=w, height=h, bg=KEY, highlightthickness=0)
    canvas.pack()
    return win, canvas


class ObjetoQueCae:
    """Portátil o aro que se le escapa a Clawd en una pared o el techo: cae, rebota y desaparece."""

    def __init__(self, app, tipo, cx, cy):
        self.app = app
        cw, ch = (11, 8) if tipo == "portatil" else (19, 5)
        self.w, self.h = cw * PX, ch * PX
        self.win, c = ventana_transparente(app.root, self.w, self.h)

        def celda(x0, y0, x1, y1, color):
            c.create_rectangle(round(x0 * PX), round(y0 * PX), round(x1 * PX), round(y1 * PX), fill=color, width=0)

        if tipo == "portatil":
            celda(1, 7.5, 8, 8, GRIS_CLARO)
            for i in range(10):
                x, y = 7.5 + (i // 2) * 0.5, 7 - i * 0.5
                celda(x, y, x + 0.5, y + 0.5, GRIS_CLARO)
                celda(x + 0.5, y, x + 1, y + 0.5, GRIS)
        else:
            for j in range(110):
                a = 2 * PI * j / 110
                x, y = 9.5 + 8.6 * math.cos(a), 2.5 + 1.6 * math.sin(a)
                celda(x - 0.25, y - 0.25, x + 0.25, y + 0.25, ARO)
        self.x, self.y = cx - self.w / 2, cy - self.h / 2
        self.vx, self.vy = random.uniform(-80, 80), 0.0
        self.en_reposo = None
        self.ultimo = time.perf_counter()
        self.paso()

    def paso(self):
        ahora = time.perf_counter()
        dt = min(ahora - self.ultimo, 0.05)
        self.ultimo = ahora
        if self.en_reposo is None:
            self.vy += GRAVEDAD * dt
            self.x += self.vx * dt
            self.y += self.vy * dt
            suelo = self.app.bottom - self.h
            if self.y >= suelo:
                self.y = suelo
                if self.vy > 300:
                    self.vy, self.vx = -self.vy * 0.35, self.vx * 0.6
                else:
                    self.en_reposo = ahora
        elif ahora - self.en_reposo > 5:          # Clawd lo recoge
            self.win.destroy()
            return
        self.win.geometry(f"{self.w}x{self.h}+{int(self.x)}+{int(self.y)}")
        self.win.after(FOTOGRAMA_MS, self.paso)


class Hilo:
    """Capa transparente del tamaño de la pantalla donde se dibuja la telaraña."""

    def __init__(self, app):
        self.app = app
        w, h = app.right - app.left, app.bottom - app.top
        self.win, self.c = ventana_transparente(app.root, w, h)
        self.win.geometry(f"{w}x{h}+{app.left}+{app.top}")
        self.sombra = self.c.create_line(0, 0, 0, 0, fill="#3A3836", width=4)
        self.linea = self.c.create_line(0, 0, 0, 0, fill="#EDEBE6", width=2)
        self.win.withdraw()
        self.visible = False

    def mostrar(self, linea):
        if linea is None:
            if self.visible:
                self.win.withdraw()
                self.visible = False
            return
        x0, y0, x1, y1 = linea
        l, t = self.app.left, self.app.top
        for item in (self.sombra, self.linea):
            self.c.coords(item, x0 - l, y0 - t, x1 - l, y1 - t)
        if not self.visible:
            self.win.deiconify()
            self.app.root.lift()                 # Clawd por encima del hilo
            self.visible = True


class Pelota:
    """Pelota de playa: cae, rebota y rueda. La puedes coger y lanzar, y Clawd juega con ella."""
    R = 13                                    # radio en píxeles

    def __init__(self, app, x, y):
        self.app = app
        self.lado = self.R * 2 + 2
        self.win, self.c = ventana_transparente(app.root, self.lado, self.lado)
        self.c.configure(cursor="hand2")
        self.x, self.y = x - self.lado / 2, y - self.lado / 2
        self.vx, self.vy = random.uniform(-150, 150), 0.0
        self.giro = 0.0
        self.arrastre = None
        self.historial = []
        self.ultimo_toque = self.ultimo = time.perf_counter()
        self.vivo, self.visible = True, True
        self.c.bind("<ButtonPress-1>", self.coger)
        self.c.bind("<B1-Motion>", self.mover)
        self.c.bind("<ButtonRelease-1>", self.soltar)
        self.paso()

    def centro(self):
        return self.x + self.lado / 2, self.y + self.lado / 2

    def dibujar(self):
        c, R = self.c, self.R
        c.delete("all")
        colores = [ROJO, BLANCO, "#4F9DDE", "#F2C14E"]
        for fy in range(-R, R, 2):
            for fx in range(-R, R, 2):
                if (fx + 1) ** 2 + (fy + 1) ** 2 <= R * R:     # gajos que giran con la pelota
                    banda = int((fx + R + self.giro * R) // (R / 2)) % 4
                    c.create_rectangle(fx + R + 1, fy + R + 1, fx + R + 3, fy + R + 3, fill=colores[banda], width=0)
        c.create_rectangle(R - 6, R - 7, R - 3, R - 4, fill="#FFFFFF", width=0)  # brillo

    def paso(self):
        if not self.vivo:
            return
        ahora = time.perf_counter()
        dt = min(ahora - self.ultimo, 0.05)
        self.ultimo = ahora
        a = self.app
        if self.arrastre is None:
            self.vy += GRAVEDAD * dt
            self.x += self.vx * dt
            self.y += self.vy * dt
            suelo = a.bottom - self.lado
            if self.y >= suelo:
                self.y = suelo
                self.vy = -self.vy * 0.62 if self.vy > 150 else 0.0
                self.vx *= math.exp(-1.3 * dt)            # rozamiento al rodar
            if self.x < a.left or self.x > a.right - self.lado:
                self.x = max(a.left, min(self.x, a.right - self.lado))
                self.vx = -self.vx * 0.7
            if self.y < a.top:
                self.y, self.vy = float(a.top), abs(self.vy) * 0.5
            self.giro += self.vx * dt / self.R
        if ahora - self.ultimo_toque > 120:               # nadie juega con ella: se guarda sola
            self.guardar()
            return
        if a.visible != self.visible:
            self.visible = a.visible
            self.win.deiconify() if a.visible else self.win.withdraw()
        if self.visible:
            self.dibujar()
            self.win.geometry(f"{self.lado}x{self.lado}+{int(self.x)}+{int(self.y)}")
        self.win.after(FOTOGRAMA_MS, self.paso)

    def patada(self, vx, vy):
        self.vx, self.vy = vx, vy
        self.ultimo_toque = time.perf_counter()

    def coger(self, e):
        self.arrastre = (e.x_root - self.x, e.y_root - self.y)
        self.historial = [(time.perf_counter(), self.x, self.y)]
        self.ultimo_toque = time.perf_counter()

    def mover(self, e):
        if self.arrastre:
            self.x, self.y = e.x_root - self.arrastre[0], e.y_root - self.arrastre[1]
            self.historial = (self.historial + [(time.perf_counter(), self.x, self.y)])[-6:]

    def soltar(self, e):
        (t0, xa, ya), (t1, xb, yb) = self.historial[0], self.historial[-1]
        self.arrastre = None
        if t1 - t0 > 0.005:
            self.vx = max(-2200.0, min(2200.0, (xb - xa) / (t1 - t0)))
            self.vy = max(-2200.0, min(2200.0, (yb - ya) / (t1 - t0)))
        self.ultimo_toque = time.perf_counter()
        self.app.pelota_lanzada()

    def guardar(self):
        self.vivo = False
        self.win.destroy()
        if self.app.pelota is self:
            self.app.pelota = None


class Clawd:
    def __init__(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", KEY)
        self.left, self.top, self.right, self.bottom = so.area_de_trabajo()
        # Una sola capa transparente fija del tamaño de la pantalla: Clawd se dibuja dentro y la ventana no se
        # mueve nunca. Mover la ventana y redibujarla son dos pasos que Windows no hace a la vez: daba tirones.
        ancho, alto = self.right - self.left, self.bottom - self.top
        self.canvas = tk.Canvas(self.root, width=ancho, height=alto, bg=KEY, highlightthickness=0, cursor="hand2")
        self.canvas.pack()
        self.root.geometry(f"{ancho}x{alto}+{self.left}+{self.top}")
        self.x = float(random.randint(self.left, self.right - SZ))
        self.y = float(self.top - MY * PX)         # empieza arriba y cae
        self.vx = self.vy = 0.0
        self.dir = random.choice((-1, 1))
        self.reiniciar_animacion()

        self.bocadillo = tk.Toplevel(self.root)
        self.bocadillo.overrideredirect(True)
        self.bocadillo.attributes("-topmost", True)
        self.texto = tk.Label(self.bocadillo, bg="white", fg="#1F1E1D", font=("Segoe UI", 10),
                              padx=8, pady=4, relief="solid", bd=1, wraplength=220, justify="left")
        self.texto.pack()
        self.bocadillo.withdraw()
        self.ocultar_id = None

        self.cfg = so.cargar_config()
        if not self.cfg["arranque_configurado"]:             # la primera vez: que arranque con Windows
            try:
                so.poner_arranque(True, SCRIPT)
            except OSError:
                pass
            self.cfg["arranque_configurado"] = True
            so.guardar_config(self.cfg)
        self.construir_menus()

        self.canvas.bind("<ButtonPress-1>", self.coger)
        self.canvas.bind("<B1-Motion>", self.mover)
        self.canvas.bind("<ButtonRelease-1>", self.soltar)
        self.canvas.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))

        self.hilo = Hilo(self)
        self.cerrado = False
        self.root.report_callback_exception = self.registrar_error
        self.medidor_cpu = so.MedidorCPU()
        self.t_sondeo_ventanas = self.t_sondeo_pc = 0.0
        self.plataformas_frescas = False   # la lista de ventanas se ha leído en este fotograma
        try:
            self.bandeja = so.Bandeja(RECURSOS / "clawd.ico", "Clawd")
        except OSError:
            self.bandeja = None
        self.root.after(1500, self.saludo_inicial)
        self.programar_charla()
        self.ultimo = time.perf_counter()
        self.bucle()

    def reiniciar_animacion(self):
        """Estado de la animación (también lo usa el script de vista previa)."""
        self.estado, self.t_estado, self.te = "andar", 0.0, 0.0
        self.superficie = None                    # None = en el aire
        self.vista, self.mira = "3/4", self.dir   # mira: 1 derecha, -1 izquierda (en coordenadas locales)
        self.t = 0.0
        self.giro = 0.0               # segundos que quedan del giro
        self.cambio_vista = 0.0       # pequeño encogimiento al mirar a otro lado o doblar una esquina
        self.preparar_salto = 0.0     # agacharse antes de saltar
        self.aplastar = 0.0           # aplastamiento al aterrizar (0..1)
        self.botecito = 0.0           # saltito al hablar
        self.fase_paso = 0.0
        self.fase_teclas = 0.0
        self.parpadeo = 0.0
        self.ojo = [0.0, 0.0]
        self.ojo_obj = [0.0, 0.0]
        self.arrastre = None
        self.historial = []
        self.dormido_cayendo = False
        self.cuerda = None            # columpio: ancla, longitud, ángulo y velocidad angular
        self.linea = None             # hilo a dibujar en pantalla (x0, y0, x1, y1)
        self.colgado = 0.0            # px que ha bajado colgado del techo
        self.fase_colgar = None
        self.disfraz = None           # "caballero", "pirata", "fiesta" o None
        self.t_disfraz = 0.0          # segundos que le quedan con el disfraz puesto
        self.armario = None           # animación del armario en curso
        self.cfg = getattr(self, "cfg", None) or dict(so.POR_DEFECTO)
        self.visible = True
        self.plataforma = None        # (hwnd, x0, x1, y, izquierda) de la ventana en la que está de pie
        self.plataformas = []
        self.salto_v = None           # velocidad del próximo salto (si va a una ventana o a por el ratón)
        self.raton = self.raton_antes = None
        self.vel_raton = 0.0
        self.mirar_raton = 0.0        # segundos que le quedan siguiendo el ratón con los ojos
        self.espera_raton = 0.0       # no vuelve a fijarse en el ratón hasta que pase este tiempo
        self.caricia_acum = 0.0
        self.espera_susto = 0.0
        self.pausado = False
        self.ausente = False
        self.inactivo = 0.0
        self.app_cat, self.app_cat_t, self.app_cat_visto = None, 0.0, True
        self.app_reaccion = {}        # categoría de app → hasta cuándo no vuelve a reaccionar
        self.cpu, self.espera_cpu = 0.0, 0.0
        self.pantalla_completa = False
        self.cafeina = 0.0
        self.t_total = 0.0
        self.bu_dicho = False
        self.pelota = None
        self.cumple_hecho = False
        self.encadenar = 0            # telarañas que aún lanzará en el aire antes de caer
        self.espera_armario = random.uniform(300, 600)   # el primer disfraz, no antes de 5-10 min
        self.sin_sombrero = False     # se ha quitado el gorro de temporada
        self.rot_ini, self.rot_t = 0.0, 0.0      # giro suave pendiente al cambiar de superficie (grados, s)
        self.inclinacion, self.vel_incl = 0.0, 0.0   # balanceo tipo péndulo (grados, grados/s)
        self.vel_arrastre = 0.0       # velocidad horizontal del ratón mientras lo llevas
        self.choque_lado = 0.0        # aplastamiento al rebotar contra un lado (0..1)
        self.desliz = [0.0, 0.0]      # px que la ventana aún tiene que recorrer tras recolocarse (se desliza, no salta)
        self.suave_cuerpo = None      # estiramiento y desplazamiento del cuerpo ya suavizados
        self.suave_partes = None      # brazos, patas y ojos ya suavizados
        self.dt_ultimo = 1.0

    # ---------- posición ----------
    def limites(self):
        """Rango de la ventana (x mín, x máx, y mín, y máx) para que el cuerpo llegue justo a las esquinas."""
        if self.superficie == "ventana" and self.plataforma:
            _, x0, x1, _, _ = self.plataforma
            c = (7 + MX) * PX                          # del borde de la ventana de Clawd al centro del cuerpo
            return x0 + 10 - c, x1 - 10 - c, self.top - M, self.bottom - SZ + M
        return self.left - M, self.right - SZ + M, self.top - M, self.bottom - SZ + M

    def pegar(self):
        """Pega la ventana a su superficie (fija la coordenada perpendicular)."""
        s = self.superficie
        if s == "suelo":
            self.y = float(self.bottom - SZ)
        elif s == "techo":
            self.y = float(self.top) + self.colgado
        elif s == "pared_izq":
            self.x = float(self.left)
        elif s == "pared_der":
            self.x = float(self.right - SZ)
        elif s == "ventana" and self.plataforma:
            self.y = float(self.plataforma[3] - SZ)

    def girar_suave(self, antes, despues):
        """El dibujo pasa de una orientación a otra en GIRO_SUPERFICIE segundos en vez de saltar."""
        d = (ANGULO.get(antes or "suelo", 0) - ANGULO.get(despues or "suelo", 0) + 180) % 360 - 180
        if d:
            self.rot_ini, self.rot_t = float(d), GIRO_SUPERFICIE

    def poner_en(self, superficie, extremo=None):
        self.encadenar = 0
        antes = self.centro_en_pantalla()
        self.girar_suave(self.superficie, superficie)
        self.superficie = superficie
        self.vx = self.vy = 0.0
        self.pegar()
        ahora = self.centro_en_pantalla()
        xmin, xmax, ymin, ymax = self.limites()
        if superficie in ("suelo", "techo", "ventana"):
            x = self.x + antes[0] - ahora[0]          # el cuerpo sigue donde estaba
            self.x = (xmax if extremo == "max" else xmin) if extremo else max(xmin, min(x, xmax))
        else:
            y = self.y + antes[1] - ahora[1]
            self.y = (ymax if extremo == "max" else ymin) if extremo else max(ymin, min(y, ymax))
        despues = self.centro_en_pantalla()
        self.desliz[0] += antes[0] - despues[0]          # lo que se haya movido el cuerpo, que lo recorra poco a poco
        self.desliz[1] += antes[1] - despues[1]

    def recolocar_de_pie(self):
        """Pasa a dibujarse de pie (en el aire) sin que el cuerpo salte de sitio."""
        cx, cy = self.centro_en_pantalla()
        self.girar_suave(self.superficie, None)
        self.superficie, self.plataforma = None, None
        self.colgado, self.fase_colgar = 0.0, None
        self.x, self.y = cx - (7 + MX) * PX, cy - (3.5 + MY) * PX

    def centro_en_pantalla(self, lx=7.0, ly=3.5):
        if self.mira < 0:
            lx = COLS - lx
        u, v = girar_punto(self.superficie or "suelo", lx + MX, ly + MY)
        return self.x + u * PX, self.y + v * PX

    # ---------- pose ----------
    def pose(self):
        """Calcula cómo se ve Clawd en este instante (en coordenadas locales)."""
        t, te, e = self.t, self.te, self.estado
        en_pared = self.superficie not in (None, *PISOS)
        p = dict(vista=self.vista, mira=self.mira, bx=0.0, by=0.0, sx=1.0, sy=1.0,
                 ojo=list(self.ojo), ojo_h=2.0, ojo_w=1.0, lift=[0.0] * 4, abrir=[0.0] * 4, slide=[0.0] * 4,
                 detras=[], delante=[], respirar=True)
        if self.parpadeo > 0:
            p["ojo_h"] = max(0.3, 2 * abs(2 * self.parpadeo / 0.16 - 1))

        if self.arrastre and self.arrastre["suelto"]:             # colgando: brazos y patas cuelgan y se mecen
            p["vista"] = self.vista if self.vista in ("3/4", "frente", "lado") else "3/4"
            s = min(abs(self.vel_arrastre) / 1500, 1.0) * 0.12
            p["sy"], p["sx"] = 1.08 + s, 0.94 - s * 0.5
            p["lift"] = [0.15 + 0.15 * onda(t, 1.6, i * 1.7) for i in range(4)]
            self.brazos(p, 0.9 + 0.35 * onda(t, 1.4), 0.9 + 0.35 * onda(t, 1.4, 2))
            p["ojo_h"], p["ojo"] = 2.0, [0.0, 0.2]
        elif e == "telarana":                                     # brazo estirado hacia el hilo
            p["vista"], p["mira"] = "3/4", self.dir
            cu = self.cuerda
            if cu and cu["fase"] in ("columpio", "subir"):        # patas y cuerpo se quedan atrás
                w = cu.get("w", 0.0)
                k = min(1.0, abs(w) / 1.5)
                p["sy"], p["sx"] = 1 + 0.1 * k, 1 - 0.07 * k
                p["lift"] = [0.7] * 4
                p["slide"] = [-0.7 * k * (1 if w * self.dir > 0 else -1)] * 4
                self.brazos(p, -0.6, 0)
                p["ojo"] = [0.3, -0.2]
            else:
                p["by"] = -0.3 * min(1.0, cu["k"] * 2) if cu else 0.0
                p["ojo"] = [0.3, -0.5]                            # mira hacia arriba, al techo
            p["brazo_b"] = (MANO_ARRIBA, ORANGE)
        elif e == "armario":
            self.pose_armario(p)
        elif e == "colgando":                                     # boca abajo colgado de un hilo
            p["vista"] = "frente"
            p["bx"] = 0.5 * onda(t, 0.6)
            self.brazos(p, -1.3 + 0.25 * onda(t, 0.6, 1), -1.3 + 0.25 * onda(t, 0.6, 2.2))
            p["abrir"] = [-0.5, -0.5, -0.5, -0.5]
            p["lift"] = [0.3, 0.0, 0.0, 0.3]
            p["ojo"][1] -= 0.3
        elif self.superficie is None or self.preparar_salto > 0:  # en el aire
            s = min(abs(self.vy) / 1000, 1) * 0.18
            p["sy"], p["sx"] = 1 + s, 1 - s * 0.7
            p["lift"] = [0.5 * (s / 0.18)] * 4
            self.brazos(p, -1.2 * s / 0.18, -1.2 * s / 0.18)
            if self.dormido_cayendo:
                p["vista"], p["ojo_h"], p["ojo_w"] = "frente", 0.35, 1.8
            elif self.superficie is None:
                p["ojo_h"] = 2.0
        elif e == "andar" and self.giro > 0:                      # se gira: 3/4 → frente → 3/4
            k = 1 - self.giro / 0.4
            p["vista"] = "3/4" if k < 1 / 3 or k > 2 / 3 else "frente"
            p["mira"] = -self.dir if k < 1 / 3 else self.dir
            p["by"] = -0.7 * math.sin(PI * k)
            p["sx"] = 1 - 0.25 * math.sin(PI * k)
            p["lift"] = [0.5 * math.sin(PI * k)] * 4
        elif e in ("andar", "huir", "perseguir", "jugar"):       # se desliza moviendo las patas como un cangrejo
            f = self.fase_paso
            patas = VISTAS[p["vista"]]["patas"]
            p["slide"] = [0.45 * math.sin(f + ph) for _, _, ph in patas]          # empuja hacia atrás…
            p["lift"] = [max(0.0, math.cos(f + ph)) * 0.3 for _, _, ph in patas]   # …y la levanta al volver
            p["by"] = -0.12 * abs(math.sin(f))
            p["bx"] = 0.12 * math.sin(2 * f)
            self.brazos(p, math.sin(f) * 0.25, -math.sin(f) * 0.25)
            p["ojo"][0] += 0.2
            if e == "huir":                                       # ojos como platos y brazos arriba
                p["ojo_h"], p["ojo"] = 2.6, [0.3, -0.2]
                self.brazos(p, -1.6 + 0.4 * onda(t, 6), -1.6 + 0.4 * onda(t, 6, 1))
            elif e != "andar":
                p["ojo"] = [0.35, 0.0]
        elif e == "soltarse":                                     # tiembla antes de soltarse
            p["bx"] = 0.15 * onda(t, 9)
            p["ojo"], p["ojo_h"] = [0.0, 0.4], 2.0
            self.brazos(p, -0.5 + 0.3 * onda(t, 7), -0.5 + 0.3 * onda(t, 7, 1))
        elif e == "dormir":
            p["vista"] = "frente"
            r = onda(t, 0.3)
            p["by"] = 1.6 + 0.12 * r
            p["sy"], p["sx"] = 1 + 0.05 * r, 1 - 0.03 * r
            p["ojo_h"], p["ojo_w"], p["ojo"] = 0.35, 1.8, [0.0, 0.3]
            self.brazos(p, 1.2, 1.2)
            p["respirar"] = False
            for k in range(3):                                    # Z que suben, crecen y se mecen
                f = (t * 0.35 + k / 3) % 1
                zx, zy, s = 12 + f * 3 + 0.4 * onda(t, 0.4, k * 2), 1 - f * 6.5, 0.22 + 0.22 * f
                p["delante"] += [(zx + cx * s, zy + cy * s, zx + (cx + 1) * s, zy + (cy + 1) * s, ZETA)
                                 for cx, cy in Z]
        elif e == "ejercicio" and en_pared:                       # flexiones agarrado a la pared/techo
            k = (1 - math.cos(2 * PI * te / 1.1)) / 2             # 0 arriba, 1 pegado a la superficie
            p["vista"] = "frente"
            p["by"] = k * 1.5
            p["brazo_a"] = p["brazo_b"] = None
            hombro = 7 + (4 - 7) * p["sy"] + p["by"]
            p["delante"] += [(0.4, hombro, 1.9, 9, ORANGE), (12.1, hombro, 13.6, 9, ORANGE)]
            p["ojo_h"] = 2 - 1.4 * k
            self.sudor(p, te)
        elif e == "ejercicio":                                    # saltos de tijera
            k = (1 - math.cos(2 * PI * te / 0.9)) / 2             # 0 abajo, 1 arriba
            p["vista"] = "frente"
            p["by"] = -k * 1.1
            p["lift"] = [k * 1.1] * 4
            p["abrir"] = [k * 0.9] * 4
            if k < 0.2:
                a = (0.2 - k) / 0.2
                p["sy"], p["sx"] = 1 - 0.14 * a, 1 + 0.12 * a
            v = VISTAS["frente"]
            p["brazo_a"] = (lerp_rect(v["brazo_a"][0], (1, -2.5, 2.6, 3), k), ORANGE)
            p["brazo_b"] = (lerp_rect(v["brazo_b"][0], (11.4, -2.5, 13, 3), k), ORANGE)
            p["ojo_h"] = 2 - 1.4 * max(0.0, k - 0.6) / 0.4        # entorna los ojos del esfuerzo
            self.sudor(p, te)
        elif e == "portatil":
            self.pose_portatil(p)
        elif e == "hula":
            self.pose_hula(p)
        elif e in POSES_EXTRA:
            getattr(self, "pose_" + e)(p)
        # pausa: solo respira y mira alrededor

        if p["respirar"]:
            r = onda(t, 0.5)
            p["sy"] *= 1 + 0.025 * r
            p["sx"] *= 1 - 0.02 * r
        if self.aplastar > 0:
            p["sy"] *= 1 - 0.28 * self.aplastar
            p["sx"] *= 1 + 0.22 * self.aplastar
        if self.preparar_salto > 0:
            a = 1 - self.preparar_salto / 0.12
            p["sy"] *= 1 - 0.25 * a
            p["sx"] *= 1 + 0.18 * a
        if self.cambio_vista > 0:
            s = math.sin(PI * self.cambio_vista / 0.18)
            p["sx"] *= 1 - 0.18 * s
            p["by"] -= 0.35 * s
        if self.botecito > 0:
            p["by"] -= 0.6 * math.sin(PI * self.botecito / 0.3)
        if self.choque_lado > 0:
            p["sx"] *= 1 - 0.3 * self.choque_lado
            p["sy"] *= 1 + 0.15 * self.choque_lado
        # sin saltos entre fotogramas: estiramiento y posición del cuerpo van hacia su valor en ~40 ms
        objetivo = [p["sx"], p["sy"], p["bx"], p["by"]]
        k = 1 - math.exp(-28 * self.dt_ultimo)
        self.suave_cuerpo = (objetivo if self.suave_cuerpo is None
                             else [a + (b - a) * k for a, b in zip(self.suave_cuerpo, objetivo)])
        p["sx"], p["sy"], p["bx"], p["by"] = self.suave_cuerpo
        v = VISTAS[p["vista"]]
        partes = {"lift": p["lift"], "abrir": p["abrir"], "slide": p["slide"], "ojo": p["ojo"]}
        for nombre in ("brazo_a", "brazo_b"):
            b = p.get(nombre, v[nombre])
            partes[nombre] = list(b[0]) if b else None
        antes = self.suave_partes
        if antes and antes["vista"] == p["vista"] and antes["mira"] == p["mira"]:   # misma vista: sin saltos
            k = 1 - math.exp(-40 * self.dt_ultimo)
            for clave, val in partes.items():
                previo = antes.get(clave)
                if val is not None and previo is not None and len(previo) == len(val):
                    partes[clave] = [a + (b - a) * k for a, b in zip(previo, val)]
        partes["vista"], partes["mira"] = p["vista"], p["mira"]
        self.suave_partes = partes
        p["lift"], p["abrir"], p["slide"], p["ojo"] = partes["lift"], partes["abrir"], partes["slide"], partes["ojo"]
        for nombre in ("brazo_a", "brazo_b"):
            b = p.get(nombre, v[nombre])
            if b and partes[nombre]:
                p[nombre] = (tuple(partes[nombre]), b[1])
        if self.cafeina > 0:                                      # con cafeína: ojos abiertos y tiembla
            if p["ojo_h"] > 1:
                p["ojo_h"] = max(p["ojo_h"], 2.3)
            p["bx"] += 0.08 * onda(t, 13)
        return p

    def brazos(self, p, dy_a, dy_b, dx_a=0.0, dx_b=0.0):
        v = VISTAS[p["vista"]]
        if v["brazo_a"]:
            p["brazo_a"] = (mover_rect(v["brazo_a"][0], dx_a, dy_a), v["brazo_a"][1])
        if v["brazo_b"]:
            p["brazo_b"] = (mover_rect(v["brazo_b"][0], dx_b, dy_b), v["brazo_b"][1])

    def sudor(self, p, te):
        for i in range(2):                                        # gotas de sudor que saltan
            f = (te * 1.1 + i * 0.5) % 1
            if f < 0.8:
                gx = 12.5 + f * 3 if i == 0 else 1 - f * 3
                gy = 0.5 - 3 * f + 5 * f * f
                p["delante"].append((gx, gy, gx + 0.5, gy + 0.5, AGUA))

    def pose_portatil(self, p):
        """De tres cuartos hacia el portátil, aporreando el teclado con los dos cubos-mano."""
        t = self.t
        p["vista"], p["mira"] = "3/4", self.dir
        ganas = min(1.0, max(0.0, 0.55 + 0.9 * onda(t, 0.07, 1.3)))    # a ratos para a pensar
        bajada = [((1 - math.cos(self.fase_teclas + i * PI)) / 2) ** 2.2 * ganas for i in range(2)]
        arriba, abajo = (12, 3, 14, 5), (12, 6.5, 14, 8.5)
        x0, y0, x1, y1 = lerp_rect(arriba, abajo, bajada[0])
        p["brazo_a"] = ((x0, y0, x1 + 0.6, y1), SOMBRA)                # mano de atrás, un poco más adelante
        p["brazo_b"] = (lerp_rect(arriba, abajo, bajada[1]), ORANGE)
        golpe = max(bajada)
        p["by"] = 0.18 * golpe ** 3
        p["sy"] *= 1 - 0.04 * golpe ** 3
        p["ojo"] = [0.3, 0.5] if ganas > 0.3 else [0.1, -0.4]    # mira la pantalla, o arriba pensando
        p["ojo_h"] = min(p["ojo_h"], 1.6)
        tiembla = 0.1 * golpe ** 4
        p["delante"].append((12, 8.5 + tiembla, 19, 9, GRIS_CLARO))             # teclado
        for i in range(10):                                                     # tapa inclinada
            x, y = 18.5 + (i // 2) * 0.5, 8 - i * 0.5 + tiembla
            p["delante"] += [(x, y, x + 0.5, y + 0.5, GRIS_CLARO), (x + 0.5, y, x + 1, y + 0.5, GRIS)]
        for i, d in enumerate(bajada):                                          # chispas al teclear
            if d > 0.85:
                cx, s = 13.6 + i * 0.6, (d - 0.85) / 0.15
                for dx, dy in ((-0.9, -0.5), (0.9, -0.4), (0.1, -1.1)):
                    p["delante"].append((cx + dx * s, 8.2 + dy * s, cx + dx * s + 0.35, 8.55 + dy * s, CHISPA))

    def pose_hula(self, p):
        """Mueve las caderas; el aro gira alrededor, con la mitad de atrás detrás del cuerpo."""
        te = self.te
        w = onda(te, 1.5)
        p["vista"] = "frente"
        p["bx"] = 0.8 * w
        p["sy"] *= 1 + 0.03 * abs(w)
        sube = (1, -2.5, 2.6, 3), (11.4, -2.5, 13, 3)
        p["brazo_a"] = (mover_rect(sube[0], -0.4 * w, 0.4 * onda(te, 3)), ORANGE)
        p["brazo_b"] = (mover_rect(sube[1], -0.4 * w, -0.4 * onda(te, 3)), ORANGE)
        p["ojo"] = [0.3 * w, 0.0]
        cx, cy = 7 - 1.1 * w, 4.6
        inclina = 0.6 * onda(te, 1.5, PI / 2)
        for j in range(110):
            a = 2 * PI * j / 110
            x = cx + 8.3 * math.cos(a)
            y = cy + 1.3 * math.sin(a) + inclina * math.cos(a)
            cuadro = (x - 0.25, y - 0.25, x + 0.25, y + 0.25, ARO)
            (p["delante"] if math.sin(a) > 0 else p["detras"]).append(cuadro)

    # ---------- dibujo ----------
    def forma(self, tipo, coords, color):
        """Reutiliza las figuras del fotograma anterior (moverlas es más barato que borrarlas y crearlas)."""
        c, i = self.canvas, self.uso[tipo]
        self.uso[tipo] += 1
        pool = self.figuras[tipo]
        if i < len(pool):
            item, antes, visible = pool[i]
            c.coords(item, *coords)
            if antes != color:
                c.itemconfigure(item, fill=color)
            if not visible:
                c.itemconfigure(item, state="normal")
            pool[i] = (item, color, True)
        else:
            item = (c.create_rectangle(*coords, fill=color, width=0) if tipo == "r"
                    else c.create_polygon(*coords, fill=color, outline=""))
            pool.append((item, color, True))

    def dibujar(self, p):
        c = self.canvas
        reusar = hasattr(c, "coords")              # las pruebas usan un lienzo falso que solo sabe crear
        if reusar:
            if not hasattr(self, "figuras"):
                self.figuras = {"r": [], "p": []}
            self.uso = {"r": 0, "p": 0}
        else:
            c.delete("all")
        sx, sy, bx, by, mira = p["sx"], p["sy"], p["bx"], p["by"], p["mira"]
        sup = self.superficie or "suelo"
        ox, oy = getattr(self, "origen", (0, 0))   # dónde está Clawd dentro de la capa de pantalla completa
        k = self.rot_t / GIRO_SUPERFICIE
        u, v = girar_punto(sup, 7 + MX, 3.5 + MY)
        centro = (ox + u * PX, oy + v * PX)
        giros = []                                 # (coseno, seno, pivote x, pivote y), en este orden
        if abs(self.rot_ini * k * k) > 0.3:       # cambio de superficie: gira sobre el centro del cuerpo y frena al final
            giros.append((math.radians(self.rot_ini * k * k), *centro))
        if abs(self.inclinacion) > 0.3:           # balanceo: colgando, sobre el punto por el que lo coges
            a = self.arrastre
            giros.append((math.radians(self.inclinacion),
                          *((ox + a["dx"], oy + a["dy"]) if a and a["suelto"] else centro)))
        giros = [(math.cos(g), math.sin(g), gx, gy) for g, gx, gy in giros]
        rotar = bool(giros)

        def rect(x0, y0, x1, y1, color):
            if mira < 0:
                x0, x1 = COLS - x1, COLS - x0
            X0, Y0 = girar_punto(sup, x0 + MX, y0 + MY)
            X1, Y1 = girar_punto(sup, x1 + MX, y1 + MY)
            if not rotar:
                caja = (ox + round(min(X0, X1) * PX), oy + round(min(Y0, Y1) * PX),
                        ox + round(max(X0, X1) * PX), oy + round(max(Y0, Y1) * PX))
                self.forma("r", caja, color) if reusar else c.create_rectangle(*caja, fill=color, width=0)
                return
            puntos = []
            for X, Y in ((X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)):
                x, y = ox + X * PX, oy + Y * PX
                for ca, sa, gx, gy in giros:
                    dx, dy = x - gx, y - gy
                    x, y = gx + dx * ca - dy * sa, gy + dx * sa + dy * ca
                puntos += [x, y]
            self.forma("p", puntos, color) if reusar else c.create_polygon(puntos, fill=color, outline="")

        def T(x, y):            # estira/aplasta el cuerpo desde su base (y=7, centro x=7)
            return 7 + (x - 7) * sx + bx, 7 + (y - 7) * sy + by

        def bloque(r, color):   # rectángulo del cuerpo con cara de arriba iluminada y borde de abajo en sombra
            x0, y0 = T(r[0], r[1])
            x1, y1 = T(r[2], r[3])
            rect(x0, y0, x1, y1, color)
            if color in LUZ_DE and y1 - y0 > 1:
                rect(x0, y0, x1, y0 + 0.4, LUZ_DE[color])
                rect(x0, y1 - 0.4, x1, y1, SOMBRA_DE[color])

        v = VISTAS[p["vista"]]
        for r in p["detras"]:
            rect(*r)
        brazo_a = p.get("brazo_a", v["brazo_a"])
        brazo_b = p.get("brazo_b", v["brazo_b"])
        if brazo_a:
            bloque(*brazo_a)
        techo = T(0, 7)[1]
        for i, (x, color, _) in enumerate(v["patas"]):
            fuera = 1 if x + 0.5 >= 7 else -1
            lx = 7 + (x + 0.5 - 7) * sx + bx * 0.4 + p["abrir"][i] * fuera + p["slide"][i] - 0.5
            pie = 9 - p["lift"][i]
            if pie > techo:
                rect(lx + 0.05, techo - 0.5, lx + 0.95, pie, color)
                rect(lx + 0.05, pie - 0.35, lx + 0.95, pie, SOMBRA_DE.get(color, color))     # pie
        for r in v["cuerpo"]:
            bloque(r[:4], r[4])
        (dx, dy), h, w = p["ojo"], p["ojo_h"], p["ojo_w"]
        for ex in v["ojos"]:
            cx, cy = ex + 0.5 + dx, 3 + dy
            x0, y0 = T(cx - w / 2, cy - h / 2)
            x1, y1 = T(cx + w / 2, cy + h / 2)
            rect(x0, y0, x1, y1, EYE)
        for r in self.piezas_disfraz(p["vista"], v, p["ojo"]):
            x0, y0 = T(r[0], r[1])
            x1, y1 = T(r[2], r[3])
            rect(x0, y0, x1, y1, r[4])
        if brazo_b:
            bloque(*brazo_b)
        for r in p["delante"]:
            rect(*r)
        if reusar:                                 # las figuras que sobran este fotograma, ocultas
            for tipo, pool in self.figuras.items():
                for j in range(self.uso[tipo], len(pool)):
                    item, color, visible = pool[j]
                    if visible:
                        c.itemconfigure(item, state="hidden")
                        pool[j] = (item, color, False)

    # ---------- comportamiento ----------
    def cambiar(self, estado, desde_menu=False):
        en_pared = self.superficie not in (None, *PISOS)
        if estado in SOLO_EN_EL_SUELO and (en_pared or self.superficie is None):
            if desde_menu:
                self.hablar("¡Bájame al suelo primero!")
            return
        self.estado, self.giro, self.te = estado, 0.0, 0.0
        if estado in ("portatil", "hula") and en_pared:          # en la pared o el techo se le cae
            self.soltar_objeto(estado)
            return
        if estado in ACTIVIDADES:
            (a, b), frases = ACTIVIDADES[estado]
            self.t_estado = self.t_total = random.uniform(a, b)
            self.bu_dicho = False
            self.mira = self.dir
            if estado == "dormir" and en_pared:
                self.hablar("Qué sueño… me agarro bien y…")
            elif estado == "ejercicio" and en_pared:
                self.hablar("¡Flexiones en vertical!")
            else:
                self.hablar(random.choice(frases))
        elif estado == "pausa":
            self.t_estado = random.uniform(1.5, 4.5)
        elif estado == "jugar":
            self.t_estado = random.uniform(25, 40)
            self.hablar(random.choice(["¡A jugar!", "¡Pásamela!"]))

    def soltar_objeto(self, tipo):
        if tipo == "portatil":
            self.hablar(random.choice(["¡Uy! ¡Mi portátil!", "¡Nooo! ¡Que no tengo guardado!"]))
            self.estado, self.t_estado = "soltarse", 1.3
            ObjetoQueCae(self, "portatil", *self.centro_en_pantalla(16, 6))
        else:
            self.hablar("¡Se me ha caído el aro!")
            self.estado, self.t_estado = "pausa", 2.0
            ObjetoQueCae(self, "hula", *self.centro_en_pantalla(7, 5))

    def soltarse(self, empujon=150.0):
        """Se despega de la pared o el techo y cae."""
        s = self.superficie
        self.recolocar_de_pie()
        self.estado = "andar"
        self.vx = {"pared_izq": empujon, "pared_der": -empujon}.get(s, 0.0)
        self.vy = 60.0 if s == "techo" else -100.0
        self.cambio_vista = 0.18

    def avanzar(self, dt):
        """Física y decisiones; separado del dibujo para poder probarlo sin ventana."""
        self.t += dt
        self.te += dt
        xmin, xmax, ymin, ymax = self.limites()
        self.linea = None
        if self.superficie == "ventana" and self.arrastre is None:
            self.seguir_ventana()
        if self.arrastre is None and not self.pausado:
            self.reaccionar_raton(dt)
            self.reaccionar_pc(dt)
        if self.arrastre is not None:
            pass
        elif self.estado == "telarana":
            self.paso_telarana(dt)
        elif self.estado == "colgando":
            self.paso_colgar(dt)
        elif self.estado == "armario":
            self.paso_armario()
        elif self.preparar_salto > 0:
            self.preparar_salto -= dt
            if self.preparar_salto <= 0:
                self.superficie, self.plataforma = None, None
                self.vx, self.vy = self.salto_v or (0.0, -650.0)
                self.salto_v = None
                self.y -= 1
        elif self.superficie is None:                       # en el aire
            y_antes = self.y
            self.vy += GRAVEDAD * dt
            self.x += self.vx * dt
            self.y += self.vy * dt
            if abs(self.vx) > 60:
                self.dir = self.mira = 1 if self.vx > 0 else -1
            if not self.dormido_cayendo:
                self.vista = "3/4"
            if self.vy > 0 and self.aterrizar_en_ventana(y_antes):
                return
            if (self.encadenar > 0 and self.vy > -150 and self.estado == "andar" and not self.dormido_cayendo
                    and not self.pausado):                   # antes de caer, otra telaraña
                self.encadenar -= 1
                if self.telarana_aerea():
                    return
            if self.x <= xmin or self.x >= xmax:
                lado = "pared_izq" if self.x <= xmin else "pared_der"
                if abs(self.vx) > 350 and not self.dormido_cayendo:    # choca fuerte: se agarra
                    self.poner_en(lado)
                    self.aplastar, self.estado = 0.7, "andar"
                    self.hablar(random.choice(["¡Me agarro!", "¡Pegado como una lapa!"]))
                    return
                self.x = max(xmin, min(self.x, xmax))
                self.choque_lado = min(1.0, abs(self.vx) / 500)
                self.vx = -self.vx * 0.5
            if self.y + MY * PX <= self.top:
                if self.vy < -600 and not self.dormido_cayendo:
                    self.poner_en("techo")
                    self.aplastar, self.estado = 0.7, "andar"
                    self.hablar("¡Al techo!")
                    return
                self.y, self.vy = float(self.top - MY * PX), abs(self.vy) * 0.3
            if self.y >= self.bottom - SZ:
                self.y = float(self.bottom - SZ)
                self.aplastar = max(self.aplastar, min(1.0, self.vy / 1400))
                if self.vy > 700:                           # rebota
                    self.vy, self.vx = -self.vy * 0.35, self.vx * 0.7
                else:
                    self.poner_en("suelo")
                    if self.dormido_cayendo:
                        self.dormido_cayendo = False
                        self.hablar("¡Ay! Me he dormido y me he caído…")
                    self.estado = "andar"
        elif self.estado in ("huir", "perseguir", "jugar"):
            self.correr(dt)
        elif self.estado == "andar" and self.giro > 0:
            self.giro -= dt
        elif self.estado == "andar":
            self.andar(dt)
        else:
            self.t_estado -= dt
            en_pared = self.superficie not in PISOS
            if self.estado == "pausa" and random.random() < 1.0 * dt:     # mira a su alrededor
                self.vista = random.choice(("frente", "3/4", "lado"))
                self.mira = random.choice((-1, 1))
                self.cambio_vista = 0.18
            if self.estado == "dormir" and en_pared and self.te > 2.8:    # se duerme y se cae
                self.dormido_cayendo = True
                self.soltarse(40.0)
            elif self.estado == "soltarse" and self.t_estado <= 0:
                self.soltarse()
                self.hablar("¡Voy a por él!")
            elif self.estado == "caja" and not self.bu_dicho and self.te >= self.t_total - 0.9:
                self.bu_dicho = True
                self.hablar("¡Bu!")
            elif self.t_estado <= 0:
                if self.estado == "dormir":
                    self.hablar("¡Ahh! Qué bien me ha sentado.")
                elif self.estado == "cafe":
                    self.cafeina = 25.0
                    self.hablar("¡¡CAFEÍNA!! ¡Me siento genial!")
                elif self.estado == "galleta":
                    self.hablar("¡Ñam! Estaba buenísima.")
                self.cambiar("andar")

        self.fase_teclas += dt * 2 * PI * (3.2 + 1.2 * onda(self.t, 0.23))
        self.t_disfraz -= dt
        self.cafeina = max(0.0, self.cafeina - dt)
        self.rot_t = max(0.0, self.rot_t - dt)
        self.dt_ultimo = dt
        self.desliz = [d * math.exp(-18 * dt) for d in self.desliz]
        self.choque_lado = max(0.0, self.choque_lado - dt * 5)
        if self.arrastre and self.arrastre["suelto"]:
            self.vel_arrastre *= math.exp(-6 * dt)          # si paras el ratón, deja de balancearse poco a poco
            objetivo = self.vel_arrastre * 0.022            # cuelga como un péndulo: se queda atrás
        elif self.superficie is None:
            objetivo = self.vx * 0.012                      # en el aire se inclina hacia donde va
        else:
            objetivo = 0.0
        objetivo = max(-35.0, min(35.0, objetivo))
        self.vel_incl += ((objetivo - self.inclinacion) * 90 - self.vel_incl * 9) * dt   # muelle con rebote
        self.inclinacion = max(-45.0, min(45.0, self.inclinacion + self.vel_incl * dt))
        self.espera_armario -= dt
        self.aplastar = max(0.0, self.aplastar - dt * 4)
        self.cambio_vista = max(0.0, self.cambio_vista - dt)
        self.botecito = max(0.0, self.botecito - dt)
        if self.parpadeo > 0:
            self.parpadeo -= dt
        elif random.random() < 0.35 * dt:
            self.parpadeo = 0.16
        if random.random() < 0.5 * dt:
            self.ojo_obj = [random.uniform(-0.35, 0.35), random.uniform(-0.3, 0.3)]
        for i in range(2):
            self.ojo[i] += (self.ojo_obj[i] - self.ojo[i]) * min(1.0, dt * 8)

    def andar(self, dt):
        s = self.superficie
        self.vista, self.mira = "3/4", self.dir
        if self.pausado:                                   # en pausa: quieto; solo respira, parpadea y mira
            return
        rapido = 1.8 if self.cafeina > 0 else 1.0
        self.fase_paso += dt * 2 * PI * 1.6 * rapido
        vx, vy = VEC[s]
        paso = self.dir * VEL_ANDAR * rapido * dt * (0.85 + 0.3 * abs(math.cos(self.fase_paso)))
        self.x += vx * paso
        self.y += vy * paso
        xmin, xmax, ymin, ymax = self.limites()
        horizontal = s in ("suelo", "techo", "ventana")
        pos, lo, hi = (self.x, xmin, xmax) if horizontal else (self.y, ymin, ymax)
        signo = self.dir * (vx if horizontal else vy)
        extremo = "max" if signo > 0 and pos >= hi else "min" if signo < 0 and pos <= lo else None
        if extremo and s == "ventana":                     # borde de la ventana: se da la vuelta o salta abajo
            self.x = max(lo, min(self.x, hi))
            if random.random() < 0.5:
                self.girar()
            else:
                self.superficie, self.plataforma = None, None
                self.vx, self.vy = self.dir * 140.0, -320.0
                if random.random() < 0.4:
                    self.hablar(random.choice(["¡Al vacío!", "¡Gerónimo!", "¡Allá voy!"]))
            return
        if extremo:
            if random.random() < 0.65:                     # dobla la esquina y sigue por la otra superficie
                nueva, aparece = ESQUINA[(s, extremo)]
                self.poner_en(nueva, aparece)
                self.cambio_vista = 0.18
                if random.random() < 0.3:
                    self.hablar(random.choice(FRASES_ALTURA) if nueva != "suelo" else "¡Tierra firme!")
            else:
                if horizontal:
                    self.x = max(lo, min(self.x, hi))
                else:
                    self.y = max(lo, min(self.y, hi))
                self.girar()
            return
        r = random.random()
        dt *= MULT_ACTIVIDAD.get(self.cfg["actividad"], 1.0) * (2.0 if self.cafeina > 0 else 1.0)
        if s not in PISOS:
            dt *= 0.4                                      # en paredes y techo se entretiene menos: trepa más
        if r < 0.18 * dt:
            self.cambiar("pausa")
        elif r < 0.33 * dt:
            self.girar()
        elif r < 0.39 * dt:
            self.saltar() if s in PISOS else self.soltarse()
        elif r < 0.51 * dt:
            self.cambiar(self.elegir_actividad())
        elif r < 0.61 * dt:
            self.empezar_telarana()
        elif (r < 0.62 * dt and self.espera_armario <= 0 and self.cfg["disfraces"]) or (self.disfraz and self.t_disfraz <= 0):
            self.empezar_armario()
        elif r < 0.77 * dt:
            self.subir_a_ventana()

    def elegir_actividad(self):
        h = time.localtime().tm_hour
        noche = h >= 23 or h < 7
        if self.superficie not in PISOS:
            return random.choice(["dormir"] * (3 if noche else 1) + ["ejercicio", "portatil", "hula"])
        op = ["dormir"] * (4 if noche else 1) + ["ejercicio", "portatil", "hula", "bailar", "cafe", "caja",
                                                 "galleta", "saludar"]
        op += ["bostezo"] * (3 if noche else 0)
        if self.cfg["reaccionar_apps"]:
            op += {"codigo": ["portatil"] * 4, "video": ["palomitas"] * 5, "musica": ["bailar"] * 5}.get(self.app_cat, [])
        if self.pelota and self.superficie == "suelo":
            op += ["jugar"] * 4
        return random.choice(op)

    # ---------- disfraces ----------
    def empezar_armario(self, desde_menu=False, quitar=False):
        if self.superficie not in PISOS or self.arrastre is not None or self.estado == "armario":
            if desde_menu:
                self.hablar("Aquí no cabe un armario…")
            return
        opciones = [d for d in DISFRACES if d != self.disfraz] + ([None] if self.disfraz else [])
        nuevo = None if quitar else random.choice(opciones)
        self.armario = {"nuevo": nuevo, "puesto": False, "tachan": False}
        self.estado, self.te, self.giro = "armario", 0.0, 0.0
        self.t_disfraz = 999.0
        self.espera_armario = random.uniform(480, 900)   # entre armario y armario, 8-15 min
        if nuevo:
            self.hablar(random.choice(["¿Qué me pongo hoy?", "¡Hora de cambiarse!", "Necesito un cambio de look."]))
        else:
            self.hablar("Me quito el disfraz, que pica.")

    def paso_armario(self):
        a, te = self.armario, self.te
        if te >= 2.8 and not a["puesto"]:
            a["puesto"] = True
            self.disfraz = a["nuevo"]
            self.t_disfraz = random.uniform(240, 480)        # lo lleva 4-8 min
        if te >= 3.0 and not a["tachan"]:
            a["tachan"] = True
            self.hablar("¡Ta-chán!" if self.disfraz else "Así, al natural.")
        if te >= 4.1:
            self.estado, self.armario = "andar", None

    def pose_armario(self, p):
        """Aparece un armario detrás, lo abre, se gira, rebusca (vuela ropa) y sale disfrazado."""
        te, t = self.te, self.t

        def suave(k):
            k = min(1.0, max(0.0, k))
            return k * k * (3 - 2 * k)

        if te < 0.4:                                          # sube del suelo con un pequeño rebote
            g = suave(te / 0.4) + 0.12 * math.sin(PI * te / 0.4)
        elif te > 3.7:
            g = 1 - suave((te - 3.7) / 0.4)
        else:
            g = 1.0
        o = suave((te - 0.4) / 0.4) if te < 3.3 else 1 - suave((te - 3.3) / 0.4)   # puertas
        rebusca = 1.1 <= te < 2.9
        wx = 0.15 * onda(t, 11) if rebusca else 0.0

        # vista y giros (de frente → de espaldas → de frente)
        p["vista"] = "espalda" if 0.95 <= te < 3.15 else "frente"
        for ini in (0.8, 3.0):
            if ini <= te < ini + 0.3:
                k = math.sin(PI * (te - ini) / 0.3)
                p["sx"] *= 1 - 0.3 * k
                p["by"] -= 0.5 * k
        if te < 0.8:
            p["ojo_h"], p["ojo"] = 2.4, [0.0, -0.3]           # sorprendido
        if rebusca:
            self.brazos(p, -0.6 + onda(t, 4), -0.6 + onda(t, 4, PI))
            p["by"] -= 0.15 * abs(onda(t, 4))

        # armario (siempre detrás de Clawd); y crece desde el suelo (y=9)
        def Y(y):
            return 9 - (9 - y) * g

        if g > 0.02:
            w0, w1 = -1.5 + wx, 15.5 + wx
            d = p["detras"]
            d.append((w0, Y(-6), w1, 9, MADERA))
            d.append((w0 - 0.6, Y(-6.8), w1 + 0.6, Y(-5.8), MADERA_OSC))
            if o > 0.05:
                d.append((w0 + 0.8, Y(-5.2), w1 - 0.8, Y(8.2), INTERIOR))
                d.append((w0 + 1, Y(-4.4), w1 - 1, Y(-4.0), GRIS_CLARO))          # barra
                for i, color in enumerate(ROPA):                                    # ropa colgada
                    cx = w0 + 3 + i * 3.5 + 0.2 * onda(t, 3, i)
                    d.append((cx - 1.1, Y(-4.0), cx + 1.1, Y(1.5), color))
            ancho = lerp(7.4, 1.4, o)
            for lado in (-1, 1):
                if lado < 0:
                    xa = lerp(w0 + 0.8, w0 - 1.4, o)
                else:
                    xa = lerp(w1 - 0.8, w1 + 1.4, o) - ancho
                d.append((xa, Y(-5.2), xa + ancho, Y(8.2), PUERTA))
                if ancho > 2:
                    d.append((xa + 0.6, Y(-4.4), xa + ancho - 0.6, Y(7.4), MADERA_OSC))
                    hx = xa + ancho - 1.0 if lado < 0 else xa + 0.6
                    d.append((hx, Y(1.0), hx + 0.4, Y(2.4), ORO))                    # tirador

        if rebusca:                                           # ropa que sale volando por encima
            for k in range(3):
                f = (te - 1.2) * 1.3 - k / 3
                if f > 0:
                    f %= 1
                    lado = 1 if k % 2 else -1
                    x, y = 7 + lado * f * 10, -3 - 9 * f + 13 * f * f
                    p["delante"].append((x - 0.7, y - 0.5, x + 0.7, y + 0.5, ROPA[k]))
        if 3.0 <= te < 3.6:                                   # destellos del ta-chán
            r = (te - 3.0) / 0.6 * 6
            for i in range(8):
                a = 2 * PI * i / 8
                x, y = 7 + r * math.cos(a), 2.5 + r * math.sin(a)
                p["delante"].append((x - 0.25, y - 0.25, x + 0.25, y + 0.25, CHISPA))

    def piezas_disfraz(self, vista, v, ojo):
        """Rectángulos del disfraz en coordenadas del cuerpo (se estiran y giran con él)."""
        d = self.disfraz or self.sombrero_auto()
        if not d:
            return []
        xs = [r[0] for r in v["cuerpo"]] + [r[2] for r in v["cuerpo"]]
        x0, x1 = min(xs), max(xs)
        cx = (x0 + x1) / 2 + (0.8 if vista == "3/4" else 0.0)     # de 3/4 la cara queda hacia delante
        ojos, (dx, dy) = v["ojos"], ojo
        piezas = []
        if d == "caballero":                                      # chistera, bigote y monóculo
            piezas += [(cx - 4.5, -0.6, cx + 4.5, 0.1, NEGRO), (cx - 3, -5.2, cx + 3, -0.6, NEGRO),
                       (cx - 3, -1.7, cx + 3, -0.9, ROJO), (cx - 3, -5.2, cx + 3, -4.8, "#3A3836")]
            if ojos:
                varios = len(ojos) > 1
                mx = sum(ojos) / len(ojos) + 0.5 if varios else ojos[0] + 0.6
                mitad = 2.0 if varios else 0.9
                piezas += [(mx - mitad, 4.4, mx + mitad, 5.0, BIGOTE),
                           (mx - mitad - 0.6, 3.9, mx - mitad, 4.7, BIGOTE),
                           (mx + mitad, 3.9, mx + mitad + 0.6, 4.7, BIGOTE)]
                ex, ey = ojos[-1] + dx, 2 + dy
                piezas += [(ex - 0.45, ey - 0.45, ex + 1.45, ey - 0.15, ORO), (ex - 0.45, ey + 2.15, ex + 1.45, ey + 2.45, ORO),
                           (ex - 0.45, ey - 0.45, ex - 0.15, ey + 2.45, ORO), (ex + 1.15, ey - 0.45, ex + 1.45, ey + 2.45, ORO)]
                piezas += [(ex + 1.3 + k * 0.3, ey + 2.6 + k * 0.45, ex + 1.55 + k * 0.3, ey + 2.85 + k * 0.45, ORO)
                           for k in range(5)]                     # cadenita
        elif d == "pirata":                                       # pañuelo con lunares y parche
            piezas.append((x0 - 0.2, -0.9, x1 + 0.2, 1.0, ROJO))
            piezas += [(x, -0.4, x + 0.4, 0.0, "#FFFFFF") for x in [x0 + 0.8 + i * 1.8 for i in range(int((x1 - x0) / 1.8))]]
            piezas += [(x0 - 1.6, 0.2, x0 - 0.2, 1.2, ROJO), (x0 - 2.2, 1.0, x0 - 1.2, 2.4, ROJO)]   # nudo
            if ojos:
                ex = ojos[0] + dx
                piezas += [(x0, 1.0, x1, 1.35, NEGRO), (ex - 0.35, 1.7 + dy, ex + 1.35, 4.2 + dy, NEGRO)]
        elif d == "fiesta":                                       # gorro de cumpleaños a rayas
            for i in range(8):
                w = 3.6 * (1 - i / 8)
                y = -0.1 - i * 0.65
                c = cx + i * 0.12
                piezas.append((c - w / 2, y - 0.65, c + w / 2, y, "#4F9DDE" if i % 2 else "#F2C14E"))
            piezas.append((cx + 0.46, -6.2, cx + 1.5, -5.2, ARO))
        elif d in ("papa_noel", "gorro_dormir"):                 # gorro caído hacia la nuca, con pompón
            color = "#C8312B" if d == "papa_noel" else "#5D7FC7"
            piezas.append((cx - 4.6, -1.1, cx + 4.6, 0.2, BLANCO))
            c, y, w = cx, -1.1, 8.2
            for i in range(6):
                w = 8.2 * (1 - i / 6.5)
                c -= 0.5
                piezas.append((c - w / 2, y - 0.75, c + w / 2, y, color if d == "papa_noel" or i % 2 == 0 else BLANCO))
                y -= 0.75
            punta = c - w / 2 - 0.4
            piezas += [(punta - 1.0, y + 0.1, punta + 0.6, y + 1.1, color),
                       (punta - 1.9, y + 0.7, punta - 0.5, y + 2.1, BLANCO)]
        elif d == "bruja":                                        # sombrero de bruja con cinta naranja
            piezas.append((cx - 5.5, -0.6, cx + 5.5, 0.2, "#2A1F3D"))
            for i in range(7):
                w = 5.6 * (1 - i / 7.5)
                c = cx - i * 0.25
                piezas.append((c - w / 2, -0.6 - (i + 1) * 0.8, c + w / 2, -0.6 - i * 0.8, "#2A1F3D"))
            piezas.append((cx - 2.8, -1.6, cx + 2.8, -1.0, "#E67E22"))
        return piezas

    def temporada(self):
        hoy = time.localtime()
        d, m = hoy.tm_mday, hoy.tm_mon
        if self.cfg.get("cumpleanos") == f"{d:02d}-{m:02d}":
            return "cumple"
        if m == 12 or (m == 1 and d <= 6):
            return "navidad"
        if (m == 10 and d >= 24) or (m == 11 and d == 1):
            return "halloween"
        return None

    def sombrero_auto(self):
        """Sombrero de temporada cuando no lleva disfraz (y gorro de dormir si duerme de noche)."""
        if not self.cfg["disfraces"] or self.sin_sombrero:
            return None
        h = time.localtime().tm_hour
        if self.estado == "dormir" and (h >= 22 or h < 8):
            return "gorro_dormir"
        return {"cumple": "fiesta", "navidad": "papa_noel", "halloween": "bruja"}.get(self.temporada())

    def saludo_inicial(self):
        hoy = time.localtime()
        d, m = hoy.tm_mday, hoy.tm_mon
        tem = self.temporada()
        if tem == "cumple":
            frase = "¡Feliz cumpleaños! Hoy hay tarta."
            self.root.after(5000, self.intentar_tarta)
        elif (m, d) in ((12, 24), (12, 25)):
            frase = "¡Feliz Navidad!"
        elif (m, d) in ((12, 31), (1, 1)):
            frase = "¡Feliz año nuevo!"
        elif (m, d) in ((1, 5), (1, 6)):
            frase = "¡Que vienen los Reyes!"
        elif (m, d) == (10, 31):
            frase = "¡Feliz Halloween! ¡Buuu!"
        else:
            frase = frase_por_hora()
        self.hablar(frase)

    def intentar_tarta(self):
        if self.cumple_hecho:
            return
        if self.superficie in PISOS and self.estado in ("andar", "pausa"):
            self.cumple_hecho = True
            self.cambiar("tarta")
        else:
            self.root.after(4000, self.intentar_tarta)

    # ---------- menús y ajustes ----------
    def construir_menus(self):
        claves = ("textos", "raton", "reaccionar_apps", "ventanas", "esconder_pantalla_completa", "disfraces")
        self.vars = {k: tk.BooleanVar(value=self.cfg[k]) for k in claves}
        self.var_pausa = tk.BooleanVar(value=False)
        self.var_escondido = tk.BooleanVar(value=False)
        self.var_arranque = tk.BooleanVar(value=so.arranque_activado())
        self.var_actividad = tk.StringVar(value=self.cfg["actividad"])

        m = self.menu = tk.Menu(self.root, tearoff=0)
        m.add_command(label="Di algo", command=self.hablar)
        m.add_command(label="Salta / suéltate", command=self.saltar)
        acciones = tk.Menu(m, tearoff=0)
        for etiqueta, estado in (("A dormir", "dormir"), ("Haz ejercicio", "ejercicio"), ("Saca el portátil", "portatil"),
                                 ("Hula-hoop", "hula"), ("Baila", "bailar"), ("Saluda", "saludar")):
            acciones.add_command(label=etiqueta, command=lambda e=estado: self.cambiar(e, desde_menu=True))
        acciones.add_command(label="Telaraña", command=self.empezar_telarana)
        acciones.add_command(label="Disfraz", command=lambda: self.empezar_armario(desde_menu=True))
        acciones.add_command(label="Quítate el disfraz", command=self.quitar_disfraz)
        acciones.add_command(label="Súbete a una ventana", command=lambda: self.subir_a_ventana(desde_menu=True))
        m.add_cascade(label="Haz algo", menu=acciones)
        juguetes = tk.Menu(m, tearoff=0)
        juguetes.add_command(label="Pelota", command=self.sacar_pelota)
        juguetes.add_command(label="Café", command=lambda: self.cambiar("cafe", desde_menu=True))
        juguetes.add_command(label="Caja de cartón", command=lambda: self.cambiar("caja", desde_menu=True))
        juguetes.add_command(label="Galleta", command=lambda: self.cambiar("galleta", desde_menu=True))
        juguetes.add_separator()
        juguetes.add_command(label="Guardar la pelota", command=self.guardar_pelota)
        m.add_cascade(label="Juguetes", menu=juguetes)
        a = self.menu_ajustes = tk.Menu(m, tearoff=0)
        a.add_checkbutton(label="Pausar", variable=self.var_pausa, command=self.al_pausar)
        a.add_checkbutton(label="Esconder", variable=self.var_escondido)
        a.add_separator()
        for clave, etiqueta in NOMBRES_AJUSTES.items():
            a.add_checkbutton(label=etiqueta, variable=self.vars[clave], command=lambda c=clave: self.cambiar_ajuste(c))
        nivel = tk.Menu(a, tearoff=0)
        for n in ("tranquilo", "normal", "hiperactivo"):
            nivel.add_radiobutton(label=n.capitalize(), value=n, variable=self.var_actividad,
                                  command=lambda: self.cambiar_ajuste("actividad"))
        a.add_cascade(label="Actividad", menu=nivel)
        a.add_command(label="Mi cumpleaños…", command=self.pedir_cumpleanos)
        a.add_checkbutton(label="Arrancar con Windows", variable=self.var_arranque, command=self.cambiar_arranque)
        a.add_separator()
        a.add_command(label="Salir", command=self.salir)
        m.add_cascade(label="Ajustes", menu=a)
        m.add_separator()
        m.add_command(label="Salir", command=self.salir)

    def quitar_disfraz(self):
        if self.disfraz:
            if self.superficie in PISOS and self.estado != "armario" and self.arrastre is None:
                self.empezar_armario(quitar=True)             # lo guarda en el armario
            else:
                self.disfraz = None
                self.hablar("¡Fuera disfraz!")
        elif self.sombrero_auto():
            self.sin_sombrero = True
            self.hablar("Vale, me quito el gorro.")
        else:
            self.hablar("No llevo nada puesto.")

    def abrir_menu_bandeja(self):
        def alternar(var, despues):
            return lambda: (var.set(not var.get()), despues())
        ops = [("Pausar", self.pausado, alternar(self.var_pausa, self.al_pausar)),
               ("Esconder", self.var_escondido.get(), alternar(self.var_escondido, lambda: None)), None]
        ops += [(texto, self.cfg[clave], alternar(self.vars[clave], lambda c=clave: self.cambiar_ajuste(c)))
                for clave, texto in NOMBRES_AJUSTES.items()]
        ops.append(None)
        ops += [(f"Actividad: {n}", self.cfg["actividad"] == n,
                 lambda n=n: (self.var_actividad.set(n), self.cambiar_ajuste("actividad")))
                for n in ("tranquilo", "normal", "hiperactivo")]
        ops += [None, ("Mi cumpleaños…", False, self.pedir_cumpleanos),
                ("Arrancar con Windows", self.var_arranque.get(), alternar(self.var_arranque, self.cambiar_arranque)),
                None, ("Salir", False, self.salir)]
        self.bandeja.mostrar_menu(ops)

    def cambiar_ajuste(self, clave):
        self.cfg[clave] = self.var_actividad.get() if clave == "actividad" else self.vars[clave].get()
        so.guardar_config(self.cfg)
        if clave == "textos" and not self.cfg["textos"]:
            self.bocadillo.withdraw()

    def al_pausar(self):
        self.pausado = self.var_pausa.get()
        if self.pausado and self.estado in set(ACTIVIDADES) | {"pausa", "huir", "perseguir", "jugar"}:
            self.cambiar("andar")
        self.hablar("Vale, me quedo quieto." if self.pausado else "¡Allá voy otra vez!")

    def cambiar_arranque(self):
        try:
            so.poner_arranque(self.var_arranque.get(), SCRIPT)
        except OSError:
            pass
        self.var_arranque.set(so.arranque_activado())

    def pedir_cumpleanos(self):
        texto = simpledialog.askstring("Cumpleaños", "¿Qué día es tu cumpleaños? (DD-MM, vacío para borrarlo)",
                                       initialvalue=self.cfg["cumpleanos"] or "", parent=self.root)
        if texto is None:
            return
        texto = texto.strip()
        if not texto:
            self.cfg["cumpleanos"] = None
        else:
            m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})", texto)
            try:
                d = date(2000, int(m.group(2)), int(m.group(1))) if m else None
            except ValueError:
                d = None
            if d is None:
                self.hablar("Esa fecha no la entiendo. Usa DD-MM, por ejemplo 07-03.")
                return
            self.cfg["cumpleanos"] = f"{d.day:02d}-{d.month:02d}"
            self.hablar(f"¡Apuntado! El {self.cfg['cumpleanos']} lo celebramos.")
        so.guardar_config(self.cfg)

    def registrar_error(self, *info):
        """Los errores se guardan en errores.log (junto a la configuración) en vez de perderse sin consola."""
        try:
            with open(so.RUTA_CONFIG.with_name("errores.log"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S\n") + "".join(traceback.format_exception(*info)) + "\n")
        except OSError:
            pass

    def salir(self):
        self.cerrado = True
        so.reloj_preciso(False)
        if self.bandeja:
            self.bandeja.quitar()
        self.root.destroy()

    # ---------- ventanas como plataformas ----------
    def aterrizar_en_ventana(self, y_antes):
        cx = self.x + (7 + MX) * PX
        for pl in self.plataformas:
            _, x0, x1, py, _ = pl
            if y_antes + SZ <= py <= self.y + SZ and x0 + 8 <= cx <= x1 - 8:
                self.plataforma, self.superficie = pl, "ventana"
                self.encadenar = 0
                self.y = float(py - SZ)
                self.aplastar = max(self.aplastar, min(1.0, self.vy / 1400))
                self.vx = self.vy = 0.0
                self.estado = "andar"
                if self.dormido_cayendo:
                    self.dormido_cayendo = False
                    self.hablar("¡Ay! Me he dormido y me he caído…")
                return True
        return False

    def seguir_ventana(self):
        """Si la ventana se mueve, Clawd va con ella; si desaparece o queda tapada, se cae."""
        pl = self.plataforma
        if pl and not self.plataformas_frescas:
            # entre lecturas de la lista, mira solo su ventana cada fotograma para ir pegado a ella sin retraso
            r = so.rect_ventana(pl[0])
            if r and (r[0], r[1]) != (pl[4], pl[3]):
                dx, dy = r[0] - pl[4], r[1] - pl[3]
                self.x += dx
                self.y += dy
                self.plataforma = (pl[0], pl[1] + dx, pl[2] + dx, r[1], r[0])
            return
        cx = self.centro_en_pantalla()[0]
        nueva = None
        if pl:
            nueva = next((q for q in self.plataformas
                          if q[0] == pl[0] and q[1] - 4 <= cx + (q[4] - pl[4]) <= q[2] + 4), None)
        if nueva is None:
            self.superficie, self.plataforma = None, None
            self.vx = self.vy = 0.0
            self.estado, self.armario, self.cuerda = "andar", None, None
            if random.random() < 0.5:
                self.hablar(random.choice(["¡Eh! ¿Dónde está mi ventana?", "¡Uaaah!", "¡Que me caigo!"]))
            return
        self.x += nueva[4] - pl[4]
        self.y += nueva[3] - pl[3]
        self.plataforma = nueva

    def subir_a_ventana(self, desde_menu=False):
        if self.superficie not in PISOS or self.arrastre is not None or not self.cfg["ventanas"]:
            if desde_menu:
                self.hablar("Ahora no puedo." if self.cfg["ventanas"] else "Tengo apagado lo de subirme a las ventanas.")
            return
        cx = self.centro_en_pantalla()[0]
        pies = self.y + SZ
        mia = self.plataforma[0] if self.plataforma else None
        candidatas = [pl for pl in self.plataformas
                      if pl[0] != mia and pl[3] < pies - 50 and pl[2] - pl[1] >= 160
                      and abs(min(max(cx, pl[1] + 80), pl[2] - 80) - cx) < 700]
        if not candidatas:
            if desde_menu:
                self.hablar("No veo ninguna ventana a la que subirme.")
            return
        pl = random.choice(candidatas)
        tx = min(max(cx, pl[1] + 80), pl[2] - 80)
        if abs(tx - cx) < 30:                               # que se note el salto hacia un lado
            tx = min(max(tx + random.choice((-1, 1)) * 50, pl[1] + 80), pl[2] - 80)
        if pies - pl[3] <= 380:
            self.saltar_a(tx, pl[3])
            if random.random() < 0.4:
                self.hablar(random.choice(["¡Hop!", "¡Arriba!", "¡A ver qué hay aquí!"]))
        else:
            d = 1 if tx >= cx else -1
            ancla = min(max(tx + d * 34, pl[1] + 10), pl[2] - 10)   # la mano va por delante del cuerpo
            self.empezar_telarana(objetivo=(ancla, pl[3]))

    def saltar_a(self, tx, py):
        """Salto calculado para caer en (tx, py) desde donde está."""
        cx = self.centro_en_pantalla()[0]
        h = (self.y + SZ) - py
        vy0 = -math.sqrt(2 * GRAVEDAD * (max(h, 0.0) + 70))
        t = (-vy0 + math.sqrt(max(vy0 * vy0 - 2 * GRAVEDAD * h, 0.0))) / GRAVEDAD
        self.cambiar("andar")
        self.dir = self.mira = 1 if tx >= cx else -1
        self.preparar_salto = 0.15
        self.salto_v = ((tx - cx) / t, vy0)

    def brincar_hacia(self, tx, ty):
        """Salto cuyo punto más alto queda en (tx, ty) (para lanzarse a por el ratón)."""
        cx, cy = self.centro_en_pantalla()
        vy0 = -math.sqrt(2 * GRAVEDAD * max(cy - ty, 20.0))
        self.cambiar("andar")
        self.dir = self.mira = 1 if tx >= cx else -1
        self.preparar_salto = 0.12
        self.salto_v = ((tx - cx) / (-vy0 / GRAVEDAD), vy0)

    # ---------- ratón ----------
    def dir_local(self, dx, dy):
        """Dirección en pantalla → dirección en las coordenadas locales de Clawd (para mirar)."""
        s = self.superficie or "suelo"
        if s == "techo":
            dx, dy = -dx, -dy
        elif s == "pared_izq":
            dx, dy = dy, -dx
        elif s == "pared_der":
            dx, dy = -dy, dx
        if self.mira < 0:
            dx = -dx
        n = math.hypot(dx, dy) or 1.0
        return dx / n, dy / n

    def reaccionar_raton(self, dt):
        """A ratos sigue el ratón con los ojos, se deja acariciar y se asusta o lo persigue."""
        if not self.cfg["raton"] or self.raton is None or self.raton_antes is None:
            return
        mx, my = self.raton
        vel = math.hypot(mx - self.raton_antes[0], my - self.raton_antes[1]) / max(dt, 1e-3)
        self.vel_raton = 0.7 * self.vel_raton + 0.3 * vel
        cx, cy = self.centro_en_pantalla()
        dist = math.hypot(mx - cx, my - cy)
        self.espera_raton = max(0.0, self.espera_raton - dt)
        self.espera_susto = max(0.0, self.espera_susto - dt)
        if self.mirar_raton > 0:                            # 1) lo sigue con los ojos un rato
            self.mirar_raton -= dt
            ux, uy = self.dir_local(mx - cx, my - cy)
            self.ojo_obj = [0.35 * ux, 0.3 * uy]
            if self.mirar_raton <= 0:
                self.espera_raton = random.uniform(6, 18)
        elif dist < 320 and self.espera_raton <= 0:
            if random.random() < 0.6:
                self.mirar_raton = random.uniform(2.5, 6)
            else:
                self.espera_raton = random.uniform(4, 10)
        if dist < 6 * PX and 40 < self.vel_raton < 900:     # 2) caricias: ratón despacio por encima
            self.caricia_acum += dt
            if (self.caricia_acum > 0.6 and self.superficie is not None and
                    self.estado not in ("caricia", "dormir", "armario", "telarana", "colgando", "caja")):
                self.caricia_acum = 0.0
                self.cambiar("caricia")
        else:
            self.caricia_acum = max(0.0, self.caricia_acum - dt * 0.5)
        libre = self.estado in ("andar", "pausa") and self.superficie in PISOS and self.giro <= 0
        if libre and self.espera_susto <= 0 and self.vel_raton > 2200 and dist < 220:   # 3) ratón rápido
            self.espera_susto = random.uniform(10, 25)
            if random.random() < 0.5:
                self.dir = 1 if cx > mx else -1
                self.estado, self.t_estado, self.te = "huir", 1.3, 0.0
                self.botecito = 0.3
                self.hablar(random.choice(["¡Ahh! ¡Qué susto!", "¡Cuidado con ese ratón!", "¡Socorro!"]))
            else:
                self.estado, self.t_estado, self.te = "perseguir", 4.0, 0.0
                self.hablar(random.choice(["¡Te voy a pillar!", "¡Ven aquí, ratoncito!", "¡A por él!"]))

    def correr(self, dt):
        """Huir del ratón, perseguirlo o ir detrás de la pelota."""
        e = self.estado
        if self.superficie not in PISOS or (e == "jugar" and (not self.pelota or self.superficie != "suelo")) \
                or (e == "perseguir" and self.raton is None):
            self.cambiar("andar")
            return
        self.t_estado -= dt
        cx = self.centro_en_pantalla()[0]
        rapido = {"huir": 2.6, "perseguir": 2.0, "jugar": 1.7}[e]
        if e != "huir":
            tx = self.raton[0] if e == "perseguir" else self.pelota.centro()[0]
            if abs(tx - cx) > 12:
                self.dir = 1 if tx > cx else -1
            if e == "perseguir" and abs(tx - cx) < 30:
                self.hablar(random.choice(["¡Te pillé!", "¡Ajá!", "¡Atrapado!"]))
                pies = self.y + SZ
                if pies - 260 < self.raton[1] < pies - 20:
                    self.brincar_hacia(*self.raton)
                else:
                    self.cambiar("andar")
                    self.botecito = 0.3
                return
            if e == "jugar":
                self.patear_si_cerca(cx)
        if self.t_estado <= 0:
            if e == "perseguir":
                self.hablar("Se me ha escapado…")
            elif e == "jugar":
                self.hablar(random.choice(["Uf, me canso.", "¡Buen partido!"]))
            self.cambiar("andar")
            return
        self.vista, self.mira = "3/4", self.dir
        self.fase_paso += dt * 2 * PI * 1.6 * rapido
        self.x += self.dir * VEL_ANDAR * rapido * dt
        xmin, xmax, _, _ = self.limites()
        if not xmin <= self.x <= xmax:
            self.x = max(xmin, min(self.x, xmax))
            if e == "huir":
                self.dir *= -1

    # ---------- lo que haces en el PC ----------
    def reaccionar_pc(self, dt):
        if not self.cfg["reaccionar_apps"]:
            return
        if self.inactivo > 180 and not self.ausente and self.estado in ("andar", "pausa") and self.superficie:
            self.ausente = True                              # te has ido: se echa a dormir
            self.cambiar("dormir")
            self.t_estado = 1e9
        elif self.ausente and self.inactivo < 2:
            self.ausente = False                             # has vuelto: se despierta y saluda
            if self.estado == "dormir":
                self.cambiar("saludar")
            self.hablar(random.choice(["¡Has vuelto!", "¡Hola otra vez!", "Te estaba esperando…"]))
        self.app_cat_t += dt
        cat = self.app_cat
        if cat and not self.app_cat_visto and self.app_cat_t > 2.5:
            self.app_cat_visto = True
            ahora = time.time()
            libre = self.estado in ("andar", "pausa") and self.superficie in PISOS
            if libre and ahora > self.app_reaccion.get(cat, 0) and random.random() < 0.7:
                self.app_reaccion[cat] = ahora + 300
                actividad = {"codigo": "portatil", "video": "palomitas", "musica": "bailar"}.get(cat)
                if actividad:
                    self.cambiar(actividad)
                self.hablar(random.choice(FRASES_APP[cat]))
        self.espera_cpu -= dt
        if self.cpu > 85 and self.espera_cpu <= 0 and self.estado in ("andar", "pausa") and self.superficie in PISOS:
            self.espera_cpu = 240
            self.cambiar("abanico")

    # ---------- juguetes ----------
    def sacar_pelota(self):
        if self.pelota:
            self.pelota.patada(random.uniform(-300, 300), -700)
            return
        cx, cy = self.centro_en_pantalla()
        self.pelota = Pelota(self, cx + self.dir * 60, cy - 120)
        self.hablar("¡Una pelota!")
        self.pelota_lanzada()

    def guardar_pelota(self):
        if self.pelota:
            self.pelota.guardar()
            self.hablar("Vale, la guardo.")

    def pelota_lanzada(self):
        if self.superficie == "suelo" and self.estado in ("andar", "pausa", "jugar") and not self.pausado:
            self.cambiar("jugar")

    def patear_si_cerca(self, cx):
        b = self.pelota
        bx, by = b.centro()
        frente = cx + self.dir * 5 * PX
        if abs(bx - frente) < 26 and by > self.y + SZ - 45 and b.arrastre is None:
            b.patada(self.dir * random.uniform(450, 900), -random.uniform(350, 800))
            self.botecito = 0.3
            if random.random() < 0.35:
                self.hablar(random.choice(["¡Gol!", "¡Toma ya!", "¡Chut!", "¡Paradón!"]))

    # ---------- animaciones nuevas ----------
    @staticmethod
    def suave(k):
        k = min(1.0, max(0.0, k))
        return k * k * (3 - 2 * k)

    def corazon(self, p, x, y, s):
        p["delante"] += [(x + cx * s, y + cy * s, x + (cx + 1) * s, y + (cy + 1) * s, ARO) for cx, cy in CORAZON]

    def nota(self, p, x, y, color):
        p["delante"] += [(x, y + 1.3, x + 0.9, y + 2.0, color), (x + 0.65, y, x + 0.9, y + 1.6, color),
                         (x + 0.65, y, x + 1.4, y + 0.35, color)]

    def pose_palomitas(self, p):
        """Sentado con un cubo de palomitas: mano al cubo, a la boca, y mastica."""
        t = self.t
        p["vista"], p["by"] = "frente", 1.0
        ciclo = (self.te % 2.4) / 2.4
        sube = math.sin(PI * min(1.0, max(0.0, (ciclo - 0.15) / 0.45)))
        mano = lerp_rect((9.2, 4.6, 11.2, 6.6), (7.2, 3.2, 9.2, 5.2), sube)
        self.brazos(p, 0.8, 0)
        p["brazo_b"] = (mano, ORANGE)
        if 0.6 < ciclo < 0.95:
            p["sy"] *= 1 + 0.03 * onda(t, 7)                  # mastica
        p["ojo"] = [0.0, -0.35]
        d = p["delante"]
        for i, x in enumerate(range(4, 11)):
            d.append((x, 5.2, x + 1, 9, ROJO if i % 2 == 0 else BLANCO))
        for i, (x, y) in enumerate(((4.4, 4.6), (5.3, 4.3), (6.2, 4.7), (7.1, 4.2), (8.0, 4.6), (8.9, 4.4),
                                    (9.6, 4.8), (5.8, 3.9), (7.6, 3.8))):
            d.append((x, y, x + 0.8, y + 0.7, "#FFF6D8" if i % 3 else "#F2D67E"))
        if 0.15 < ciclo < 0.6:
            d.append((mano[0] + 0.6, mano[1] - 0.5, mano[0] + 1.3, mano[1] + 0.1, "#FFF6D8"))

    def pose_bailar(self, p):
        t = self.te
        p["vista"] = "frente"
        p["by"] = -0.7 * abs(math.sin(2 * PI * t))
        p["bx"] = 0.5 * math.sin(PI * t)
        p["lift"] = [0.6 * max(0.0, math.sin(2 * PI * t + i * PI)) for i in range(4)]
        k = (math.sin(PI * t) + 1) / 2
        v = VISTAS["frente"]
        p["brazo_a"] = (lerp_rect(v["brazo_a"][0], (1, -2.5, 2.6, 3), k), ORANGE)
        p["brazo_b"] = (lerp_rect(v["brazo_b"][0], (11.4, -2.5, 13, 3), 1 - k), ORANGE)
        if t % 4 > 3.2:
            p["ojo_h"] = 0.6                                  # cierra los ojos disfrutando
        for i in range(3):
            f = (t * 0.45 + i / 3) % 1
            x = (13 + f * 3 if i % 2 == 0 else -1 - f * 3) + 0.6 * onda(t, 0.8, i)
            self.nota(p, x, 1 - f * 7, NOTAS[i])

    def pose_abanico(self, p):
        t = self.t
        p["vista"] = "frente"
        p["ojo_h"] = min(p["ojo_h"], 1.2)
        p["sy"] *= 0.96
        a = onda(t, 4.5)
        mano = (11.6, 1.2 + 0.4 * a, 13.4, 3.2 + 0.4 * a)
        p["brazo_b"] = (mano, ORANGE)
        cx = 12.5 + 0.9 * a
        for i in range(4):
            w = 1.0 + i * 0.9
            y = mano[1] - 0.6 - i * 0.6
            p["delante"].append((cx - w / 2, y - 0.6, cx + w / 2, y, ROJO if i % 2 else ORO))
        self.sudor(p, self.te)

    def pose_saludar(self, p):
        a = onda(self.te, 2.5)
        p["vista"] = "frente"
        p["brazo_b"] = (mover_rect((11.4, -2.5, 13, 3), 0.8 * a, 0), ORANGE)
        p["ojo_h"], p["ojo_w"], p["ojo"] = 0.6, 1.4, [0.0, -0.2]
        p["bx"] = 0.2 * a

    def pose_caricia(self, p):
        t = self.te
        p["vista"] = "frente"
        p["ojo_h"], p["ojo_w"], p["ojo"] = 0.5, 1.5, [0.0, -0.2]
        p["bx"] = 0.25 * onda(t, 6)
        p["sy"] *= 1 + 0.04 * onda(t, 3)
        self.brazos(p, -0.4 + 0.3 * onda(t, 6), -0.4 + 0.3 * onda(t, 6, PI))
        for k in range(3):
            f = (t * 0.8 + k / 3) % 1
            self.corazon(p, 7 + (k - 1) * 4 + 0.5 * onda(t, 1, k) - 0.7, -f * 7, 0.3 + 0.15 * f)

    def pose_cafe(self, p):
        """Se lleva la taza a la boca, sorbe con los ojos cerrados y la baja; sale vapor."""
        ciclo = (self.te % 2.4) / 2.4
        if ciclo < 0.25:
            k = self.suave(ciclo / 0.25)
        elif ciclo < 0.65:
            k = 1.0
        elif ciclo < 0.85:
            k = 1 - self.suave((ciclo - 0.65) / 0.2)
        else:
            k = 0.0
        p["vista"], p["mira"] = "3/4", self.dir
        mano = lerp_rect((12, 4, 14, 6), (11, 2.2, 13, 4.2), k)
        p["brazo_b"] = (mano, ORANGE)
        if 0.25 <= ciclo < 0.65:
            p["ojo_h"] = 0.5
        x0, y0 = mano[2] - 0.2, mano[1] - 0.4
        p["delante"] += [(x0, y0, x0 + 1.8, y0 + 2.0, TAZA), (x0 + 0.2, y0, x0 + 1.6, y0 + 0.35, CAFE_C),
                         (x0 + 1.8, y0 + 0.5, x0 + 2.3, y0 + 1.4, TAZA)]
        for i in range(3):
            f = (self.t * 0.9 + i / 3) % 1
            vx = x0 + 0.7 + 0.4 * onda(self.t, 1.2, i * 2)
            p["delante"].append((vx, y0 - 0.6 - f * 3, vx + 0.35, y0 - 0.25 - f * 3, "#E8E6E1"))

    def pose_caja(self, p):
        """Aparece una caja, se mete de un salto, se asoma a ratos y sale de golpe: ¡Bu!"""
        te, t, T = self.te, self.t, max(self.t_total, 3.0)
        p["vista"] = "frente"
        g = self.suave(te / 0.4) if te < T - 0.4 else 1 - self.suave((te - (T - 0.4)) / 0.4)
        if te < 0.4:
            by = 0.0
        elif te < 1.0:                                        # salta dentro
            k = (te - 0.4) / 0.6
            by = 6 * k * k - 4 * math.sin(PI * k)
        elif te < T - 0.9:                                    # dentro; se asoma a ratos
            f = ((te - 1.0) % 2.6) / 2.6
            asoma = self.suave((f - 0.3) / 0.15) * (1 - self.suave((f - 0.75) / 0.15))
            by = 6 - 6 * asoma
            p["ojo"] = [0.35 * onda(t, 0.5), 0.0]
        else:                                                 # sale de un salto
            k = min(1.0, (te - (T - 0.9)) / 0.5)
            by = lerp(6, 0, k) - 5 * math.sin(PI * k)
            p["ojo_h"] = 2.5
            if k < 1:
                p["brazo_a"] = ((1, -2.5, 2.6, 3), ORANGE)
                p["brazo_b"] = ((11.4, -2.5, 13, 3), ORANGE)
        p["by"] = by
        if g > 0.02:
            def Y(y):
                return 9 - (9 - y) * g
            bx = 0.12 * onda(t, 9) if 1.0 < te < T - 0.9 and onda(t, 0.4) > 0.8 else 0.0   # tiembla a ratos
            p["delante"] += [(1 + bx, Y(3), 13 + bx, 9, CARTON), (1 + bx, Y(3), 2 + bx, 9, CARTON_OSC),
                             (6.6 + bx, Y(3), 7.4 + bx, Y(5.5), "#E8D9B5"),
                             (-0.6 + bx, Y(2.2), 4.2 + bx, Y(3), CARTON_CLARO),
                             (9.8 + bx, Y(2.2), 14.6 + bx, Y(3), CARTON_CLARO)]

    def pose_galleta(self, p):
        """Le cae una galleta, la coge al vuelo y se la come en tres bocados."""
        te, t = self.te, self.t
        p["vista"] = "frente"
        v = VISTAS["frente"]
        if te < 0.9:
            k = min(1.0, te / 0.5)
            p["brazo_a"] = (lerp_rect(v["brazo_a"][0], (1, -2.5, 2.6, 3), k), ORANGE)
            p["brazo_b"] = (lerp_rect(v["brazo_b"][0], (11.4, -2.5, 13, 3), k), ORANGE)
            cx, cy, tam = 7.0, lerp(-14, -1.5, (te / 0.9) ** 2), 1.0
            p["ojo"], p["ojo_h"] = [0.0, -0.4], 2.4
        else:
            p["brazo_a"] = ((4, 3.6, 6, 5.6), ORANGE)
            p["brazo_b"] = ((8, 3.6, 10, 5.6), ORANGE)
            mordiscos = [1.6, 2.6, 3.6]
            hechos = sum(te >= b for b in mordiscos)
            cx, cy, tam = 7.0, 4.3, 1.0 - 0.3 * hechos
            for b in mordiscos:
                if 0 <= te - b < 0.25:
                    p["sy"] *= 0.93
                if 0 <= te - b < 0.6:                         # migas
                    f = (te - b) / 0.6
                    for j, dx in enumerate((-1.2, 0.4, 1.4)):
                        p["delante"].append((cx + dx * (1 + f), 5 + f * 4 + j * 0.3, cx + dx * (1 + f) + 0.35,
                                             5.35 + f * 4 + j * 0.3, GALLETA))
            if hechos:
                p["ojo_h"], p["ojo_w"] = 0.6, 1.4
            if te > 3.9:
                self.corazon(p, 9.5, 1 - (te - 3.9) * 5, 0.35)
        if tam > 0.05:
            r = 1.9 * tam
            p["delante"] += [(cx - r, cy - r * 0.6, cx + r, cy + r * 0.6, GALLETA),
                             (cx - r * 0.6, cy - r, cx + r * 0.6, cy + r, GALLETA)]
            for dx, dy in ((-0.7, -0.4), (0.5, 0.3), (-0.2, 0.7), (0.8, -0.6)):
                if abs(dx) < r * 0.8 and abs(dy) < r * 0.8:
                    p["delante"].append((cx + dx, cy + dy, cx + dx + 0.35, cy + dy + 0.35, CHIPS))
        p["ojo"][0] += 0.0 * t

    def pose_tarta(self, p):
        """Tarta con velas: coge aire, sopla, se apagan y sale confeti."""
        te, t = self.te, self.t
        p["vista"] = "frente"
        if 1.0 <= te < 2.0:
            k = te - 1.0
            p["sy"] *= 1 + 0.12 * k
            p["sx"] *= 1 - 0.05 * k
        elif 2.0 <= te < 2.6:
            p["sx"] *= 1.12
            p["sy"] *= 0.92
            p["ojo_h"] = 0.6
        elif te >= 2.6:
            p["ojo_h"], p["ojo_w"] = 0.6, 1.4
            if te > 2.8:
                p["brazo_a"] = ((1, -2.5, 2.6, 3), ORANGE)
                p["brazo_b"] = ((11.4, -2.5, 13, 3), ORANGE)
        d = p["delante"]
        d += [(1.5, 8.6, 12.5, 9, GRIS_CLARO), (2.5, 5.5, 11.5, 8.6, BLANCO), (2.3, 5.0, 11.7, 5.8, "#F7A1C4")]
        d += [(x, 5.8, x + 0.6, 6.5, "#F7A1C4") for x in (3.2, 5.6, 8.1, 10.4)]
        for i, x in enumerate((4.5, 7.0, 9.5)):
            d.append((x, 3.4, x + 0.5, 5.0, NOTAS[i]))
            if te < 2.6:                                      # llamas que tiemblan
                fx = 0.1 * onda(t, 9, x)
                d += [(x - 0.05 + fx, 2.3, x + 0.55 + fx, 3.3, "#FFB627"), (x + 0.1 + fx, 2.8, x + 0.4 + fx, 3.3, CHISPA)]
            elif te < 3.6:                                    # humito
                f = te - 2.6
                d.append((x + 0.1 + 0.3 * onda(t, 2, x), 2.8 - f * 3, x + 0.45 + 0.3 * onda(t, 2, x), 3.15 - f * 3, GRIS_CLARO))
        if te >= 2.6:                                         # confeti
            f = te - 2.6
            for i in range(14):
                a = 2 * PI * i / 14
                x = 7 + math.cos(a) * 7 * f
                y = 1 + math.sin(a) * 5 * f - 6 * f + 6 * f * f
                if y < 9:
                    d.append((x, y, x + 0.45, y + 0.45, (NOTAS + [ARO])[i % 4]))

    def pose_bostezo(self, p):
        k = math.sin(PI * min(1.0, self.te / 2.2))
        p["vista"] = "frente"
        p["sy"] *= 1 + 0.15 * k
        p["sx"] *= 1 - 0.06 * k
        p["ojo_h"] = max(0.3, 2 - 1.7 * k)
        v = VISTAS["frente"]
        p["brazo_a"] = (lerp_rect(v["brazo_a"][0], (1, -2.5, 2.6, 3), k), ORANGE)
        p["brazo_b"] = (lerp_rect(v["brazo_b"][0], (11.4, -2.5, 13, 3), k), ORANGE)

    # ---------- modo araña ----------
    def mano(self):
        """Dónde está en pantalla la mano que sujeta el hilo."""
        return self.centro_en_pantalla((MANO_ARRIBA[0] + MANO_ARRIBA[2]) / 2, MANO_ARRIBA[1])

    def poner_mano_en(self, hx, hy):
        mx, my = self.mano()
        self.x += hx - mx
        self.y += hy - my

    def empezar_telarana(self, objetivo=None):
        if self.arrastre is not None or self.estado in ("telarana", "colgando"):
            return
        if self.superficie is None:                         # en el aire: otra telaraña sin tocar el suelo
            self.telarana_aerea()
            return
        if self.superficie == "techo":
            self.empezar_colgarse()
            return
        if self.superficie == "pared_izq":
            self.dir = 1
        elif self.superficie == "pared_der":
            self.dir = -1
        self.giro = 0.0
        self.mira, self.vista = self.dir, "3/4"
        cx, _ = self.centro_en_pantalla()
        ax = cx + self.dir * random.uniform(220, 420)
        if not self.left + 30 < ax < self.right - 30 and self.superficie in PISOS:
            self.dir = self.mira = -self.dir
            ax = cx + self.dir * random.uniform(220, 420)
        ax = max(self.left + 30.0, min(ax, self.right - 30.0))
        if self.superficie not in PISOS:                    # desde la pared: se pone de pie en el aire
            self.recolocar_de_pie()
        self.cuerda = {"ax": ax, "ay": float(self.top), "fase": "dispara", "k": 0.0}
        if objetivo:                                        # hilo al borde de una ventana para subirse
            self.dir = self.mira = 1 if objetivo[0] >= cx else -1
            self.cuerda.update(ax=float(objetivo[0]), ay=float(objetivo[1]), subir=True)
        self.estado, self.te = "telarana", 0.0
        self.encadenar = 0 if objetivo else random.choice((0, 1, 1, 2, 2, 3))
        self.hablar(random.choice(["¡Lanzatelarañas!", "¡Modo araña activado!", "¡Allá voy!"]))

    def telarana_aerea(self):
        """Lanza otra telaraña en pleno vuelo, sin perder la velocidad que lleva."""
        cx, cy = self.centro_en_pantalla()
        if self.vx:
            self.dir = 1 if self.vx > 0 else -1
        ax = cx + self.dir * random.uniform(200, 380)
        if not self.left + 30 < ax < self.right - 30 or cy - self.top < 120:
            self.encadenar = 0                              # no hay techo por delante: que caiga
            return False
        self.mira, self.vista, self.giro = self.dir, "3/4", 0.0
        self.cuerda = {"ax": ax, "ay": float(self.top), "fase": "dispara", "k": 0.0, "aire": True}
        self.estado, self.te = "telarana", 0.0
        if random.random() < 0.4:
            self.hablar(random.choice(["¡Y otra!", "¡Thwip!", "¡Sin tocar el suelo!"]))
        return True

    def paso_telarana(self, dt):
        cu = self.cuerda
        ax, ay = cu["ax"], cu["ay"]
        if cu["fase"] == "dispara":                          # el hilo sale disparado hasta el techo
            cu["k"] = min(1.0, cu["k"] + dt / 0.25)
            if cu.get("aire"):                               # mientras sale el hilo, sigue volando
                self.vy += GRAVEDAD * dt
                self.x += self.vx * dt
                self.y += self.vy * dt
            hx, hy = self.mano()
            self.linea = (hx, hy, lerp(hx, ax, cu["k"]), lerp(hy, ay, cu["k"]))
            if cu["k"] >= 1:
                if self.superficie is not None:
                    self.recolocar_de_pie()
                if cu.get("subir"):
                    cu["fase"] = "subir"
                    return
                hx, hy = self.mano()
                largo = math.hypot(hx - ax, hy - ay)
                th = math.atan2(hx - ax, hy - ay)
                if cu.get("aire"):                           # conserva la velocidad con la que iba
                    w = (self.vx * math.cos(th) - self.vy * math.sin(th)) / largo
                    w, recoger = self.dir * max(self.dir * w, 1.4), largo * 0.08
                else:
                    w, recoger = self.dir * 1.9, largo * 0.2  # recoge hilo: le levanta del suelo
                cu.update(fase="columpio", L=largo, recoger=recoger, th=th, w=w)
            return
        if cu["fase"] == "subir":                            # recoge hilo hasta el borde de la ventana
            hx, hy = self.mano()
            d = math.hypot(ax - hx, ay - hy)
            paso = min(d, 560 * dt)
            if d > 1:
                self.poner_mano_en(hx + (ax - hx) / d * paso, hy + (ay - hy) / d * paso)
            self.linea = (*self.mano(), ax, ay)
            if d < 14 or self.te > 4:
                self.cuerda, self.linea = None, None
                self.estado = "andar"
                altura = (self.y + SZ) - ay + 45                    # los pies tienen que pasar del borde
                self.vx, self.vy = self.dir * 90.0, -math.sqrt(2 * GRAVEDAD * max(altura, 40.0))
            return
        tirón = min(cu["recoger"], 700 * dt)
        cu["recoger"] -= tirón
        cu["L"] -= tirón
        # péndulo: θ'' = -(g/L)·sin θ
        cu["w"] -= GRAVEDAD / cu["L"] * math.sin(cu["th"]) * dt
        cu["th"] += cu["w"] * dt
        hx, hy = ax + cu["L"] * math.sin(cu["th"]), ay + cu["L"] * math.cos(cu["th"])
        self.poner_mano_en(hx, hy)
        if self.y > self.bottom - SZ:                        # rozaría el suelo: acorta el hilo
            cu["L"] -= self.y - (self.bottom - SZ)
            self.y = float(self.bottom - SZ)
        self.linea = (*self.mano(), ax, ay)
        xmin, xmax, _, _ = self.limites()
        suelta = ((self.dir * cu["th"] > 0.6 and self.dir * cu["w"] > 0) or self.te > 5
                  or not xmin < self.x < xmax)
        if suelta:                                           # se suelta y sale volando
            self.vx = cu["L"] * cu["w"] * math.cos(cu["th"])
            self.vy = -cu["L"] * cu["w"] * math.sin(cu["th"])
            self.x = max(xmin + 1, min(self.x, xmax - 1))
            self.cuerda, self.linea = None, None
            self.estado = "andar"
            self.hablar(random.choice(["¡Wiiii!", "¡Yuhuuu!", "¡Ni Tarzán!"]))

    def empezar_colgarse(self):
        self.estado, self.te, self.fase_colgar = "colgando", 0.0, "baja"
        self.objetivo_colgar = random.uniform(140, max(160, min(420, (self.bottom - self.top) * 0.45)))
        self.t_estado = random.uniform(2.5, 5.0)
        self.hablar(random.choice(["Colgado como una araña.", "¡Modo araña activado!",
                                   "¿Qué tal se ve desde aquí abajo?"]))

    def paso_colgar(self, dt):
        if self.fase_colgar == "baja":
            self.colgado = min(self.objetivo_colgar, self.colgado + 170 * dt)
            if self.colgado >= self.objetivo_colgar:
                self.fase_colgar = "quieto"
        elif self.fase_colgar == "quieto":
            self.t_estado -= dt
            if self.t_estado <= 0:
                self.fase_colgar = "sube"
        else:
            self.colgado = max(0.0, self.colgado - 130 * dt)
            if self.colgado <= 0:
                self.fase_colgar, self.estado = None, "andar"
        self.pegar()
        pie_x, pie_y = self.centro_en_pantalla(7, 9)
        self.linea = (pie_x, float(self.top), pie_x, pie_y)

    def bucle(self):
        try:
            self.fotograma()
        except Exception:                                # un fallo no debe dejar a Clawd parado: se apunta y sigue
            self.registrar_error(*sys.exc_info())
        if not self.cerrado:
            self.root.after(max(1, int((getattr(self, "proximo", 0) - time.perf_counter()) * 1000)), self.bucle)

    def fotograma(self):
        ahora = time.perf_counter()
        dt = min(ahora - self.ultimo, 0.05)
        self.ultimo = ahora
        # el siguiente fotograma, a su hora exacta (60 por segundo), y no "16 ms después de acabar este"
        self.proximo = max(getattr(self, "proximo", ahora) + FOTOGRAMA, ahora + 0.002)
        self.sondear_sistema(ahora)
        if self.bandeja and self.bandeja.clic_pendiente:
            self.bandeja.clic_pendiente = False
            self.abrir_menu_bandeja()
            if self.cerrado:
                return
        visible = not (self.var_escondido.get() or
                       (self.pantalla_completa and self.cfg["esconder_pantalla_completa"]))
        if visible != self.visible:
            self.visible = visible
            if visible:
                self.root.deiconify()
                self.root.attributes("-topmost", True)
            else:
                self.root.withdraw()
                self.bocadillo.withdraw()
                self.hilo.mostrar(None)
        if visible:
            self.avanzar(dt)
            self.hilo.mostrar(self.linea)
            self.origen = (round(self.x + self.desliz[0]) - self.left, round(self.y + self.desliz[1]) - self.top)
            self.dibujar(self.pose())
            self.colocar_bocadillo()

    def sondear_sistema(self, ahora):
        """Ratón cada fotograma; ventanas cada poco; inactividad, app, CPU y pantalla completa cada segundo."""
        try:
            self.raton_antes, self.raton = self.raton, so.cursor()
            self.plataformas_frescas = False
            if ahora >= self.t_sondeo_ventanas:
                self.t_sondeo_ventanas = ahora + (0.06 if self.superficie == "ventana" else 0.25)
                self.plataformas = (so.plataformas(so.ventanas_visibles(os.getpid()), self.top)
                                    if self.cfg["ventanas"] else [])
                self.plataformas_frescas = True
            if ahora >= self.t_sondeo_pc:
                self.t_sondeo_pc = ahora + 1.0
                self.inactivo = so.segundos_inactivo()
                exe, titulo, hwnd = so.app_en_primer_plano()
                cat = so.categoria_app(exe, titulo)
                if cat != self.app_cat:
                    self.app_cat, self.app_cat_t, self.app_cat_visto = cat, 0.0, False
                self.pantalla_completa = so.pantalla_completa(hwnd) and exe not in ("python.exe", "pythonw.exe")
                self.cpu = 0.7 * self.cpu + 0.3 * self.medidor_cpu.uso()
        except OSError:
            pass

    def girar(self):
        self.dir *= -1
        self.giro = 0.4

    def saltar(self):
        if self.arrastre is not None:
            return
        if self.superficie in PISOS and self.preparar_salto <= 0:
            self.cambiar("andar")
            self.preparar_salto = 0.12
        elif self.superficie is not None and self.superficie not in PISOS:
            self.soltarse(250.0)

    def hablar(self, frase=None):
        if self.estado != "dormir":
            self.botecito = 0.3
        if not self.cfg["textos"] or not self.visible:
            return
        if not frase:
            pool = FRASES + FRASES_DISFRAZ.get(self.disfraz, []) * 3 + FRASES_TEMPORADA.get(self.temporada(), []) * 2
            if self.cfg["reaccionar_apps"]:
                pool += FRASES_APP.get(self.app_cat, [])
            frase = random.choice(pool)
        self.texto.config(text=frase)
        self.bocadillo.deiconify()
        self.colocar_bocadillo()
        if self.ocultar_id:
            self.root.after_cancel(self.ocultar_id)
        self.ocultar_id = self.root.after(4500, self.bocadillo.withdraw)

    def programar_charla(self):
        def charla():
            if self.estado != "dormir" and not self.pausado:
                self.hablar()
            self.programar_charla()
        self.root.after(random.randint(20_000, 60_000), charla)

    def colocar_bocadillo(self):
        if self.bocadillo.state() == "withdrawn":
            return
        bw, bh = self.bocadillo.winfo_reqwidth(), self.bocadillo.winfo_reqheight()
        cx, cy = self.centro_en_pantalla()
        bx = int(cx - bw / 2)
        by = int(cy + 7 * PX) if self.superficie == "techo" else int(cy - 6 * PX - bh)
        bx = max(self.left, min(bx, self.right - bw))
        by = max(self.top, min(by, self.bottom - bh))
        self.bocadillo.geometry(f"+{bx}+{by}")

    # ---------- ratón ----------
    def coger(self, e):
        self.arrastre = {"x0": e.x_root, "y0": e.y_root, "suelto": False, "antes": self.estado}

    def mover(self, e):
        a = self.arrastre
        if a is None:
            return
        if not a["suelto"]:                                  # solo se despega si de verdad lo arrastras
            if abs(e.x_root - a["x0"]) < 4 and abs(e.y_root - a["y0"]) < 4:
                return
            self.recolocar_de_pie()
            self.cuerda, self.encadenar = None, 0
            self.vel_arrastre = 0.0
            a.update(suelto=True, dx=e.x_root - self.x, dy=e.y_root - self.y)
            self.historial = [(time.perf_counter(), self.x, self.y)]
            self.estado = "andar"
            self.vx = self.vy = 0.0
            self.preparar_salto = 0.0
            self.dormido_cayendo = False
        ahora = time.perf_counter()
        x_nuevo = float(e.x_root - a["dx"])
        t_antes, x_antes, _ = self.historial[-1]
        if ahora - t_antes > 0.001:
            self.vel_arrastre = 0.6 * self.vel_arrastre + 0.4 * (x_nuevo - x_antes) / (ahora - t_antes)
        self.x, self.y = x_nuevo, float(e.y_root - a["dy"])
        self.historial = (self.historial + [(ahora, self.x, self.y)])[-8:]

    def soltar(self, e):
        a, self.arrastre = self.arrastre, None
        if a is None:
            return
        if not a["suelto"]:                                  # clic sin arrastrar: habla
            if a["antes"] == "dormir":
                self.hablar("¡Eh! Estaba durmiendo…")
                self.cambiar("andar")
            else:
                self.hablar()
            return
        self.vx = self.vy = 0.0
        ahora = time.perf_counter()
        recientes = [h for h in self.historial if ahora - h[0] < 0.1]    # solo los últimos 100 ms
        if len(recientes) >= 2 and ahora - recientes[-1][0] < 0.06:      # si lo paraste antes de soltar, cae sin más
            (t0, xa, ya), (t1, xb, yb) = recientes[0], recientes[-1]
            if t1 - t0 > 0.005:                                          # lo lanza con la velocidad del ratón
                self.vx = max(-2000.0, min(2000.0, (xb - xa) / (t1 - t0)))
                self.vy = max(-2000.0, min(2000.0, (yb - ya) / (t1 - t0)))
        if self.vx:
            self.dir = 1 if self.vx > 0 else -1


if __name__ == "__main__":
    if not so.instancia_unica():                         # ya hay un Clawd abierto
        sys.exit(0)
    so.reloj_preciso()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # para que coincidan píxeles de tk y de Windows
    except (AttributeError, OSError):
        pass
    Clawd().root.mainloop()
