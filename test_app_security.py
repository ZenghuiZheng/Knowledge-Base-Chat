import importlib
import sys
import types
import unittest
from datetime import datetime


def load_app_with_lightweight_dependencies():
    fake_flask_cors = types.ModuleType("flask_cors")
    fake_flask_cors.CORS = lambda *args, **kwargs: None

    class FakeQuery:
        def __init__(self, model, records=None):
            self.model = model
            self.records = list(model._records if records is None else records)

        def filter_by(self, **kwargs):
            return FakeQuery(
                self.model,
                [
                    record
                    for record in self.records
                    if all(getattr(record, key) == value for key, value in kwargs.items())
                ],
            )

        def all(self):
            return list(self.records)

        def first(self):
            return self.records[0] if self.records else None

        def delete(self, synchronize_session=False):
            for record in self.records:
                if record in self.model._records:
                    self.model._records.remove(record)

    class FakeQueryDescriptor:
        def __get__(self, instance, owner):
            return FakeQuery(owner)

    class FakeSession:
        def add(self, record):
            record.__class__._records.append(record)

        def commit(self):
            return None

    class FakeDb:
        session = FakeSession()

        def init_app(self, app):
            return None

        def create_all(self):
            return None

    class FakeModel:
        query = FakeQueryDescriptor()
        _records = []

        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    class FakeConversation(FakeModel):
        _records = []

    class FakeFile(FakeModel):
        _records = []

    class FakeUser(FakeModel):
        _records = []

    fake_models = types.ModuleType("models")
    fake_models.db = FakeDb()
    fake_models.User = FakeUser
    fake_models.Conversation = FakeConversation
    fake_models.File = FakeFile

    fake_file_processor = types.ModuleType("file_processor")
    fake_file_processor.process_uploaded_file = lambda path: "processed"
    fake_file_processor.get_supported_file_types = lambda: [".txt", ".pdf"]

    fake_graph_builder = types.ModuleType("graph_builder")
    fake_graph_builder.create_graph = lambda: None

    sys.modules["flask_cors"] = fake_flask_cors
    sys.modules["models"] = fake_models
    sys.modules["file_processor"] = fake_file_processor
    sys.modules["graph_builder"] = fake_graph_builder

    return importlib.import_module("app_new")


app_module = load_app_with_lightweight_dependencies()


class AppSecurityTest(unittest.TestCase):
    def setUp(self):
        self.app = app_module.app
        self.db = app_module.db
        self.Conversation = app_module.Conversation
        self.File = app_module.File
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        self.Conversation._records = []
        self.File._records = []

    def tearDown(self):
        self.Conversation._records = []
        self.File._records = []

    def login_as_owner(self):
        with self.client.session_transaction() as session:
            session["email"] = "owner@example.com"

    def test_api_requires_authenticated_session(self):
        response = self.client.get("/api/files")

        self.assertEqual(response.status_code, 401)

    def test_conversation_query_ignores_user_id_parameter(self):
        with self.app.app_context():
            self.db.session.add(
                self.Conversation(
                    user_id="owner@example.com",
                    thread_id="default",
                    role="user",
                    message="owner message",
                    created_at=datetime(2026, 1, 1),
                )
            )
            self.db.session.add(
                self.Conversation(
                    user_id="victim@example.com",
                    thread_id="default",
                    role="user",
                    message="victim message",
                    created_at=datetime(2026, 1, 1),
                )
            )
            self.db.session.commit()

        self.login_as_owner()
        response = self.client.get(
            "/api/conversations?user_id=victim@example.com&thread_id=default"
        )

        self.assertEqual(response.status_code, 200)
        messages = response.get_json()
        self.assertEqual([message["message"] for message in messages], ["owner message"])


if __name__ == "__main__":
    unittest.main()
