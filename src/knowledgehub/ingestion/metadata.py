REQUIRED = ["document_id", "source_type", "title",
            "version", "department", "access_level"]


def validate_metadata(entry):
    for field in REQUIRED:
        if not entry.get(field):
            return False, f"missing {field}"
    return True, ""