"""Lo que el hilo de trabajo le pide al usuario sin salir de la pantalla.

Los comandos corren en un hilo aparte (pantalla.py); cuando necesitan algo del
usuario, lo piden aquí y esperan la respuesta:
- elegir(): el selector (Sí / No, a qué conectarse) aparece en lugar del prompt.
- preguntar(): el prompt cambia (la IP, las líneas de un .PROGRAM).
- en_area(vista): el jog y el editor se dibujan en la parte izquierda, debajo de la
  franja, en lugar de la salida y el prompt. La franja y el panel siguen a la vista.

La vista de en_area cumple vistas.Vista (jog.py, editor/): contenedor(), teclas(),
foco(), estilo(), banda() -> EstadoBanda | None, al_abrir(), al_cerrar(), correr() y
el atributo al_terminar, que asigna la pantalla.

Dialogos es una parte de Pantalla (la usa como clase base): comparte su app, su
prompt y el estado _selector, _pregunta y _vista, que el layout y las teclas leen.
"""

import threading

from prompt_toolkit.styles import merge_styles

from ..vistas import Vista
from .selector import Selector


class Dialogos:
    def _en_el_bucle(self, funcion):
        loop = self.app.loop
        if loop is not None and self.app.is_running:
            loop.call_soon_threadsafe(funcion)

    def elegir(self, pregunta, opciones, inicial=0):
        listo, caja = threading.Event(), {}
        self._selector = (Selector(pregunta, opciones, inicial), listo, caja)
        self.app.invalidate()
        listo.wait()
        return caja.get("r")

    def _responder_selector(self, valor):
        _, listo, caja = self._selector
        caja["r"] = valor
        self._selector = None
        listo.set()

    def preguntar(self, texto):
        """El prompt cambia a 'texto' y devuelve lo que se escriba (None si Ctrl+C)."""
        listo, caja = threading.Event(), {}
        self._pregunta = (texto, listo, caja)
        self.app.invalidate()
        listo.wait()
        return caja.get("r")

    def _responder_pregunta(self, texto):
        _, listo, caja = self._pregunta
        caja["r"] = texto
        self._pregunta = None
        listo.set()

    def en_area(self, vista):
        """Muestra 'vista' en el área izquierda, debajo de la franja, y espera a que se
        cierre (vista.al_terminar(resultado)). Se llama desde el hilo de trabajo.
        Devuelve el resultado con que se cerró (None con Ctrl+C si la vista no lo atiende)."""
        if not isinstance(vista, Vista):
            raise TypeError(f"{type(vista).__name__} no cumple el contrato vistas.Vista")
        if not self.app.is_running:
            return vista.correr()
        listo, caja = threading.Event(), {}

        def terminar(resultado=None):
            if caja.get("cerrando"):
                return
            caja["cerrando"], caja["r"] = True, resultado
            self._en_el_bucle(cerrar)

        def cerrar():
            # Solo quitar la vista: al_cerrar (que puede tardar, p. ej. el jog para sus
            # hilos y al robot) corre después en el hilo de trabajo, no en el bucle
            try:
                self._vista = None
                self.app.layout.focus(self._prompt_control)
                self.app.invalidate()
            finally:
                listo.set()

        def abrir():
            try:
                vista.al_terminar = terminar
                contenedor = vista.contenedor()
                teclas = vista.teclas()
                estilo = vista.estilo()
                estilo = merge_styles([self._estilo_base, estilo]) if estilo else self._estilo_base
                self._vista = (vista, contenedor, teclas, estilo, listo, caja)
                foco = vista.foco()
                try:
                    self.app.layout.focus(foco if foco is not None else contenedor)
                except ValueError:   # nada enfocable: que el prompt escondido no reciba teclas
                    self.app.layout.focus(self._ancla)
                vista.al_abrir()
                caja["abierta"] = True
                self.app.invalidate()
            except BaseException as e:  # noqa: BLE001 - se relanza en el hilo de trabajo
                caja["e"], caja["cerrando"] = e, True
                self._vista = None
                self.app.layout.focus(self._prompt_control)
                listo.set()

        self._en_el_bucle(abrir)
        listo.wait()
        # La vista ya salió del área: lo que tarde al_cerrar no congela la pantalla
        if caja.get("abierta"):
            try:
                vista.al_cerrar()
            except Exception as e:  # noqa: BLE001 - se relanza abajo
                caja.setdefault("e", e)
        if "e" in caja:
            raise caja["e"]
        return caja.get("r")

    def _soltar_vista(self):
        """La pantalla se cerró con una vista abierta: que el hilo que la espera siga."""
        if self._vista is not None:
            _, _, _, _, listo, _ = self._vista
            self._vista = None
            listo.set()
