"""Testy dla klasy customer

Zalozone reguly (model ich obecnie nie definiuje poza unikalnoscia name):
  name, city : tekst 1-64 znakow, bez kodu HTML/JS/SQL
  street     : tekst 1-128 znakow
  appNo      : tekst 1-10 znakow
  age        : liczba calkowita 0-150
  pesel      : 11 cyfr

"Odrzucenie" danych = wyjatek przy tworzeniu obiektu lub przy zapisie do bazy.
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from project.customers.models import Customer

REJECTION = (ValueError, TypeError, OverflowError, SQLAlchemyError)

VALID = {
    "name": "Jan Kowalski",
    "city": "Warszawa",
    "age": 30,
    "pesel": "01234567890",
    "street": "Ulicowa",
    "appNo": "12A",
}


@pytest.fixture
def engine():
    # osobna baza w pamieci, testy nie dotykaja data.sqlite
    engine = create_engine("sqlite:///:memory:")
    Customer.__table__.create(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        yield session


def save(session, **changes):
    customer = Customer(**{**VALID, **changes})
    session.add(customer)
    session.commit()
    session.refresh(customer)
    return customer


def assert_rejected(session, **changes):
    with pytest.raises(REJECTION):
        save(session, **changes)


# Poprawne dane

@pytest.mark.parametrize("name", ["Jan Kowalski", "Żółciak Ćośtam'ziomek-ąię"])
def test_valid_customer_is_saved(session, name):
    assert save(session, name=name).name == name


# Warunki brzegowe

@pytest.mark.parametrize("age", [0, 150])
def test_boundary_age_is_accepted(session, age):
    assert save(session, age=age).age == age


def test_name_of_max_length_is_accepted(session):
    assert len(save(session, name="a" * 64).name) == 64


@pytest.mark.parametrize("field, value", [
    ("age", -1),
    ("age", 151),
    ("name", "a" * 65),
], ids=["age_-1", "age_151", "name_65_chars"])
def test_value_outside_boundary_is_rejected(session, field, value):
    assert_rejected(session, **{field: value})


# Niepoprawne dane

@pytest.mark.parametrize("field, value", [
    ("name", None),
    ("name", ""),
    ("age", "abc"),
    ("pesel", "abcdefghijk"),
], ids=["name_none", "name_empty", "age_text", "pesel_letters"])
def test_invalid_data_is_rejected(session, field, value):
    assert_rejected(session, **{field: value})


def test_duplicate_name_is_rejected(session):
    save(session)
    assert_rejected(session)


# Wstrzykiwanie SQL i JavaScript

SQL = "'; DROP TABLE customers; --"


def test_sql_injection_is_not_executed(session):
    try:
        save(session, city=SQL)
    except ValueError:
        session.rollback()  # odrzucenie przez walidacje tez jest bezpieczne
    # zapytanie nie powiedzie sie, jesli tabela zostala usunieta
    assert all(c.city == SQL for c in session.query(Customer).all())


@pytest.mark.parametrize("payload", [
    SQL,
    "<script>alert('XSS')</script>",
    "<img src=x onerror=alert(1)>",
], ids=["sql", "script_tag", "img_onerror"])
def test_injection_payload_is_rejected(session, payload):
    assert_rejected(session, name=payload)


#Dane ekstremalne

def test_ten_million_characters_are_rejected(session):
    assert_rejected(session, name="A" * 10_000_000)


def test_huge_age_is_rejected(session):
    assert_rejected(session, age=10**100)
