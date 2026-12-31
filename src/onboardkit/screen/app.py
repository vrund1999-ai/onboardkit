"""The review screen (E30). Run by ``onboardkit screen``; Streamlit runs this file."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import partial
from typing import Any

import streamlit as st

from onboardkit.screen.client import Client, RefusedError

URL_VARIABLE = "ONBOARDKIT_API_URL"
LEFT_OUT = "(leave out)"

# Text from a firm's files is only ever shown with st.text, st.code, st.dataframe or a selectbox.
# Everything else (tables, labels, messages) reads Markdown, so that a cell could make the
# reviewer's browser fetch an address of its writer's choosing.


def plain(named: list[tuple[str, object]]) -> None:
    """Names and values in two columns, as written."""
    width = max((len(name) for name, _ in named), default=0)
    st.code("\n".join(f"{name:{width}}  {value}" for name, value in named), language=None)


def decide(action: Callable[[], Any], done: str) -> None:
    """Do one thing, then draw the page again with what happened."""
    try:
        action()
    except RefusedError as error:
        st.session_state["failed"] = str(error)
    else:
        st.session_state["done"] = done
    st.rerun()


def queue_page(api: Client, firm: str, who: str) -> None:
    queue = api.get("firms", firm, "queue", limit=50)
    if queue["files"]:
        st.subheader("Files waiting for a mapping")
        st.dataframe(queue["files"], hide_index=True)
        st.caption("Decide these on the Mappings page.")
    st.subheader(f"{queue['total_pairs']} person pairs waiting")
    if not queue["pairs"]:
        return
    items = {item["pair"]["number"]: item for item in queue["pairs"]}

    def label(number: int) -> str:
        pair = items[number]["pair"]
        stake = float(items[number]["at_stake"])
        return (
            f"#{number}  {pair['left']['name']} = {pair['right']['name']}  "
            f"({stake:,.0f} at stake, {pair['verdict']} {pair['confidence']:.2f})"
        )

    number = st.selectbox("Pair, the most money first", list(items), format_func=label)
    shown = api.get("firms", firm, "pairs", number)
    pair = shown["pair"]
    said: dict[bool, list[str]] = {True: [], False: []}
    for evidence in pair["evidence"]:
        said[evidence["supports"]].append(f"{evidence['fact']} {evidence['finding']}")
    st.text(f"Rule: {pair['rule']}")
    st.text(f"For: {', '.join(said[True]) or 'nothing'}")
    st.text(f"Against: {', '.join(said[False]) or 'nothing'}")
    if pair["note"]:
        st.text(f"The AI service says {pair['note']}")

    why = st.text_input("Why (optional)", key=f"why-{number}")
    approve, reject = st.columns(2)
    for column, button, decision in (
        (approve, "Same person", "approved"),
        (reject, "Different people", "rejected"),
    ):
        if column.button(button, disabled=not who, use_container_width=True, key=decision):
            send = partial(
                api.post,
                "firms",
                firm,
                "pairs",
                "decide",
                numbers=[number],
                decision=decision,
                by=who,
                why=why or None,
            )
            decide(send, f"#{number} {decision}")

    for column, side in zip(st.columns(2), shown["sides"], strict=True):
        with column:
            st.text(side["name"])
            for row in side["rows"]:
                st.caption("source row")
                st.text(row["where"])
                plain([(header, value) for header, value in row["values"] if value])
    if shown["earlier"]:
        st.subheader("Decided before")
        st.dataframe(shown["earlier"], hide_index=True)


def decided_page(api: Client, firm: str, who: str) -> None:
    st.subheader("Decided")
    found = api.get("firms", firm, "decisions")
    st.text(f"{len(found)} decisions")
    if not found:
        return
    st.dataframe(found, hide_index=True)
    index = st.selectbox(
        "One of them",
        range(len(found)),
        format_func=lambda i: f"{found[i]['left']} = {found[i]['right']}",
    )
    chosen = found[index]
    if st.button("Take this decision back", disabled=not who):
        decide(
            lambda: api.post(
                "firms",
                firm,
                "decisions",
                "undo",
                left=chosen["left"],
                right=chosen["right"],
                by=who,
            ),
            "taken back",
        )
    mention = st.selectbox("Split one record off its group", [chosen["left"], chosen["right"]])
    if st.button("Split it off", disabled=not who):
        decide(lambda: api.post("firms", firm, "split", mention=mention, by=who), "split off")


def patterns_page(api: Client, firm: str, who: str) -> None:
    st.subheader("Pairs that are alike")
    found = api.get("firms", firm, "patterns")
    if not found:
        st.text("Nothing is waiting.")
        return
    st.dataframe(found, hide_index=True)
    rule = st.selectbox("Rule", [p["rule"] for p in found])
    decision = st.radio("Decide them all as", ["approved", "rejected"], horizontal=True)
    if not who:
        st.info("Give your name to see what would be decided.")
        return

    def bulk(go: bool) -> Any:
        return api.post("firms", firm, "patterns", rule, decision=decision, by=who, go=go)

    looked = bulk(False)
    st.text(f"{len(looked['chosen'])} pairs would be {decision}.")
    if looked["held"]:
        numbers = ", ".join(f"#{n}" for n in looked["held"])
        st.text(f"Left to decide one at a time, another record conflicts: {numbers}")
    if st.button(f"Decide {len(looked['chosen'])} pairs", disabled=not looked["chosen"]):
        decide(lambda: bulk(True), f"{len(looked['chosen'])} pairs {decision}")


def mappings_page(api: Client, firm: str, who: str) -> None:
    st.subheader("Files with no known layout")
    number = api.get("firms", firm, "progress")["submission_id"]
    base = ("firms", firm, "submissions", number)
    files = api.get(*base, "mappings")
    if not files:
        st.text("Every file matched a known layout.")
        return
    st.dataframe(files, hide_index=True)
    path = st.selectbox("File", [f["path"] for f in files])
    described = api.get(*base, "mapping", file=path)
    layouts = list(described["layouts"])
    st.text(f"State: {described['state']}")
    layout = st.selectbox(
        "Layout",
        layouts,
        index=layouts.index(described["layout"]) if described["layout"] in layouts else 0,
        key=f"layout-{path}",
    )
    targets = [LEFT_OUT, *described["layouts"][layout]]
    columns = {}
    for position, column in enumerate(described["columns"], start=1):
        name, choice = st.columns(2)
        name.text(column["header"])
        name.text("e.g. " + " | ".join(column["examples"])[:80])
        current = column["to"] if column["to"] in targets else LEFT_OUT
        picked = choice.selectbox(
            f"Column {position}",
            targets,
            index=targets.index(current),
            key=f"{path}-{layout}-{column['header']}",
            label_visibility="collapsed",
        )
        columns[column["header"]] = None if picked == LEFT_OUT else picked

    save, approve, reject, withdraw = st.columns(4)
    if save.button("Save", disabled=not who):
        decide(
            lambda: api.post(
                *base, "mapping", "set", file=path, layout=layout, columns=columns, by=who
            ),
            f"saved the mapping of {path}",
        )
    for column, button, action, state in (
        (approve, "Approve", "approve", "proposed"),
        (reject, "Reject", "reject", "proposed"),
        (withdraw, "Withdraw", "withdraw", "approved"),
    ):
        off = not who or described["state"] != state
        if column.button(button, disabled=off, key=action):
            send = partial(api.post, *base, "mapping", action, file=path, by=who)
            decide(send, f"{action}: {path}")


def disagreements_page(api: Client, firm: str, who: str) -> None:
    st.subheader("Disagreements")
    found = api.get("firms", firm, "conflicts")
    if not found:
        st.text("None wait for a lead.")
    for conflict in found:
        number = conflict["latest"]["number"]
        st.text(conflict["latest"]["subject"])
        for label, side in (("was", "earlier"), ("now", "latest")):
            said = conflict[side]
            why = f": {said['why']}" if said["why"] else ""
            st.text(f"{label}: {said['who']}, {said['action']}{why}")
        if st.button("Confirm the latest", disabled=not who, key=f"confirm-{number}"):
            send = partial(api.post, "firms", firm, "conflicts", number, "confirm", by=who)
            decide(send, "confirmed")


PAGES = {
    "Queue": queue_page,
    "Patterns": patterns_page,
    "Decided": decided_page,
    "Mappings": mappings_page,
    "Disagreements": disagreements_page,
}


def main() -> None:
    st.set_page_config(page_title="onboardkit review", layout="wide")
    api = Client(os.environ[URL_VARIABLE])
    firms = [f["name"] for f in api.get("firms")]
    if not firms:
        st.text("No firm has submitted anything yet; run `onboardkit ingest`.")
        return
    firm = st.sidebar.selectbox("Firm", firms)
    who = st.sidebar.text_input("Your name (needed to decide)").strip()
    page = st.sidebar.radio("Page", list(PAGES))

    for kind, show, heading in (("done", st.success, "Done"), ("failed", st.error, "Refused")):
        if message := st.session_state.pop(kind, None):
            show(heading)
            st.text(message)
    try:
        state = api.get("firms", firm, "progress")
        st.text(
            f"Submission {state['submission_id']}: "
            f"{state['approved'] + state['rejected'] + state['by_threshold']} person pairs "
            f"resolved, {state['waiting']} waiting"
        )
        st.text(
            "Not complete: " + "; ".join(state["blockers"])
            if state["blockers"]
            else "The review is complete."
        )
        if st.sidebar.button("Put decisions into the model", disabled=not who):
            decide(lambda: api.post("firms", firm, "apply"), "the model was rebuilt")
        PAGES[page](api, firm, who)
    except RefusedError as error:
        st.error("Refused")
        st.text(str(error))


if __name__ == "__main__":
    main()
