"""HTTP smoke test against a running Term 1 demo backend (real HTTP, no TestClient).

The script walks the same path a client application walks:

1. ``GET /openapi.json`` and verify the served inventory is a SUPERSET of the
   published shell contract (45 operations / 43 paths) -- the shell file is a
   frozen artifact, so later additive routes are expected and are reported
   rather than failed;
2. log in as the bootstrapped local administrator;
3. provision a synthetic doctor (temporary password -> ``POST /v1/me/password``);
4. doctor attests a verified visit and issues a patient invitation;
5. patient registers with the invitation code, links, and creates a health profile;
6. patient submits an assessment - and the run reports *exactly* what happens,
   including the fail-closed AI boundary, rather than pretending it succeeded;
7. doctor workflow reads, notifications, messages, history, logout;
8. idempotency replay and a couple of authorization refusals.

Every step prints PASS / BLOCKED / SKIP with the observed status code and error
code, and the exit status is non-zero only if a step that *must* work did not.

    python delivery/term1-shell/scripts/http_smoke_test.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import uuid
from pathlib import Path
from typing import Any

import httpx

DELIVERY = Path(__file__).resolve().parents[1]
ROOT = DELIVERY.parents[1]
STATE_FILE = ROOT / "var" / "demo" / "demo_state.json"

RESULTS: list[dict[str, Any]] = []


def record(step: str, outcome: str, detail: str = "", **extra: Any) -> None:
    RESULTS.append({"step": step, "outcome": outcome, "detail": detail, **extra})
    marker = {"PASS": "PASS   ", "BLOCKED": "BLOCKED", "SKIP": "SKIP   ",
              "LIMITED": "LIMITED"}.get(outcome, outcome)
    line = f"  {marker}  {step}"
    if detail:
        line += f"  ::  {detail}"
    print(line)


def _error_code(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    if isinstance(body, dict):
        return str(body.get("error", {}).get("code") if isinstance(body.get("error"), dict) else body.get("error", ""))
    return ""


def _rate_limit_detail(response: httpx.Response) -> str:
    retry_after = response.headers.get("retry-after", "?")
    return (f"HTTP 429 rate_limited, Retry-After={retry_after}s "
            "(5 failed enrollment attempts per 15 min per source IP)")


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args(argv)

    if not STATE_FILE.exists():
        raise SystemExit(
            f"{STATE_FILE.relative_to(ROOT)} not found - run "
            "delivery/term1-shell/scripts/setup_demo.py first."
        )
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    admin_email, admin_password = state["admin_email"], state["admin_password"]
    suffix = uuid.uuid4().hex[:8]

    client = httpx.Client(base_url=args.base_url, timeout=args.timeout)
    hard_failures = 0
    try:
        # 1. served OpenAPI ---------------------------------------------------
        served = client.get("/openapi.json")
        if served.status_code == 200:
            document = served.json()
            paths = document.get("paths", {})
            operations = sum(
                1 for item in paths.values() for method in item
                if method.lower() in {"get", "post", "put", "patch", "delete"}
            )
            record("GET /openapi.json", "PASS", f"{operations} operations / {len(paths)} paths")
            # The published shell contract is frozen at 45/43 and is checked
            # byte-identically elsewhere. The live surface has since grown
            # additively (D5-A01's doctor scientific read and D5-D §5's patient
            # scientific read), so the invariant that actually matters here is
            # that nothing was REMOVED. A shrink is a hard failure; growth is
            # reported, because a route that exists cannot be un-existed by a
            # client.
            published_operations, published_paths = 45, 43
            if operations < published_operations or len(paths) < published_paths:
                record("served inventory still covers the published contract", "BLOCKED",
                       f"expected at least {published_operations}/{published_paths}, "
                       f"observed {operations}/{len(paths)}")
                hard_failures += 1
            elif (operations, len(paths)) != (published_operations, published_paths):
                record(
                    "served inventory covers the published contract (45/43)",
                    "PASS",
                    f"{operations}/{len(paths)}; "
                    f"+{operations - published_operations} operations, "
                    f"+{len(paths) - published_paths} paths, additive",
                )
            else:
                record("served inventory matches the published contract (45/43)", "PASS")
        else:
            record("GET /openapi.json", "BLOCKED", f"HTTP {served.status_code}")
            hard_failures += 1

        # 2. admin login ------------------------------------------------------
        admin = client.post("/v1/auth/login", json={"email": admin_email, "password": admin_password})
        if admin.status_code != 200:
            record("POST /v1/auth/login (admin)", "BLOCKED",
                   f"HTTP {admin.status_code} {_error_code(admin)}")
            _summary()
            return 1
        admin_token = admin.json()["session_token"]
        record("POST /v1/auth/login (admin)", "PASS")

        me = client.get("/v1/auth/me", headers=_auth(admin_token))
        record("GET /v1/auth/me (admin)", "PASS" if me.status_code == 200 else "BLOCKED",
               f"role={me.json().get('role')}" if me.status_code == 200 else f"HTTP {me.status_code}")

        # 3. doctor provisioning ---------------------------------------------
        doctor_email = f"demo.doctor.{suffix}@cardioassist.local"
        created = client.post(
            "/v1/admin/doctors",
            headers={**_auth(admin_token), "Idempotency-Key": f"doctor-{suffix}"},
            json={"email": doctor_email, "display_name": f"Demo Doctor {suffix}",
                  "temp_password_policy": "one_time_secret"},
        )
        if created.status_code != 201:
            record("POST /v1/admin/doctors", "BLOCKED",
                   f"HTTP {created.status_code} {_error_code(created)}")
            _summary()
            return 1
        doctor_secret = created.json().get("temp_secret") or created.json().get("temporary_password")
        record("POST /v1/admin/doctors", "PASS", f"doctor={doctor_email}")

        temp = client.post("/v1/auth/login", json={"email": doctor_email, "password": doctor_secret})
        if temp.status_code != 200:
            record("POST /v1/auth/login (doctor, temporary password)", "BLOCKED",
                   f"HTTP {temp.status_code} {_error_code(temp)}")
            _summary()
            return 1
        temp_token = temp.json()["session_token"]
        doctor_password = f"demo doctor password {suffix}"
        changed = client.post(
            "/v1/me/password",
            headers=_auth(temp_token),
            json={"current_password": doctor_secret, "new_password": doctor_password},
        )
        record("POST /v1/me/password (clear temporary)", "PASS" if changed.status_code == 200 else "BLOCKED",
               f"HTTP {changed.status_code}" if changed.status_code != 200 else "")
        login = client.post("/v1/auth/login", json={"email": doctor_email, "password": doctor_password})
        if login.status_code != 200:
            record("POST /v1/auth/login (doctor)", "BLOCKED", f"HTTP {login.status_code}")
            _summary()
            return 1
        doctor_token = login.json()["session_token"]
        record("POST /v1/auth/login (doctor)", "PASS")

        # 4. verified visit + invitation --------------------------------------
        # The service only accepts synthetic identifiers of the form DEMO-ID-nnnn.
        subject = f"DEMO-ID-{random.SystemRandom().randrange(10000, 99999)}"
        visit_key = f"visit-{suffix}"
        visit = client.post(
            "/v1/doctor/verified-visits",
            headers={**_auth(doctor_token), "Idempotency-Key": visit_key},
            json={"visit_ref": f"VISIT-{suffix}", "subject_identifier": subject,
                  "asserted_visit_at": "2026-11-25T10:00:00Z",
                  "attestation_code": "PRIOR_IN_PERSON_VISIT_DEMO"},
        )
        if visit.status_code != 201:
            record("POST /v1/doctor/verified-visits", "BLOCKED",
                   f"HTTP {visit.status_code} {_error_code(visit)}")
            _summary()
            return 1
        visit_id = visit.json()["visit_id"]
        record("POST /v1/doctor/verified-visits", "PASS", f"visit={visit_id}")

        replay = client.post(
            "/v1/doctor/verified-visits",
            headers={**_auth(doctor_token), "Idempotency-Key": visit_key},
            json={"visit_ref": f"VISIT-{suffix}", "subject_identifier": subject,
                  "asserted_visit_at": "2026-11-25T10:00:00Z",
                  "attestation_code": "PRIOR_IN_PERSON_VISIT_DEMO"},
        )
        record("idempotency replay (same Idempotency-Key)",
               "PASS" if replay.status_code in (200, 201) and replay.json().get("visit_id") == visit_id
               else "BLOCKED", f"HTTP {replay.status_code}")

        invitation = client.post(
            f"/v1/doctor/verified-visits/{visit_id}/invitations",
            headers={**_auth(doctor_token), "Idempotency-Key": f"invite-{suffix}"},
            json={"subject_identifier": subject},
        )
        if invitation.status_code != 201:
            record("POST /v1/doctor/verified-visits/{id}/invitations", "BLOCKED",
                   f"HTTP {invitation.status_code} {_error_code(invitation)}")
            _summary()
            return 1
        access_code = invitation.json()["access_code"]
        record("POST /v1/doctor/verified-visits/{id}/invitations", "PASS")

        # 5. patient registration + profile -----------------------------------
        patient_email = f"demo.patient.{suffix}@cardioassist.local"
        patient_password = f"demo patient password {suffix}"
        registered = client.post(
            "/v1/patients/register",
            headers={"Idempotency-Key": f"register-{suffix}"},
            json={"access_code": access_code, "identifier": subject, "email": patient_email,
                  "password": patient_password, "consent_ack": True},
        )
        if registered.status_code == 429:
            record("POST /v1/patients/register", "LIMITED",
                   _rate_limit_detail(registered) + " - see README 'rate limits'")
            _summary()
            return 0
        if registered.status_code != 201:
            record("POST /v1/patients/register", "BLOCKED",
                   f"HTTP {registered.status_code} {_error_code(registered)}")
            _summary()
            return 1
        record("POST /v1/patients/register", "PASS", f"patient={patient_email}")

        patient_login = client.post("/v1/auth/login",
                                    json={"email": patient_email, "password": patient_password})
        if patient_login.status_code != 200:
            record("POST /v1/auth/login (patient)", "BLOCKED", f"HTTP {patient_login.status_code}")
            _summary()
            return 1
        patient_token = patient_login.json()["session_token"]
        record("POST /v1/auth/login (patient)", "PASS")

        # The invitation is single-use: registration already consumed it, so an
        # authenticated link of the *same* invitation is refused. That refusal is
        # the correct behaviour and is reported as such, not as a failure.
        linked = client.post(
            "/v1/patients/link",
            headers={**_auth(patient_token), "Idempotency-Key": f"link-{suffix}"},
            json={"contract_version": "v1", "access_code": access_code,
                  "identifier": subject, "accept_linking": True},
        )
        if linked.status_code == 429:
            record("POST /v1/patients/link (source rate limit active)", "LIMITED",
                   _rate_limit_detail(linked))
        else:
            record("POST /v1/patients/link (consumed invitation refused)",
                   "PASS" if linked.status_code == 401
                   and _error_code(linked) == "invalid_invitation" else "BLOCKED",
                   f"HTTP {linked.status_code} {_error_code(linked)}")

        assignments = client.get("/v1/me/assignments", headers=_auth(patient_token))
        assignment_id = None
        if assignments.status_code == 200:
            items = assignments.json().get("items") or assignments.json().get("assignments") or []
            assignment_id = items[0]["assignment_id"] if items else None
        record("GET /v1/me/assignments", "PASS" if assignment_id else "BLOCKED",
               f"assignment={assignment_id}")

        # A patient with no profile yet is told so explicitly (404
        # health_profile_not_found); that is the documented empty state.
        profile = client.get("/v1/me/health-profile", headers=_auth(patient_token))
        empty_state = profile.status_code == 404 and _error_code(profile) == "health_profile_not_found"
        record("GET /v1/me/health-profile (empty state)",
               "PASS" if profile.status_code == 200 or empty_state else "BLOCKED",
               f"HTTP {profile.status_code} {_error_code(profile)}".strip())

        # The panel is the closed da_a2_resting_v1 vocabulary: five fields, exact
        # unit tokens, integer categorical codes. Laboratory fields are refused.
        panel_inputs = {"age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1}
        panel_units = {"age": "years", "trestbps": "mmHg"}
        patched = client.patch(
            "/v1/me/health-profile",
            headers={**_auth(patient_token), "Idempotency-Key": f"profile-{suffix}"},
            json={"contract_version": "v1", "panel_id": "da_a2_resting_v1",
                  "panel_version": "1.0.0", "inputs": panel_inputs,
                  "units": panel_units, "missing_reasons": {}},
        )
        profile_body = patched.json() if patched.status_code == 200 else {}
        record("PATCH /v1/me/health-profile", "PASS" if patched.status_code == 200 else "BLOCKED",
               f"version={profile_body.get('version_number')} status={profile_body.get('status')}"
               if profile_body else f"HTTP {patched.status_code} {_error_code(patched)}")

        # 6. assessment submission - report what actually happens --------------
        submitted = client.post(
            "/v1/assessments",
            headers={**_auth(patient_token), "Idempotency-Key": f"assess-{suffix}"},
            json={"contract_version": "v1", "assignment_id": assignment_id,
                  "health_profile_id": profile_body.get("health_profile_id"),
                  "panel_id": "da_a2_resting_v1", "panel_version": "1.0.0",
                  "input_mode": "manual",
                  "panel_input": {"inputs": panel_inputs, "units": panel_units,
                                  "missing_reasons": {}}},
        )
        assessment_body: dict[str, Any] = {}
        if submitted.status_code == 201:
            assessment_body = submitted.json()
            record("POST /v1/assessments", "PASS",
                   f"status={assessment_body.get('status')} "
                   f"reason={assessment_body.get('reason_code')}")
            if assessment_body.get("status") == "INFERENCE_UNAVAILABLE":
                record("AI boundary: submission persisted, no score produced", "PASS",
                       "reason_code=real_ai_not_authorized (expected in this package)")
        else:
            record("POST /v1/assessments", "BLOCKED",
                   f"HTTP {submitted.status_code} {_error_code(submitted)}")

        # the review transition requires a durable result row, which only an
        # authorized inference completion can create
        if assessment_body.get("assessment_id"):
            review = client.post(
                f"/v1/assessments/{assessment_body['assessment_id']}/reviews",
                headers={**_auth(doctor_token), "Idempotency-Key": f"review-{suffix}"},
                json={"contract_version": "v1", "expected_review_state": "NOT_REVIEWED",
                      "expected_review_version": 0, "decision": "ACCEPTED",
                      "reason_code": "REVIEW_COMPLETE",
                      "rationale": "Synthetic demo review attempt (expected to be refused)."},
            )
            record("POST /v1/assessments/{id}/reviews (no result row)",
                   "PASS" if review.status_code == 409
                   and _error_code(review) == "review_transition_conflict" else "BLOCKED",
                   f"HTTP {review.status_code} {_error_code(review)}")
            detail = client.get(f"/v1/assessments/{assessment_body['assessment_id']}",
                                headers=_auth(patient_token))
            record("GET /v1/assessments/{id} (patient projection)",
                   "PASS" if detail.status_code == 200 else "BLOCKED",
                   f"HTTP {detail.status_code}")

        # 7. doctor workflow reads ---------------------------------------------
        if assignment_id:
            patients = client.get("/v1/doctor/patients", headers=_auth(doctor_token))
            record("GET /v1/doctor/patients", "PASS" if patients.status_code == 200 else "BLOCKED",
                   f"HTTP {patients.status_code}")
            listed = client.get(f"/v1/doctor/assignments/{assignment_id}/assessments",
                                headers=_auth(doctor_token))
            record("GET /v1/doctor/assignments/{id}/assessments",
                   "PASS" if listed.status_code == 200 else "BLOCKED", f"HTTP {listed.status_code}")
            history = client.get(f"/v1/doctor/assignments/{assignment_id}/history",
                                 headers=_auth(doctor_token))
            record("GET /v1/doctor/assignments/{id}/history",
                   "PASS" if history.status_code == 200 else "BLOCKED", f"HTTP {history.status_code}")

        # 8. notifications / messages / history --------------------------------
        for label, path in (
            ("GET /v1/me/notifications", "/v1/me/notifications"),
            ("GET /v1/me/messages", "/v1/me/messages"),
            ("GET /v1/me/history", "/v1/me/history"),
            ("GET /v1/me/assessments", "/v1/me/assessments"),
            ("GET /v1/me/documents", "/v1/me/documents"),
        ):
            response = client.get(path, headers=_auth(patient_token))
            record(label, "PASS" if response.status_code == 200 else "BLOCKED",
                   f"HTTP {response.status_code} {_error_code(response)}".strip())

        # 9. authorization refusal ---------------------------------------------
        forbidden = client.get("/v1/doctor/patients", headers=_auth(patient_token))
        record("role guard: patient cannot read /v1/doctor/patients",
               "PASS" if forbidden.status_code in (401, 403) else "BLOCKED",
               f"HTTP {forbidden.status_code} {_error_code(forbidden)}")

        # 10. logout -----------------------------------------------------------
        out = client.post("/v1/auth/logout", headers=_auth(patient_token))
        record("POST /v1/auth/logout", "PASS" if out.status_code in (200, 204) else "BLOCKED",
               f"HTTP {out.status_code}")
        after = client.get("/v1/auth/me", headers=_auth(patient_token))
        record("revoked session is refused after logout (invalid_session)",
               "PASS" if after.status_code == 401
               and _error_code(after) == "invalid_session" else "BLOCKED",
               f"HTTP {after.status_code} {_error_code(after)}")

        # the two distinct 401 codes clients must branch on
        missing = client.get("/v1/auth/me")
        record("no Authorization header (authentication_required)",
               "PASS" if missing.status_code == 401
               and _error_code(missing) == "authentication_required" else "BLOCKED",
               f"HTTP {missing.status_code} {_error_code(missing)}")
        bogus = client.get("/v1/auth/me", headers=_auth("not-a-real-token"))
        record("unknown token (invalid_session)",
               "PASS" if bogus.status_code == 401
               and _error_code(bogus) == "invalid_session" else "BLOCKED",
               f"HTTP {bogus.status_code} {_error_code(bogus)}")
    finally:
        client.close()

    _summary()
    failed = [r for r in RESULTS if r["outcome"] == "BLOCKED"]
    return 1 if failed else 0


def _summary() -> None:
    print()
    print("=== smoke test summary ===")
    for outcome in ("PASS", "BLOCKED", "LIMITED", "SKIP"):
        count = sum(1 for r in RESULTS if r["outcome"] == outcome)
        print(f"  {outcome:8s} {count}")
    blocked = [r for r in RESULTS if r["outcome"] == "BLOCKED"]
    if blocked:
        print("  blocked steps:")
        for item in blocked:
            print(f"    - {item['step']}: {item['detail']}")


if __name__ == "__main__":
    sys.exit(main())
