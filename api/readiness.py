def readiness(documents, completed):
    return all(d.id in completed for d in documents if d.mandatory)
