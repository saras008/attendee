"""Synthetic source snippets, no database, app import or credentials."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.mobile_api_contract import check, resolve


class MobileContractTests(TestCase):
    def setUp(self):
        self.lib = Path(self.enterContext(TemporaryDirectory()))
        registry = self.lib / "core/network/api_endpoints.dart"
        registry.parent.mkdir(parents=True)
        registry.write_text("""
        static const clarifications = '/attendance/clarifications';
        static String record(String id) => '/records/${Uri.encodeComponent(id)}';
        """)
        self.file = self.lib / "features/attendance/data/repository.dart"
        self.file.parent.mkdir(parents=True)
        self.paths = {
            "/api/v1/attendance/clarifications": {"get": {}},
            "/api/v1/records/{record_id}": {"post": {"requestBody": {"required": True}}},
        }

    def inspect(self, source):
        self.file.write_text(source)
        return check(self.lib, {"paths": self.paths})[2]

    def test_encoded_path_with_body(self):
        self.assertEqual(
            self.inspect("api.post<dynamic>(ApiEndpoints.record(id), data: body);"), []
        )

    def test_missing_body_and_wrong_method(self):
        issues = self.inspect(
            "api.post<dynamic>(ApiEndpoints.record(id)); api.patch('/records/$id');"
        )
        self.assertIn("missing body", issues[0])
        self.assertIn("PATCH /records/{}: not mounted", issues[1])

    def test_unknown_dispatch_needs_review(self):
        with self.assertRaisesRegex(ValueError, "Unmapped client path"):
            self.inspect("client.get<dynamic>(newPath);")

    def test_absent_declaration_and_missing_feature(self):
        del self.paths["/api/v1/records/{record_id}"]
        issues = self.inspect("void main() {}")
        self.assertIn("unmounted declaration record", issues[0])
        self.assertIn("review feature without mapped client calls: attendance", issues)

    def test_template_direction_and_static_precedence(self):
        routes = {"/records/{}": {"post": {}}, "/records/me": {"get": {}}}
        self.assertEqual(resolve(routes, "/records/me"), {"get": {}})
        self.assertEqual(resolve(routes, "/records/other"), {"post": {}})
        self.assertFalse(resolve(routes, "/records/{}{}//"))
        self.assertFalse(resolve({"/records/me": {"get": {}}}, "/records/{}"))

    def test_required_query_and_response_container(self):
        self.paths["/api/v1/records/{record_id}"]["get"] = {
            "parameters": [{"in": "query", "required": True, "name": "date"}],
            "responses": {"200": {"content": {"application/json": {"schema": {"type": "array"}}}}},
        }
        issues = self.inspect("api.get<Map<String,dynamic>>(ApiEndpoints.record(id));")
        self.assertIn("missing query date", issues[0])
        self.assertIn("expected array", issues[1])
        self.assertEqual(
            self.inspect(
                "api.get<List<dynamic>>(ApiEndpoints.record(id),queryParameters:{'date':today});"
            ),
            [],
        )

    def test_required_fields_in_literal_body(self):
        body = self.paths["/api/v1/records/{record_id}"]["post"]["requestBody"]
        body["content"] = {"application/json": {"schema": {"required": ["reason"]}}}
        issues = self.inspect("api.post('/records/$id', data: {'notes': notes});")
        self.assertIn("missing body field reason", issues[0])
        self.assertEqual(self.inspect("api.post('/records/$id', data: {'reason': reason});"), [])
        self.assertEqual(self.inspect("api.post('/records/$id', data: {...payload});"), [])

    def test_nested_and_query_keys_do_not_satisfy_required_body(self):
        body = self.paths["/api/v1/records/{record_id}"]["post"]["requestBody"]
        body["content"] = {"application/json": {"schema": {"required": ["reason"]}}}
        for data in ("{'detail': {'reason': text}}", "{'detail': [{...extras}]}",
                     "{'detail': text}, queryParameters: {'reason': text}"):
            with self.subTest(data=data):
                issues = self.inspect("api.post('/records/$id', data: " + data + ");")
                self.assertIn("missing body field reason", issues[0])
        self.assertEqual(self.inspect(
            '''api.post('/records/$id', data: {'note': "}", "reason": why});'''
        ), [])

    def test_driver_calls_and_presigned_storage(self):
        self.file = self.lib / "features/driver/presentation/driver_reviews.dart"
        self.file.parent.mkdir(parents=True)
        client = self.lib / "features/attendance/direct_image_uploader.dart"
        client.write_text("api.get('/attendance/clarifications'); dio.put<void>(url,data:body);")
        self.paths["/api/v1/driver/trips/{id}/evidence/{kind}"] = {"get": {}}
        issues = self.inspect("proof('$path/start'); repo.send('unknown', data);")
        self.assertEqual(len(issues), 1)
        self.assertIn("POST /driver/unknown", issues[0])
