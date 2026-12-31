"""Exercise a durable branch using a real archived Hangzhou fixture, without a live task."""
import unittest

from test_terrain_evidence import EvidenceFixture, api


class EvidenceVersions(EvidenceFixture, unittest.TestCase):
    def archive(self):
        result = self.run_map()
        response = self.client.post(self.url + "/archive", headers=self.headers,
                                    json=dict(name="杭州", revision=1))
        self.assertEqual(response.status_code, 200, response.data)
        api.TASKS.pop(self.task_id)
        return response.json["history_id"], result

    def test_two_copies_from_one_archive_survive_task_expiry(self):
        from terrainav.storage.versions import fork_report, read_revision, append_revision, RevisionConflict

        history_id, source = self.archive()
        with self.session.begin() as db:
            with self.assertRaises(LookupError):
                fork_report(db, 2, history_id, "a")
            a = fork_report(db, 1, history_id, "a")
            b = fork_report(db, 1, history_id, "b")
            self.assertNotEqual(a, b)
            self.assertEqual(fork_report(db, 1, history_id, "a"), a)

        with self.session.begin() as db:
            with self.assertRaises(LookupError):
                read_revision(db, 2, a)
            base = read_revision(db, 1, a)
            self.assertEqual((base.history_id, base.snapshot_id, base.source_revision),
                             (history_id, self.task_id, source["revision"]))
            self.assertEqual(len(base.observations), 15)
            self.assertNotIn("points", base.observations[0]["facts"][1])
            self.assertEqual(base.observations[7]["facts"][1]["status"], "abstained")
            material = base.observations
            material[0]["facts"][0]["evidence"] = "独立记录一"
            with self.assertRaises(LookupError):
                append_revision(db, 2, a, 1, "change", material)
            self.assertEqual(append_revision(db, 1, a, 1, "change", material), 2)

        with self.session.begin() as db:
            self.assertEqual(append_revision(db, 1, a, 1, "change", material), 2)
            with self.assertRaises(RevisionConflict):
                append_revision(db, 1, a, 1, "stale", material)
            with self.assertRaises(RevisionConflict):
                append_revision(db, 1, a, 2, "change", material)
            with self.assertRaises(ValueError):
                append_revision(db, 1, a, 2, "invalid", material[1:])
            current = read_revision(db, 1, a)
            self.assertEqual((current.revision, current.parent_revision), (2, 1))
            self.assertEqual(current.observations, material)
            untouched = read_revision(db, 1, b)
            self.assertEqual(untouched.revision, 1)
            self.assertEqual(read_revision(db, 1, a, 1).observations, untouched.observations)
            self.assertNotEqual(untouched.observations, material)
            with self.assertRaises(RevisionConflict):
                append_revision(db, 1, a, 1, "change", untouched.observations)
            self.assertEqual(append_revision(db, 1, b, 1, "change", untouched.observations), 2)

        url = f"/api/history/{history_id}"
        self.assertEqual(self.client.delete(url, headers=self.headers).status_code, 409)
        self.assertEqual(self.client.get(url + "/terrain", headers=self.headers).json["result"], source)
        self.assertEqual(len(self.calls), 15)

    def test_private_files_bind_to_manifest_and_account(self):
        from pathlib import Path
        from models import TerrainReportFile

        history_id, source = self.archive()
        with self.session.begin() as db:
            records = db.query(TerrainReportFile).filter_by(history_id=history_id).all()
            self.assertEqual({r.role for r in records}, {"upload_url", "heatmap_url", "pathmap_url"})
            self.assertTrue(all(len(r.sha256) == 64 and r.size_bytes > 0 for r in records))
        for role in ("upload_url", "heatmap_url", "pathmap_url"):
            url = source[role]
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.get(url, headers=self.other).status_code, 404)
            image = self.client.get(url, headers=self.headers)
            self.assertEqual(image.status_code, 200)
            self.assertIn("no-store", image.headers["Cache-Control"])
            self.assertEqual(image.data, (self.root / Path(url).name).read_bytes())

        url = source["heatmap_url"]
        (self.root / Path(url).name).write_bytes(b"changed")
        self.assertEqual(self.client.get(url, headers=self.headers).status_code, 404)
        self.assertEqual(self.client.get("/api/user/stats?user_id=1", headers=self.other).status_code, 403)
        self.assertEqual(self.client.get("/api/user/stats?user_id=1", headers=self.headers).status_code, 200)

    def test_pre_manifest_report_is_still_private_and_readable(self):
        from models import TerrainReportFile

        history_id, source = self.archive()
        with self.session.begin() as db:
            db.query(TerrainReportFile).filter_by(history_id=history_id).delete()
        self.assertEqual(self.client.get(source["upload_url"], headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(source["upload_url"], headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get(f"/api/history/{history_id}/terrain",
                                         headers=self.headers).json["result"], source)

    def test_live_and_shared_files_retain_an_authorized_reference(self):
        self.heights = lambda pts: None
        result = self.run_map()
        path = result["heatmap_url"]
        self.assertEqual(self.client.get(path, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(path, headers=self.headers).status_code, 200)

        def archive(version):
            response = self.client.post(self.url + "/archive", headers=self.headers,
                                        json=dict(name="杭州", revision=version))
            return "/api/history/" + str(response.json["history_id"])

        original = archive(1)
        self.heights = lambda pts: [10] * len(pts)
        self.assertEqual(self.retry(1, "dem").json["result"]["heatmap_url"], path)
        copy = archive(2)
        api.TASKS.pop(self.task_id)
        self.assertEqual(self.client.delete(original, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get(path, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.delete(copy, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get(path, headers=self.headers).status_code, 404)

    def test_old_upload_progress_requires_its_owner_or_original_session(self):
        payload = dict(owner=1, analyzer=self.analyzer)
        task, _ = api.create_task_record("get_threat_data", payload)
        self.addCleanup(api.TASKS.pop, task, None)
        url = "/api/task_status/" + task
        self.assertEqual(self.client.get(url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(url, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_outer_rollback_discards_branch_and_revision(self):
        from terrainav.storage.versions import fork_report, append_revision, read_revision

        history_id, _ = self.archive()
        with self.session() as db:
            discarded = fork_report(db, 1, history_id, "discard")
            db.rollback()
        with self.session.begin() as db:
            with self.assertRaises(LookupError):
                read_revision(db, 1, discarded)
            branch = fork_report(db, 1, history_id, "keep")
        with self.session() as db:
            observations = read_revision(db, 1, branch).observations
            append_revision(db, 1, branch, 1, "later", observations)
            db.rollback()
        with self.session() as db:
            self.assertEqual(read_revision(db, 1, branch).revision, 1)

    def test_additive_upgrade_keeps_an_existing_sqlite_report_after_reopen(self):
        from sqlalchemy import create_engine, inspect
        from sqlalchemy.orm import sessionmaker
        from models import Base, History, TerrainReport, User
        from terrainav.storage.reports import pack, read_report
        from terrainav.storage.versions import fork_report, read_revision

        source = self.run_map()
        key = self.task_id
        api.TASKS.pop(key)
        path = "sqlite:///" + (self.root / "baseline.sqlite").as_posix()
        engine = create_engine(path)
        self.addCleanup(engine.dispose)
        additions = {"terrain_report_files", "evidence_branches", "evidence_revisions",
                     "review_drafts", "review_advice", "detail_studies", "inspection_handoffs",
                     "inspection_run_temporary_points", "field_issues", "field_assignments",
                     "field_events", "inspection_timing", "field_dispatches", "inspection_execution_events"}
        old = [t for t in Base.metadata.sorted_tables if t.name not in additions]
        Base.metadata.create_all(engine, tables=old)
        with engine.begin() as conn:
            conn.execute(User.__table__.insert(), dict(id=1, username="owner", email="old@example.invalid", password_hash="-"))
            conn.execute(History.__table__.insert(), dict(id=1, user_id=1, task_name="杭州"))
            conn.execute(TerrainReport.__table__.insert(), dict(history_id=1, snapshot_id=key, revision=1,
                                                               payload=pack(source)))
        before = set(inspect(engine).get_table_names())
        Base.metadata.create_all(engine)
        self.assertEqual(set(inspect(engine).get_table_names()) - before, additions)
        with sessionmaker(bind=engine).begin() as db:
            branch = fork_report(db, 1, 1, "fresh")
        engine.dispose()
        reopened = create_engine(path)
        self.addCleanup(reopened.dispose)
        with sessionmaker(bind=reopened)() as db:
            self.assertEqual(read_report(db, 1, 1), (source, "杭州"))
            self.assertEqual(read_revision(db, 1, branch).snapshot_id, key)
            self.assertEqual(len(read_revision(db, 1, branch).observations), 15)
