import tempfile
import unittest
import uuid
from pathlib import Path

from market_platform_foundation.canonical import load_json_strict, sha256_bytes
from market_platform_foundation.evidence import (
    _iter_repository_files,
    _revision3_preservation_summary,
    build_preassertion_content,
    finalize_artifact,
    publish_artifacts,
)

_CANONICAL_AUTHORITY_MANIFEST = Path("manifests/phase0/canonical-authority.json")
_CANONICAL_SPECIFICATION_LOGICAL_ID = "foundation.canonical_specification.revision_3"
_RECORDED_CANONICAL_SPECIFICATION_SHA256 = (
    "7C6AE5FC9037CA37D44CD1A2FAACD0CB821192920C46CF001541DCD2121FEB35"
)


def _preassertion_content():
    return build_preassertion_content(
        Path("."),
        {
            "archive_sha256": "A",
            "file_count": 1,
            "manifest_sha256": "B",
        },
        {"files": [], "third_party_distribution_count": 0},
        {"attempt_count": 7, "denied_count": 7},
    )


_PREASSERTION_CONTENT: dict[str, object] | None = None


def _shared_preassertion_content():
    """Build the collector content once; the repository walk takes several seconds."""
    global _PREASSERTION_CONTENT
    if _PREASSERTION_CONTENT is None:
        _PREASSERTION_CONTENT = _preassertion_content()
    return _PREASSERTION_CONTENT


