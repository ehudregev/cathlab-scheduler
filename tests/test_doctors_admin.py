"""Admin doctor management: editing roles, deleting (archiving) and restoring."""
import re

import pytest

from app import create_app, db
from app.models import Doctor, Request, HistoryEntry, ScheduleEntry


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    app = create_app()
    app.config["TESTING"] = True
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def add_doctor(app, name="Dr A", oncall=True, sessions=False, token="tok-a"):
    with app.app_context():
        d = Doctor(name=name, does_oncall=oncall, does_sessions=sessions, token=token)
        db.session.add(d)
        db.session.commit()
        return d.id


def get_doctor(app, doctor_id):
    with app.app_context():
        d = db.session.get(Doctor, doctor_id)
        return d.does_oncall, d.does_sessions, d.active


def test_edit_role_to_both(app, client):
    did = add_doctor(app, oncall=True, sessions=False)
    r = client.post(f"/admin/doctors/{did}/edit",
                    data={"does_oncall": "on", "does_sessions": "on"})
    assert r.status_code == 302
    assert get_doctor(app, did)[:2] == (True, True)


def test_edit_role_to_sessions_only(app, client):
    did = add_doctor(app, oncall=True, sessions=True)
    client.post(f"/admin/doctors/{did}/edit", data={"does_sessions": "on"})
    assert get_doctor(app, did)[:2] == (False, True)


def test_edit_with_no_role_is_ignored(app, client):
    did = add_doctor(app, oncall=True, sessions=False)
    client.post(f"/admin/doctors/{did}/edit", data={})
    assert get_doctor(app, did)[:2] == (True, False)


def test_role_change_shows_in_request_form(app, client):
    did = add_doctor(app, oncall=True, sessions=False)
    assert "const doesSessions = false" in client.get("/doctor/tok-a").get_data(as_text=True)
    client.post(f"/admin/doctors/{did}/edit",
                data={"does_oncall": "on", "does_sessions": "on"})
    assert "const doesSessions = true" in client.get("/doctor/tok-a").get_data(as_text=True)


def test_delete_doctor_with_data_archives_and_keeps_history(app, client):
    did = add_doctor(app)
    with app.app_context():
        db.session.add(Request(doctor_id=did, month=1, year=2027))
        db.session.add(HistoryEntry(doctor_id=did, month=12, year=2026))
        db.session.add(ScheduleEntry(month=12, year=2026, date_str="2026-12-01",
                                     entry_type="oncall", doctor_id=did))
        db.session.commit()

    r = client.post(f"/admin/doctors/{did}/delete")
    assert r.status_code == 302
    assert get_doctor(app, did)[2] is False

    # Gone from the doctors list and the personal link stops working
    page = client.get("/admin/doctors").get_data(as_text=True)
    assert "רופאים שנמחקו" in page
    assert client.get("/doctor/tok-a").status_code == 404

    # Past schedule still shows the archived doctor as assigned
    sched = client.get("/admin/schedule/2026/12").get_data(as_text=True)
    assert re.search(rf'<option value="{did}"\s+selected', sched)

    with app.app_context():
        assert HistoryEntry.query.filter_by(doctor_id=did).count() == 1


def test_restore_doctor(app, client):
    did = add_doctor(app)
    client.post(f"/admin/doctors/{did}/delete")
    client.post(f"/admin/doctors/{did}/restore")
    assert get_doctor(app, did)[2] is True
    assert client.get("/doctor/tok-a").status_code == 200


def test_archived_doctor_not_scheduled(app, client):
    did = add_doctor(app)
    client.post(f"/admin/doctors/{did}/delete")
    with app.app_context():
        assert Doctor.query.filter_by(does_oncall=True, active=True).count() == 0
