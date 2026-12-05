"""Pruebas del acceso PyMongo y de su manejo de errores."""

from types import SimpleNamespace

import pytest

from uniselecciones_api.core import mongo


class FakeCollection:
    def __init__(self):
        self.documents = {}

    def insert_one(self, document):
        self.documents[document["_id"]] = document
        return SimpleNamespace(inserted_id=document["_id"])

    def find_one(self, query, projection):
        document = self.documents.get(query["_id"])
        if document is None:
            return None
        return {key: value for key, value in document.items() if projection.get(key)}

    def delete_one(self, query):
        deleted = self.documents.pop(query["_id"], None)
        return SimpleNamespace(deleted_count=int(deleted is not None))


class FakeDatabase:
    def __init__(self, collection):
        self.collection = collection

    def __getitem__(self, _name):
        return self.collection


class FakeClient:
    def __init__(self, collection, **kwargs):
        self.database = FakeDatabase(collection)
        self.options = kwargs
        self.closed = False

    def __getitem__(self, _name):
        return self.database

    def close(self):
        self.closed = True


def test_verify_write_read_delete_uses_pymongo_and_leaves_no_probe(monkeypatch):
    """El diagnóstico escribe, lee y borra el documento sintético."""
    collection = FakeCollection()
    clients = []

    def make_client(**kwargs):
        client = FakeClient(collection, **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(mongo, "MongoClient", make_client)
    monkeypatch.setattr(
        mongo,
        "settings",
        SimpleNamespace(
            mongo_host="localhost",
            mongo_port=27017,
            mongo_username="api",
            mongo_password="local-test-secret",
            mongo_auth_source="admin",
            mongo_timeout_ms=1500,
            mongo_database="uniselecciones_test",
        ),
    )

    mongo.verify_write_read_delete()

    assert len(clients) == 1
    assert clients[0].options["host"] == "localhost"
    assert clients[0].options["serverSelectionTimeoutMS"] == 1500
    assert clients[0].closed
    assert collection.documents == {}


def test_verify_write_read_delete_reports_missing_read(monkeypatch):
    """El diagnóstico informa si no encuentra el documento insertado."""

    class UnreadableCollection(FakeCollection):
        def find_one(self, query, projection):
            return None

    collection = UnreadableCollection()
    client = FakeClient(collection)
    monkeypatch.setattr(mongo, "MongoClient", lambda **_kwargs: client)
    monkeypatch.setattr(
        mongo,
        "settings",
        SimpleNamespace(
            mongo_host="localhost",
            mongo_port=27017,
            mongo_username="api",
            mongo_password="local-test-secret",
            mongo_auth_source="admin",
            mongo_timeout_ms=1500,
            mongo_database="uniselecciones_test",
        ),
    )

    with pytest.raises(mongo.MongoRoundTripError):
        mongo.verify_write_read_delete()

    assert collection.documents == {}
    assert client.closed


def test_verify_write_read_delete_requires_credentials(monkeypatch):
    """Sin credenciales no intenta una conexión anónima."""
    monkeypatch.setattr(
        mongo,
        "settings",
        SimpleNamespace(mongo_username="", mongo_password=""),
    )
    monkeypatch.setattr(
        mongo,
        "MongoClient",
        lambda **_kwargs: pytest.fail("No debe abrir un cliente sin credenciales"),
    )

    with pytest.raises(mongo.MongoConfigurationError):
        mongo.verify_write_read_delete()


def test_verify_write_read_delete_fails_if_probe_cannot_be_cleaned(monkeypatch):
    """No reporta éxito si el borrado del documento sintético falla."""
    from pymongo.errors import PyMongoError

    class UncleanableCollection(FakeCollection):
        def delete_one(self, query):
            raise PyMongoError("mongo is unavailable")

    collection = UncleanableCollection()
    client = FakeClient(collection)
    monkeypatch.setattr(mongo, "MongoClient", lambda **_kwargs: client)
    monkeypatch.setattr(
        mongo,
        "settings",
        SimpleNamespace(
            mongo_host="localhost",
            mongo_port=27017,
            mongo_username="api",
            mongo_password="local-test-secret",
            mongo_auth_source="admin",
            mongo_timeout_ms=1500,
            mongo_database="uniselecciones_test",
        ),
    )

    with pytest.raises(PyMongoError):
        mongo.verify_write_read_delete()

    assert client.closed
