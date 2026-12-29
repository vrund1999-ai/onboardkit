"""The report's categories and reasons in words for someone who has not seen the code (E15-S3)."""

from __future__ import annotations

from onboardkit.report.rows import NOT_CLASSIFIED, NOT_DATA, NOT_USED, NOTHING_NEW, USED
from onboardkit.standardize.build import COPY, DISAGREES, NO_KEY, UNKNOWN_CONTACT

CATEGORY_WORDS = {
    USED: "Used",
    NOT_USED: "Not fully used",
    NOTHING_NEW: "Added nothing new",
    NOT_DATA: "Not data",
}
REASON_WORDS = {
    NO_KEY: "No account number, contact id or symbol to attach the row to",
    UNKNOWN_CONTACT: "Names a contact who is not in the CRM contacts",
    COPY: "Repeats an earlier row and adds nothing",
    NOT_CLASSIFIED: "The layout of the file was not recognized",
}
SOURCE_WORDS = {"custodian": "Custodian", "crm": "CRM", "book_of_business": "Book of business"}
OUTCOME_WORDS = {
    "unrecognized": "It could not be told what kind of file this is",
    "unreadable": "The file could not be opened or read",
}


def sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def reason_words(category: str, reason: str | None) -> str:
    """Why rows were counted as they were; empty when the category says it all."""
    if reason is None:
        if category == NOTHING_NEW:
            return "Says nothing that another row had not already supplied"
        return ""
    if reason in REASON_WORDS:
        return REASON_WORDS[reason]
    if reason.startswith(DISAGREES):
        return f"Disagrees with an earlier row about: {reason.removeprefix(DISAGREES)}"
    if category == NOT_DATA:  # "role: why"
        return sentence(reason.partition(": ")[2])
    return sentence(reason)
