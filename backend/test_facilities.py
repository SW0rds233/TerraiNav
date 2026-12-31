"""Compatibility tests for reusable facilities and legacy grid-based history."""
import unittest
from unittest.mock import patch
from uuid import uuid4

from flask import Flask
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from inspection_history import history, issue_session
from models import Base, User


class FacilityTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)
        stub = patch("inspection_history.get_db", session)
        stub.start()
        self.addCleanup(stub.stop)
        with session.begin() as db:
            db.add_all([User(username=n, email=n+"@example.invalid", password_hash="-")
                        for n in ("a", "b")])
        self.a, self.b = ({"Authorization": "Bearer " + issue_session(i)} for i in (1, 2))
        app = Flask(__name__)
        app.register_blueprint(history)
        self.client = app.test_client()
        self.base = "/api/inspection_runs"

    def register(self, name, lng, owner=None):
        body = dict(name=name, items="核对状态", lat=30.6, lng=lng, requestId=str(uuid4()))
        post = lambda: self.client.post(self.base+"/facilities", headers=owner or self.a, json=body)
        response = post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(post().json, response.json)
        return response.json

    def record(self, cols, facilities):
        # The second physical point shares a cell at 1 column and separates at 2.
        cells = [dict(id=i+1, nw=[31, 120+i/cols], se=[30, 120+(i+1)/cols],
                      center=[30.5, 120+(i+0.5)/cols], missing=None) for i in range(cols)]
        snap = dict(rows=1, cols=cols, cells=cells, bounds=dict(north=31, south=30, west=120, east=121),
                    image="data:image/png;base64,fixture")
        points = [f["id"] for f in facilities]
        return dict(version=2, snapshot=snap, points=points, facilities=facilities, start=1,
                    speed=4, budget=58, due=points[:1])

    def save(self, record):
        run = str(uuid4())
        body = dict(id=run, name="巡查", record=record)
        return self.client.post(self.base, headers=self.a, json=body), self.base+"/"+run

    def check_result(self, url, point, name, cell):
        response = self.client.put(url+"/results/"+str(point), headers=self.a, json=dict(
            status="需复查", note="复核", reviewDate="2026-12-01", revision=0))
        self.assertEqual(response.status_code, 200, response.data)
        scheduled = self.client.get(self.base+"/scheduled", headers=self.a).json
        self.assertTrue(any(s["run"] == url.split("/")[-1] and s["point"] == point
                            and s["name"] == name and s["cell"] == cell for s in scheduled))

    def test_two_facilities_regrid_replay_and_results(self):
        facilities = [self.register("西灯", 120.2), self.register("东灯", 120.8)]
        for cols in (1, 2):
            record = self.record(cols, facilities)
            if cols == 2:
                for cell in record['snapshot']['cells']:
                    cell.update(cover=None, classification_status='failed')
            response, url = self.save(record)
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(self.client.get(url, headers=self.a).json, record)
            for f, cell in zip(facilities, (1, cols)):
                self.check_result(url, f["id"], f["name"], cell)
        self.assertEqual(self.client.get(self.base+"/facilities", headers=self.a).json, facilities)
        self.assertEqual(self.client.get(self.base+"/facilities", headers=self.b).json, [])
        self.assertEqual(self.client.get(url, headers=self.b).status_code, 404)

    def test_legacy_run_and_foreign_missing_or_forged_facility(self):
        facility = self.register("灯", 120.3)
        record = self.record(1, [facility])
        legacy = dict(record, version=1, points=[1], due=[1], pointInfo={"1":dict(name="旧灯", items="")})
        del legacy["facilities"]
        response, url = self.save(legacy)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(url, headers=self.a).json, legacy)
        self.check_result(url, 1, "旧灯", 1)

        foreign = self.register("其他账户", 120.25, self.b)
        self.assertEqual(self.save(self.record(1, [foreign]))[0].status_code, 400)
        self.assertEqual(self.save(dict(record, facilities=[dict(facility, lng=120.31)]))[0].status_code, 400)
        record["snapshot"]["cells"][0]["missing"] = "影像缺失"
        self.assertEqual(self.save(record)[0].status_code, 400)


if __name__ == "__main__":
    unittest.main()
