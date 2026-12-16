def readiness(documents, completed):
    required = {doc.id for doc in documents if doc.mandatory}
    return bool(required) and required.issubset(completed)
