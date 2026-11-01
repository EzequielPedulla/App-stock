"""Leer y escribir montos: un error acá cambia plata (ej. '12.000' leído
como 12), por eso se prueba todo formato habitual."""
import pytest

from app.utils import monto, parse_monto, numero_monto, texto_monto


@pytest.mark.parametrize("texto, esperado", [
    ("12000", 12000), ("12.000", 12000), ("14.520", 14520), ("1.500", 1500),
    ("1.500.000", 1500000), ("12.000,50", 12000.5), ("1500,50", 1500.5),
    ("1500.50", 1500.5), ("1500.5", 1500.5), ("0.5", 0.5), ("0.500", 0.5),
    ("$ 12.000", 12000), (" 300 ", 300), ("12,5", 12.5), ("0", 0),
])
def test_parse_monto(texto, esperado):
    assert parse_monto(texto) == pytest.approx(esperado)


@pytest.mark.parametrize("texto", ["", "  ", None])
def test_parse_monto_vacio_es_none(texto):
    assert parse_monto(texto) is None


@pytest.mark.parametrize("texto", ["abc", "12a", "nan", "inf", "1,2,3", "--5"])
def test_parse_monto_invalido(texto):
    with pytest.raises(ValueError):
        parse_monto(texto)


def test_numero_monto_vacio_es_error():
    with pytest.raises(ValueError):
        numero_monto("")


@pytest.mark.parametrize("valor, esperado", [
    (0, "$0"), (500, "$500"), (12000, "$12.000"), (14520, "$14.520"),
    (1500.5, "$1.500,50"), (1234567.89, "$1.234.567,89"), (-30, "-$30"),
])
def test_monto_formato(valor, esperado):
    assert monto(valor) == esperado


@pytest.mark.parametrize("valor", [0, 1, 12000, 14520, 1500.5, 0.05, 999999.99])
def test_texto_monto_se_lee_igual(valor):
    # lo que se deja escrito en un campo se vuelve a leer como el mismo monto
    assert parse_monto(texto_monto(valor)) == pytest.approx(valor)


def test_texto_monto_sin_ceros_de_mas():
    assert texto_monto(14520) == "14520"
    assert texto_monto(14520.0) == "14520"
    assert texto_monto(1500.5) == "1500,50"


@pytest.mark.parametrize("valor", [0, 7, 1000, 12000, 14520, 1500.5, 1234567.89])
def test_lo_que_se_muestra_se_lee_igual(valor):
    # el cartel "$12.000" que ve la persona, si lo tipea, es 12000
    assert parse_monto(monto(valor)) == pytest.approx(valor)
