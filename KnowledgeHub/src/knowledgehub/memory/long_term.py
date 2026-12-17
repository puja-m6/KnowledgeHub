from src.knowledgehub.observability import audit


def save_preference(user_id, key, value):
    audit.run("INSERT OR REPLACE INTO preferences VALUES (?,?,?)", (user_id, key, value))


def get_preference(user_id, key):
    rows = audit.run("SELECT value FROM preferences WHERE user_id = ? AND key = ?", (user_id, key))
    return rows[0]["value"] if rows else None


def delete_preferences(user_id):
    audit.run("DELETE FROM preferences WHERE user_id = ?", (user_id,))
