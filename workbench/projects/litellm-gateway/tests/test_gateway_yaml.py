"""Prove the stdlib-only YAML reader agrees with PyYAML on the real bundle.

The linter must run in the workbench gate, which installs no third-party
packages. That constraint is only acceptable if the reader is as accurate as a
real YAML parser on the documents it actually reads.

When PyYAML is not installed (the normal case in the gate) the comparison
tests skip, and the rest of the suite still pins the reader's behaviour on
hand-written fixtures.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.gateway_yaml import MiniYamlError, load, load_file  # noqa: E402

DEPLOY_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deploy"
)
COMPOSE = os.path.join(DEPLOY_DIR, "docker-compose.yml")
CONFIG = os.path.join(DEPLOY_DIR, "litellm_config.yaml")

try:
    import yaml
except ImportError:  # pragma: no cover - depends on the environment
    yaml = None


class TestAgainstRealBundle(unittest.TestCase):
    """The reader must agree with PyYAML on the shipped deploy files."""

    @unittest.skipIf(yaml is None, "PyYAML is not installed")
    def test_compose_matches_pyyaml(self):
        with open(COMPOSE, "r", encoding="utf-8") as fh:
            expected = yaml.safe_load(fh)
        self.assertEqual(load_file(COMPOSE), expected)

    @unittest.skipIf(yaml is None, "PyYAML is not installed")
    def test_litellm_config_matches_pyyaml(self):
        with open(CONFIG, "r", encoding="utf-8") as fh:
            expected = yaml.safe_load(fh)
        self.assertEqual(load_file(CONFIG), expected)

    def test_compose_services_present(self):
        doc = load_file(COMPOSE)
        self.assertIn("services", doc)
        self.assertEqual(
            sorted(doc["services"]),
            ["litellm", "postgres", "redis-cache", "redis-state"],
        )

    def test_model_list_present(self):
        doc = load_file(CONFIG)
        self.assertEqual([m["model_name"] for m in doc["model_list"]],
                         ["cs-primary", "npc-sim", "fallback-model"])


class TestReaderFixtures(unittest.TestCase):
    """Behaviour pinned on inputs the bundle does not itself contain."""

    def test_nested_mappings(self):
        self.assertEqual(
            load("a:\n  b:\n    c: 1\n"),
            {"a": {"b": {"c": 1}}},
        )

    def test_sequence_of_mappings(self):
        doc = load("items:\n  - name: one\n    value: 1\n  - name: two\n    value: 2\n")
        self.assertEqual(
            doc,
            {"items": [{"name": "one", "value": 1}, {"name": "two", "value": 2}]},
        )

    def test_sequence_at_parent_indent(self):
        doc = load("items:\n- a\n- b\n")
        self.assertEqual(doc, {"items": ["a", "b"]})

    def test_flow_sequence_of_scalars(self):
        self.assertEqual(load("x: [\"a\", \"b\"]\n"), {"x": ["a", "b"]})

    def test_scalar_types(self):
        doc = load("i: 5\nf: 1.5\nt: true\nf2: false\nn: null\nempty:\ns: text\n")
        self.assertEqual(
            doc,
            {"i": 5, "f": 1.5, "t": True, "f2": False, "n": None,
             "empty": None, "s": "text"},
        )

    def test_quoted_scalar_keeps_colon(self):
        self.assertEqual(load("ports:\n  - \"127.0.0.1:5432:5432\"\n"),
                         {"ports": ["127.0.0.1:5432:5432"]})

    def test_comments_are_stripped(self):
        doc = load("# leading\nx: 1  # trailing\ny: 2\n")
        self.assertEqual(doc, {"x": 1, "y": 2})

    def test_hash_inside_quotes_is_not_a_comment(self):
        self.assertEqual(load('x: "a # b"\n'), {"x": "a # b"})

    def test_placeholder_is_left_alone(self):
        self.assertEqual(load("x: ${POSTGRES_DB}\n"), {"x": "${POSTGRES_DB}"})

    def test_empty_document(self):
        self.assertIsNone(load(""))

    def test_unsupported_features_raise(self):
        for bad in ("a: &anchor 1\n", "a: |\n  text\n", "a: *ref\n"):
            with self.assertRaises(MiniYamlError):
                load(bad)

    def test_multi_document_raises(self):
        with self.assertRaises(MiniYamlError):
            load("---\na: 1\n")


if __name__ == "__main__":
    unittest.main()
