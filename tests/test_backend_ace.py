"""BackendAce con un robot falso: cómo traduce cada línea en llamadas a AceRobot."""


def test_conecta_con_el_offset(backend_ace, robot_falso):
    assert robot_falso[0].port_offset == 1020
    assert "ACE EMU 127.0.0.1:1020" in backend_ace.estado_corto()
    assert "vel:50%" in backend_ace.estado_corto()


def test_comando_de_monitor_va_tal_cual(backend_ace, robot_falso):
    r = backend_ace.ejecutar("WHERE")
    assert r.ok
    assert robot_falso[0].enviados[-1] == "WHERE"


def test_do_espera_y_devuelve_la_pose(backend_ace, robot_falso):
    r = backend_ace.ejecutar("DO MOVE p2")
    assert r.ok and r.tipo == "movimiento"
    assert "do MOVE p2" in robot_falso[0].enviados
    assert "X=  260.000" in r.texto


def test_instruccion_sin_do_se_manda_como_do(backend_ace, robot_falso):
    r = backend_ace.ejecutar("OPENI")
    assert r.ok
    assert "do OPENI" in robot_falso[0].enviados
    assert "enviado como DO OPENI" in r.texto


def test_error_de_vplus(backend_ace):
    r = backend_ace.ejecutar("MOVE TRANS(9999,0,0)")
    assert not r.ok
    assert "-610" in r.texto


def test_error_del_monitor_con_asteriscos(backend_ace):
    r = backend_ace.ejecutar("FOO")
    assert not r.ok and r.texto == "*Unknown command*"


def test_execute_espera_al_programa(backend_ace):
    r = backend_ace.ejecutar("EXECUTE pick")
    assert r.ok and "Programa pick terminado" in r.texto


def test_execute_con_error(backend_ace, robot_falso):
    robot_falso[0].error = -610
    r = backend_ace.ejecutar("EXECUTE pick")
    assert not r.ok and "-610" in r.texto


def test_programa_escrito_en_la_consola_va_al_controlador(backend_ace, robot_falso):
    r = backend_ace.ejecutar(".PROGRAM x()\n    MOVE p1\n.END")
    assert r.ok and "guardado en el controlador" in r.texto
    assert robot_falso[0].programas["x"][1] == "    MOVE p1"


def test_programa_con_error_escrito_en_la_consola(backend_ace):
    r = backend_ace.ejecutar(".PROGRAM x()\n    MOVE (\n.END")
    assert not r.ok and "línea 2" in r.texto


def test_velocidad_y_parar(backend_ace, robot_falso):
    backend_ace.poner_velocidad(20)
    assert "vel:20%" in backend_ace.estado_corto()
    backend_ace.detener()
    assert robot_falso[0].enviados[-1] == "abort 0"


def test_cerrar(backend_ace, robot_falso):
    backend_ace.cerrar()
    assert robot_falso[0].cerrado


def test_programas_del_proyecto(backend_ace):
    assert backend_ace.modulos() == {"program0": ["program0"]}
    assert backend_ace.leer_programa("program0")[0] == ".PROGRAM program0()"
    assert backend_ace.leer_programa("noexiste") is None


def test_guardar_programa_con_error(backend_ace):
    errores = backend_ace.guardar_programa([".PROGRAM nuevo()", "    x = 1", "    MOVE (", ".END"], modulo="nuevo")
    assert errores == [3]
    assert backend_ace.modulos()["nuevo"] == ["nuevo"]


def test_execute_recupera_el_robot_al_terminar(backend_ace, robot_falso):
    robot = robot_falso[0]
    backend_ace.ejecutar("EXECUTE programa1")
    assert robot.enviados[-1] == "take_robot"


def test_cerrar_detiene_el_hilo_de_la_barra(backend_ace, robot_falso):
    assert backend_ace._vigia.is_alive()
    backend_ace.cerrar()
    assert not backend_ace._vigia.is_alive()
    assert robot_falso[0].cerrado
