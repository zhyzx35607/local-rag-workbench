import json
import unittest

from local_rag.web import create_app


class GeneratedApiContractTest(unittest.TestCase):
    def test_answer_and_markdown_export_contracts_in_generated_openapi(self):
        openapi = json.loads(json.dumps(create_app(":memory:").openapi()))
        paths = openapi["paths"]

        ask = paths["/api/ask"]["post"]
        self.assertIn("application/json", ask["requestBody"]["content"])
        self.assertIn("application/json", ask["responses"]["200"]["content"])

        preview = paths["/api/answer-preview"]["post"]
        self.assertIn("application/json", preview["requestBody"]["content"])
        preview_schema = preview["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual("object", preview_schema["type"])
        self.assertEqual({"type": "string"}, preview_schema["additionalProperties"])

        export = paths["/api/answer-export"]["post"]
        self.assertIn("application/json", export["requestBody"]["content"])
        export_content = export["responses"]["200"]["content"]
        self.assertEqual("string", export_content["text/markdown"]["schema"]["type"])
        self.assertNotIn("application/json", export_content)
