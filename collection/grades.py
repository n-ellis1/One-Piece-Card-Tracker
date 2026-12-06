"""Grading companies and grade values, kept in one place (PRD open decision 1).

Ungraded is an explicit company with an empty grade, never NULL, so the
database's uniqueness rule treats two Ungraded entries as duplicates.
"""

UNGRADED = "UNGRADED"

COMPANY_CHOICES = [
    (UNGRADED, "Ungraded"),
    ("PSA", "PSA"),
    ("BGS", "BGS"),
    ("CGC", "CGC"),
    ("OTHER", "Other"),
]

# 1 to 10 in half steps: "1", "1.5", ..., "9.5", "10".
GRADE_VALUES = [format(half / 2, "g") for half in range(2, 21)]


def grade_label(company, grade):
    if company == UNGRADED:
        return "Ungraded"
    return f"{dict(COMPANY_CHOICES).get(company, company)} {grade}"