class EvidenceTests(unittest.TestCase):
    def test_repository_file_walk_prunes_generated_dependency_trees(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src/kept.py").write_text("kept", encoding="utf-8")
            (root / "node_modules/deep").mkdir(parents=True)
            (root / "node_modules/deep/ignored.js").write_text("ignored", encoding="utf-8")
            (root / ".venv/Scripts").mkdir(parents=True)
            (root / ".venv/Scripts/ignored.py").write_text("ignored", encoding="utf-8")

            paths = {path.relative_to(root).as_posix() for path in _iter_repository_files(root)}

            self.assertEqual(paths, {"src/kept.py"})

    def test_donor_preservation_declared_pass_cannot_hide_failed_comparison(self):
        summary = _revision3_preservation_summary(
            {
                "donor_comparisons": [
                    {"result": "PASS", "root_id": "PROTO-DS340W-001"},
                    {"result": "UNAUTHORIZED_DRIFT", "root_id": "PROTO-GRIDIQ-001"},
                ],
                "result": "PASS",
                "unauthorized_drift": ["OPAQUE-DRIFT"],
            }
        )

        self.assertEqual(summary["observed_result"], "FAIL")
        self.assertFalse(summary["internally_consistent"])

    def test_collector_produces_required_step_10_11_ids(self):
        content = _shared_preassertion_content()
        record = load_json_strict(_CANONICAL_AUTHORITY_MANIFEST)
        self.assertEqual(record["status"], "EFFECTIVE")
        self.assertEqual(record["phase0_status"], "PASS")
        active = record["active_specification"]
        self.assertEqual(active["logical_id"], _CANONICAL_SPECIFICATION_LOGICAL_ID)
        self.assertEqual(
            active["sha256"].upper(),
            _RECORDED_CANONICAL_SPECIFICATION_SHA256,
        )
        self.assertTrue(Path(active["path"]).is_file())
        # Only the active specification is the known public-rewrite mismatch. Every
        # other recorded binding, including the approval record, must still match
        # its digest; otherwise an unrelated authority break would ride through the
        # expected failure below as if it were the documented one.
        self.assertEqual(
            sha256_bytes(Path(active["approval_path"]).read_bytes()).upper(),
            active["approval_sha256"].upper(),
        )
        bindings = record["incorporated_specifications"]
        self.assertEqual(len(bindings), len({binding["logical_id"] for binding in bindings}))
        phase0_binding = record["phase0_authority"]
        self.assertIn(phase0_binding["logical_id"], {binding["logical_id"] for binding in bindings})
        self.assertIn(
            (phase0_binding["path"], phase0_binding["sha256"]),
            {(binding["path"], binding["sha256"]) for binding in bindings},
        )
        for binding in bindings:
            self.assertEqual(
                sha256_bytes(Path(binding["path"]).read_bytes()).upper(),
                binding["sha256"].upper(),
            )
        inventory = content["phase0.canonical_inventory"]
        self.assertIn(
            active["path"],
            {entry["path"] for entry in inventory["documents"]},
        )
        self.assertGreater(inventory["document_count"], 0)
        authority = inventory["canonical_authority"]
        self.assertEqual(authority["status"], "FAIL")
        self.assertEqual(authority["reason_codes"], ["ACTIVE_SPECIFICATION_HASH_MISMATCH"])
        self.assertFalse(inventory["one_canonical_specification"])
        preservation = content["phase0.revision3_donor_preservation_difference"]
        self.assertEqual(preservation["declared_result"], "PASS")
        self.assertEqual(preservation["observed_result"], "PASS")
        self.assertTrue(preservation["internally_consistent"])
        self.assertEqual(
            preservation["donor_root_ids"],
            ["PROTO-DS340W-001", "PROTO-GRIDIQ-001"],
        )

    @unittest.expectedFailure
    def test_collector_resolves_the_recorded_canonical_authority(self):
        """Expected failure: publishing rewrote the revision-3 specification.

        The public history replaced author names and paths inside
        ``docs/superpowers/specs/2026-08-14-integrated-market-platform-foundation-design-revision-3.md``,
        so its bytes no longer match the SHA-256 recorded in
        ``manifests/phase0/canonical-authority.json``. The approval record and the
        phase-0 and incorporated specification bindings still match. Editing the
        recorded digest, or the approval chain around it, to make this pass would
        falsify the Phase 0 record, so the check stays an expected failure in this
        distribution (docs/LIMITATIONS.md). It reports an unexpected success, and
        fails the validation run, if the recorded bytes are ever restored.
        """
        content = _shared_preassertion_content()
        authority = content["phase0.canonical_inventory"]["canonical_authority"]
        self.assertEqual(authority["status"], "PASS")
        self.assertEqual(
            authority["active_logical_id"],
            _CANONICAL_SPECIFICATION_LOGICAL_ID,
        )
        self.assertEqual(
            authority["active_sha256"],
            _RECORDED_CANONICAL_SPECIFICATION_SHA256,
        )
        self.assertTrue(
            content["phase0.canonical_inventory"]["one_canonical_specification"]
        )

    def test_collector_excludes_generated_environment_paths(self):
        generated = Path(f".venv-phase0-collector-test-{uuid.uuid4().hex}")
        generated.mkdir(exist_ok=False)
        sensitive = generated / "credential.txt"
        sensitive.write_text("not inspected", encoding="utf-8")
        try:
            content = build_preassertion_content(
                Path("."),
                {"archive_sha256": "A", "file_count": 1, "manifest_sha256": "B"},
                {"files": [], "third_party_distribution_count": 0},
                {"attempt_count": 7, "denied_count": 7},
            )
            self.assertEqual(
                content["phase0.credential_audit"]["current_tree"]["prohibited_count"],
                0,
            )
        finally:
            sensitive.unlink()
            generated.rmdir()
        self.assertEqual(
            set(content),
            {
                "phase0.canonical_inventory",
                "phase0.credential_audit",
                "phase0.denied_network_install",
                "phase0.denied_network_protocol",
                "phase0.dependency_lock_report",
                "phase0.distribution_manifest",
                "phase0.entrypoint_route_report",
                "phase0.import_boundary_report",
                "phase0.local_artifact_manifest",
                "phase0.registry_snapshot",
                "phase0.repository_preservation_difference",
                "phase0.revision3_donor_preservation_difference",
            },
        )

    def test_finalized_artifact_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "artifact.json"
            finalize_artifact(path, "phase0.registry_snapshot", {"rows": []})
            with self.assertRaises(FileExistsError):
                finalize_artifact(path, "phase0.registry_snapshot", {"rows": []})

    def test_content_hash_resolves(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "artifact.json"
            digest = finalize_artifact(path, "phase0.registry_snapshot", {"rows": []})
            self.assertEqual(digest, sha256_bytes(path.read_bytes()))
            record = load_json_strict(path)
            self.assertEqual(record["content_sha256"], sha256_bytes(b'{"rows":[]}\n'))

    def test_bundle_rejects_duplicate_logical_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                publish_artifacts(
                    Path(tmp),
                    [
                        ("phase0.registry_snapshot", {"rows": []}),
                        ("phase0.registry_snapshot", {"rows": []}),
                    ],
                )
