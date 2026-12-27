"""How the steps of a review are connected."""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from submittal_review.graph.state import Review
from submittal_review.graph.steps import Steps
from submittal_review.llm import Models


def build_graph(models: Models, checkpointer: BaseCheckpointSaver):
    """One graph per review, because `models` carries that review's spending."""
    steps = Steps(models)
    graph = StateGraph(Review)
    for name in "intake requirements claims drawings scope check collect critique settle decide human".split():
        graph.add_node(name, getattr(steps, name))
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "requirements")
    graph.add_edge("intake", "claims")
    graph.add_edge("claims", "drawings")
    graph.add_edge(["requirements", "drawings"], "scope")
    graph.add_conditional_edges("scope", steps.send_checks, ["check"])
    graph.add_edge("check", "collect")
    graph.add_conditional_edges("collect", steps.send_critiques, ["critique", "settle"])
    graph.add_edge("critique", "settle")
    graph.add_conditional_edges("settle", steps.after_settling, ["check", "decide"])
    graph.add_edge("decide", "human")
    graph.add_edge("human", END)
    return graph.compile(checkpointer=checkpointer)
