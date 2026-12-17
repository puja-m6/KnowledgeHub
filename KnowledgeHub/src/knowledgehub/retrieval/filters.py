ROLE_ACCESS = {
    "claims_officer": ["shared", "claims_officer"],
    "claims_reviewer": ["shared", "claims_officer", "claims_reviewer"],
}


def make_filters(role, source_type=None, department=None, version=None, as_of=None):
    return {
        "access_levels": ROLE_ACCESS.get(role, []),  # unknown or missing role -> empty list
        "source_type": source_type,
        "department": department,
        "version": version,
        "as_of": as_of,  # "YYYY-MM-DD"
    }


def apply_filters(docs, filters):
    kept = []
    for doc in docs:
        meta = doc.metadata
        if meta.get("access_level") not in filters["access_levels"]:
            continue
        if filters["source_type"] and meta.get("source_type") != filters["source_type"]:
            continue
        if filters["department"] and meta.get("department") != filters["department"]:
            continue
        if filters["version"] and meta.get("version") != filters["version"]:
            continue
        if filters["as_of"] and meta.get("effective_date") and meta["effective_date"] > filters["as_of"]:
            continue
        kept.append(doc)
    return kept