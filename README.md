<div align="center">

<img src="assets/icono.png" width="96" alt="Clawd">

# Clawd

**Una mascota pixelada que vive en tu escritorio de Windows.**
Pasea, trepa por las paredes, se cuelga de telarañas, se disfraza, juega contigo… y te habla.

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=flat-square&logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Sin dependencias](https://img.shields.io/badge/dependencias-ninguna-D97757?style=flat-square)
![60 fps](https://img.shields.io/badge/animaci%C3%B3n-60%20fps-F2C14E?style=flat-square)
![Licencia GPL v3](https://img.shields.io/badge/licencia-GPL%20v3-6BBF59?style=flat-square)

<img src="assets/demo.gif" width="420" alt="Clawd andando, programando, haciendo hula-hoop, bailando, haciendo ejercicio, tomando café, escondiéndose en una caja, comiendo una galleta, viendo una peli, disfrazándose y durmiendo">

</div>

---

## Qué hace

Clawd va a su aire: decide solo qué hacer, pero también reacciona a ti y a lo que pasa en tu PC.

### 🦀 Se mueve por toda la pantalla
- **Anda** por encima de la barra de tareas arrastrando las patas como un cangrejo, se gira con un saltito y mira a su alrededor.
- **Trepa** por los bordes de la pantalla y anda por el techo cabeza abajo.
- **Se sube a tus ventanas**: salta a las que están bajas y trepa con una telaraña a las altas. Si mueves la ventana, va encima; si la cierras, se cae.
- **Modo araña**: lanza telarañas al techo y se columpia, encadenando varias seguidas sin tocar el suelo. Desde el techo baja colgado de un hilo.
- **Lo puedes coger y lanzar**: rebota, y si choca fuerte contra una pared o el techo, se queda agarrado.

### 🎭 Hace cosas
| | |
|---|---|
| 💻 **Programa** | Saca el portátil y aporrea el teclado (y a ratos se para a pensar) |
| 🍿 **Ve pelis** | Se sienta con un cubo de palomitas |
| 🎵 **Baila** | Con notas musicales flotando |
| 🏋️ **Hace ejercicio** | Saltos de tijera en el suelo, flexiones en las paredes |
| 🌀 **Hula-hoop** | El aro gira de verdad alrededor de la cintura |
| 😴 **Duerme** | Con Z que suben… y si se duerme en el techo, se cae |
| 🪭 **Se abanica** | Cuando tu procesador va al límite |
| 👋 **Saluda** | Cuando vuelves después de un rato |

Y si saca el portátil o el aro **estando en el techo**, se le caen al suelo.

### 👒 Se disfraza
De vez en cuando aparece un **armario**, lo abre, rebusca (vuela ropa por todas partes) y sale disfrazado. Y según la fecha lleva su gorro de temporada.

<div align="center">
<img src="assets/galeria.png" width="100%" alt="Clawd de caballero, de pirata, de fiesta, con gorro de Papá Noel, con sombrero de bruja, de perfil, saludando y abanicándose">
</div>

| Disfraces | Gorros de temporada |
|---|---|
| 🎩 Caballero (chistera, bigote y monóculo) | 🎅 Navidad, del 1 de diciembre al 6 de enero |
| 🏴‍☠️ Pirata (pañuelo y parche) | 🧙 Halloween |
| 🥳 Fiesta (gorro de cumpleaños) | 🌙 Gorro de dormir por la noche |
| | 🎂 Tu cumpleaños, con tarta y velas incluidas |

### 🖱️ Reacciona a ti (a ratos, no siempre)
- Sigue el cursor con los ojos durante un rato.
- Si pasas el ratón despacio por encima, **le haces mimos** y le salen corazones.
- Si mueves el ratón muy rápido cerca de él, **se asusta y huye**… o **lo persigue** y salta a por él.

### 🧠 Se entera de lo que haces
| Si tienes abierto… | Clawd… |
|---|---|
| Un editor de código o un motor de juegos | saca el portátil y programa contigo |
| YouTube, Netflix, Twitch… | se sienta con palomitas |
| Spotify u otra música | se pone a bailar |
| Discord, WhatsApp, Telegram… | cotillea un poco |
| Un juego o un vídeo a pantalla completa | se esconde para no molestar |
| Nada durante 3 minutos | se queda dormido, y te saluda al volver |

### 🧸 Juguetes
Desde el clic derecho → **Juguetes**:
- **Pelota de playa** que rueda y rebota. Clawd la persigue y le da patadas, y tú también puedes cogerla y lanzarla.
- **Café**: se lo bebe a sorbos y luego va acelerado un rato.
- **Caja de cartón**: se mete dentro, se asoma… y sale de golpe. ¡Bu!
- **Galleta**: le cae del cielo y se la come en tres bocados.

### 💬 Habla
Cientos de frases que dependen de lo que esté haciendo, del disfraz que lleve, de la fecha, de la hora y de la app que tengas abierta.

---

## Instalación

### Opción fácil: descargar `Clawd.exe`

Descarga **`Clawd.exe`** de la [última versión](https://github.com/UnaPinyaMas/clawd-mascota/releases/latest) y ábrelo. No hace falta instalar nada.

> [!NOTE]
> Como el `.exe` no está firmado, la primera vez Windows puede mostrar *"Windows protegió su PC"*. Pulsa **Más información → Ejecutar de todas formas**.

Si pones un `frases.txt` en la misma carpeta que el `.exe`, Clawd usará tus frases.

### Opción para curiosos: desde el código

Necesitas **Windows 10 u 11** y **Python 3.9 o superior** (con tkinter, que viene incluido en el instalador oficial). No hay que instalar nada más.

```powershell
git clone https://github.com/UnaPinyaMas/clawd-mascota.git
cd clawd-mascota
pythonw clawd.pyw
```

O simplemente haz doble clic en `clawd.pyw`.

La primera vez se configura para **arrancar con Windows**; lo puedes quitar desde los ajustes. Si lo abres dos veces, solo queda uno.

## Controles

| Acción | Qué pasa |
|---|---|
| **Clic** sobre Clawd | Dice algo (o se despierta) |
| **Arrastrar** | Lo coges; al soltarlo sale lanzado con la velocidad del ratón |
| **Clic derecho** | Menú: hacer algo, juguetes, disfraces, ajustes |
| **Icono junto al reloj** | Ajustes rápidos, pausa y salir |

## Ajustes

Desde el icono de la bandeja o desde **clic derecho → Ajustes**:

- ⏸️ **Pausar** o **esconder** a Clawd
- 💬 Activar o quitar las **frases**
- 🖱️ **Reacciones al ratón**
- 🧠 **Reaccionar a lo que haces** (apps, inactividad, CPU)
- 🪟 **Subirse a las ventanas**
- 🎮 **Esconderse con pantalla completa**
- 👒 **Disfrazarse solo** (y gorros de temporada)
- ⚡ **Actividad**: tranquilo, normal o hiperactivo
- 🎂 **Tu cumpleaños**, para celebrarlo ese día
- 🚀 **Arrancar con Windows**

Los ajustes se guardan en `%APPDATA%\ClawdMascota\config.json`.

## Personalizar las frases

Abre [`frases.txt`](frases.txt) y añade o quita frases: **una por línea**. Las líneas que empiezan por `#` son comentarios. Reinicia Clawd y listo.

Las frases de cada actividad, disfraz, fecha y app están en las listas del principio de [`clawd.pyw`](clawd.pyw).

## Cómo funciona por dentro

```mermaid
flowchart LR
    T["⏱️ Cada fotograma<br/>(~60 fps)"] --> F["Física y decisiones<br/>andar, saltar, columpiarse,<br/>elegir actividad"]
    F --> P["Pose<br/>posición, estiramiento,<br/>brazos, ojos, patas"]
    P --> D["Dibujo<br/>rectángulos de colores,<br/>girados según la superficie"]
    W["🪟 Windows<br/>ventanas, ratón, app activa,<br/>inactividad, CPU"] --> F
```

- **Todo es código**: no hay imágenes. Cada fotograma se calcula una *pose* a partir del tiempo y se dibuja con rectángulos en una ventana transparente, por eso todo se mueve de forma continua.
- **Paredes y techo**: el dibujo se gira 90°, 180° o 270° según la superficie en la que esté.
- **Telarañas**: física de péndulo de verdad; al soltarse conserva la velocidad.
- **Windows**: todo con `ctypes` y la biblioteca estándar, sin paquetes externos.

| Archivo | Qué contiene |
|---|---|
| [`clawd.pyw`](clawd.pyw) | Clawd: animaciones, comportamiento, juguetes y menús |
| [`sistema.py`](sistema.py) | Lo que habla con Windows: ventanas, ratón, apps, bandeja, arranque |
| [`frases.txt`](frases.txt) | Frases generales, fáciles de editar |
| `clawd.ico` | Icono de la bandeja |

## Licencia

© 2026 Piña. Publicado bajo la [GNU GPL v3](LICENSE): puedes usarlo, modificarlo y compartirlo, siempre que lo que distribuyas basado en él también sea GPL y con su código abierto.

---

<div align="center">

Hecho con 🧡 y muchos cuadraditos naranjas.

</div>
