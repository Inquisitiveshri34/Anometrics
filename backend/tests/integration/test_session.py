"""session_scope commits on success and rolls back on error."""

from __future__ import annotations

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration

INSERT = "INSERT INTO users (email, password_hash) VALUES ('s@example.com', 'x')"


def test_session_scope_commits_on_success(db):
    from anometrics.db.session import session_scope

    with session_scope() as session:
        session.execute(text(INSERT))
    with db.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM users")).scalar() == 1


def test_session_scope_rolls_back_on_exception(db):
    from anometrics.db.session import session_scope

    with pytest.raises(RuntimeError), session_scope() as session:
        session.execute(text(INSERT))
        raise RuntimeError("boom")
    with db.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM users")).scalar() == 0
