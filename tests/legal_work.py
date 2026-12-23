"""The page shows the board and the papers' panel only once the lead has taken something in a conversation for legal work (the owner's word,
23 December 2026). A test that looks at either, in a conversation that no lead has answered, says here that such work had begun."""


def begun(kept, matter: str) -> None:
    """What an earlier look-up of the lead's leaves in the matter's last turn."""
    kept._database.write(lambda db: db.execute(
        "INSERT INTO step (turn, name, matter, attempt, state, began, ended, stamp) SELECT id, 'lead/library/1', matter, 1, 'done', queued, queued, "
        "stamp FROM turn WHERE matter = ? ORDER BY in_line DESC LIMIT 1", (matter,)))
