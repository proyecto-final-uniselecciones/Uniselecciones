"""Reglas de la instalación al programar un entrenamiento.

Una institución recién creada no tiene sedes: las sedes solo nacían al
programar un partido. Como el formulario del entrenador exigía elegir una de
una lista vacía, no se podía guardar ningún entrenamiento. Ahora la petición
admite el identificador de una sede ya registrada o el nombre de la
instalación, y la API la da de alta.

Estas pruebas fijan ese contrato para que no se pierda en un cambio futuro.
"""

from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from uniselecciones_api.api.routes.coach import TrainingCreateRequest


def _base(**extra):
    datos = {
        "id_seleccion": 1000003,
        "fecha_hora": (datetime.now() + timedelta(days=1)).isoformat(),
        "tipo": "Táctico",
        "duracion_min": 90,
    }
    datos.update(extra)
    return datos


def test_acepta_sede_registrada():
    """Con una sede existente se envía su identificador."""
    peticion = TrainingCreateRequest(**_base(id_sede=1000001))

    assert peticion.id_sede == 1000001
    assert peticion.sede is None


def test_acepta_nombre_de_instalacion():
    """Sin sedes registradas basta con escribir el nombre."""
    peticion = TrainingCreateRequest(**_base(sede="Gimnasio Universitario"))

    assert peticion.id_sede is None
    assert peticion.sede == "Gimnasio Universitario"


def test_normaliza_los_espacios_del_nombre():
    """El nombre se guarda sin espacios repetidos ni sobrantes."""
    peticion = TrainingCreateRequest(**_base(sede="  Cancha   Norte  "))

    assert peticion.sede == "Cancha Norte"


def test_rechaza_cuando_no_se_indica_instalacion():
    """Sin sede ni nombre la petición no es válida."""
    with pytest.raises(ValidationError) as error:
        TrainingCreateRequest(**_base())

    assert "instalación" in str(error.value).lower()


def test_rechaza_un_nombre_demasiado_corto():
    """Un nombre de una sola letra no identifica una instalación."""
    with pytest.raises(ValidationError):
        TrainingCreateRequest(**_base(sede="A"))


def test_rechaza_un_nombre_solo_de_espacios():
    """Los espacios en blanco no cuentan como nombre."""
    with pytest.raises(ValidationError):
        TrainingCreateRequest(**_base(sede="   "))


def test_sigue_validando_la_duracion():
    """Las demás reglas del formulario no cambiaron."""
    with pytest.raises(ValidationError):
        TrainingCreateRequest(**_base(sede="Cancha Norte", duracion_min=0))
