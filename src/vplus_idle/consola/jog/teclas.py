"""Las teclas del jog: teclas(jog) traduce cada una a un método del Jog. También los
nombres de los ejes de mundo, que usan el dibujo, la franja y los mensajes."""

from prompt_toolkit.key_binding import KeyBindings

# Mundo: tecla -> (eje, signo)
TECLAS_MUNDO = {
    "right": ("dx", 1), "left": ("dx", -1),
    "up": ("dy", 1), "down": ("dy", -1),
    "pageup": ("dz", 1), "pagedown": ("dz", -1),
    ".": ("droll", 1), ",": ("droll", -1),
}
NOMBRE_EJE = {"dx": "X", "dy": "Y", "dz": "Z", "droll": "giro"}


def nombre_eje(eje):
    return f"J{eje[1:]}" if eje.startswith("j") else NOMBRE_EJE[eje]


def flecha(eje, signo) -> str:
    """La tecla de mundo que mueve `eje` en `signo`, como se escribe en pantalla."""
    for tecla, (e, s) in TECLAS_MUNDO.items():
        if (e, s) == (eje, signo):
            return {"right": "→", "left": "←", "up": "↑", "down": "↓",
                    "pageup": "PgUp", "pagedown": "PgDn"}.get(tecla, tecla)
    return ""


def teclas(jog):
    kb = KeyBindings()

    for tecla, (eje, signo) in TECLAS_MUNDO.items():
        @kb.add(tecla)
        def _tecla(event, tecla=tecla, eje=eje, signo=signo):
            if not jog.articular:
                jog.pulsar(eje, signo)
            # articular: ↑/↓ recorren las articulaciones (J1 arriba) y ←/→ mueven la elegida
            elif tecla in ("right", "pageup"):
                jog.pulsar(f"j{jog.junta}", 1)
            elif tecla in ("left", "pagedown"):
                jog.pulsar(f"j{jog.junta}", -1)
            elif tecla in ("up", "down"):
                jog.elegir_junta(jog.junta + (1 if tecla == "down" else -1))

    for n in range(1, 10):
        @kb.add(str(n))
        def _numero(event, n=n):
            if jog.articular:
                jog.elegir_junta(n)

    @kb.add("+")
    @kb.add("=")
    def _mas(event):
        jog.cambiar_nivel(1)

    @kb.add("-")
    def _menos(event):
        jog.cambiar_nivel(-1)

    @kb.add(" ")
    def _parar(event):
        jog.soltar()

    @kb.add("m")
    def _modo(event):
        jog.cambiar_modo()

    @kb.add("tab")
    def _sistema(event):
        jog.cambiar_sistema()

    @kb.add("escape", eager=True)
    @kb.add("q")
    @kb.add("c-c")
    @kb.add("c-d")
    def _salir(event):
        jog.salir()

    return kb
