from __future__ import annotations

from datetime import date, datetime

import pytest
from sqlalchemy import select

from app.database.models import Evidence
from app.database.session import SessionLocal
from app.services.accounts.current import current_player
from app.services.accounts.profiles import (
    AccountError,
    NicknameTakenError,
    UnknownNicknameError,
    create_account,
    log_in,
    log_out,
    normalize_nickname,
)
from app.services.accounts.progress import get_case_progress, get_leaderboard
from app.services.cases.journal import create_notebook, list_notebooks, save_page
from app.services.cases.queries import get_case_details, list_cases, start_investigation
from app.services.cases.seed_demo_case import seed_demo_case
from app.services.cases.timeline import add_reconstruction_event, get_case_timeline
from app.services.evidence.archive import list_case_evidence, save_evidence_notes
from app.services.investigations.board import open_deduction_board, save_deduction_layout


# ----- nickname rules (no database) -------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Adam", ("Adam", "adam")),
        ("  Adam   Nowak ", ("Adam Nowak", "adam nowak")),
        ("Żaneta_01", ("Żaneta_01", "żaneta_01")),
        ("DETEKTYW-7", ("DETEKTYW-7", "detektyw-7")),
    ],
)
def test_nickname_is_trimmed_and_compared_without_case(raw, expected):
    assert normalize_nickname(raw) == expected


@pytest.mark.parametrize("raw", ["", "ab", "x" * 25, "_adam", "a<script>", "adam!"])
def test_invalid_nicknames_are_refused(raw):
    with pytest.raises(AccountError):
        normalize_nickname(raw)


# ----- accounts in the database -------------------------------------------------

def test_same_nickname_cannot_be_registered_twice_in_any_letter_case(player):
    with pytest.raises(NicknameTakenError):
        create_account(player.nickname.upper())
    with pytest.raises(NicknameTakenError):
        create_account(f"  {player.nickname}  ")


def test_log_in_and_log_out(player):
    log_out()
    assert current_player() is None
    with pytest.raises(UnknownNicknameError):
        log_in(f"{player.nickname}x")
    again = log_in(player.nickname.upper())
    assert again.id == player.id
    assert current_player() is not None and current_player().id == player.id


def test_each_account_keeps_its_own_progress_and_is_ranked_by_it(player, new_player):
    case_id = seed_demo_case()
    with SessionLocal() as session:
        evidence = session.scalars(
            select(Evidence).where(Evidence.case_id == case_id).order_by(Evidence.evidence_code)
        ).all()
    first, second = evidence[1], evidence[2]

    # Player A works on the case.
    session_a = start_investigation(case_id)
    save_evidence_notes(first.id, "Ślad zamka.", "analyzed")
    save_evidence_notes(second.id, "", "analyzed")
    notebook_a = create_notebook(case_id, "Wnioski")
    save_page(case_id, notebook_a, date(2026, 12, 4), "Ktoś kłamie.")
    add_reconstruction_event(
        case_id,
        title="Zamiana płyty",
        description="Moja rekonstrukcja.",
        occurred_at=datetime.now().astimezone(),
        evidence_id=first.id,
    )
    board = open_deduction_board(case_id)
    assert board.session_id == session_a
    save_deduction_layout(
        session_a,
        {"connections": [{"source": str(first.id), "target": str(second.id)}]},
    )
    progress_a = get_case_progress(player.id, case_id)
    assert progress_a.started and progress_a.percent > 0

    # Player B logs in on the same computer and starts from scratch.
    player_b = new_player()
    assert current_player().id == player_b.id
    assert get_case_details(case_id).active_session_id is None
    assert next(case for case in list_cases() if case.id == case_id).status == "available"
    archive = {item.id: item for item in list_case_evidence(case_id).items}
    assert archive[first.id].detective_notes == ""
    assert archive[first.id].analysis_status == first.analysis_status
    assert list_notebooks(case_id).notebooks == ()
    assert all(
        entry.title != "Zamiana płyty" for entry in get_case_timeline(case_id).entries
    )
    session_b = start_investigation(case_id)
    assert session_b != session_a
    assert open_deduction_board(case_id).layout.get("connections", []) == []
    with pytest.raises(LookupError):
        save_deduction_layout(session_a, {"connections": []})
    assert get_case_progress(player_b.id, case_id).percent == 0

    rows = {row.profile_id: row for row in get_leaderboard(case_id).rows}
    assert rows[player.id].percent == progress_a.percent
    assert rows[player_b.id].percent == 0
    assert rows[player.id].rank < rows[player_b.id].rank
    assert rows[player_b.id].is_current and not rows[player.id].is_current

    # Player A's work is untouched by player B.
    log_in(player.nickname)
    archive = {item.id: item for item in list_case_evidence(case_id).items}
    assert archive[first.id].detective_notes == "Ślad zamka."
    assert archive[first.id].analysis_status == "analyzed"
    assert get_case_progress(player.id, case_id).percent == progress_a.percent
