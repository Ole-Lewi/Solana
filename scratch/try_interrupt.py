import operator
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

class State(TypedDict):
    log: Annotated[list[str], operator.add]

def before(state):
    print(" [before] runs")
    return {"log": ["before"]}

def ask(state):
    print(" [ask] starts <- watch: this prints AGAIN after the resume")
    answer = interrupt("Delete the file?") #the graph pauses here
    print(" [ask] resumed with:", answer)
    return {"log": [f"ask: {answer}"]}

def after(state):
    print(" [after] runs")
    return {"log": ["after"]}

graph = StateGraph(State)
graph.add_node("before", before)
graph.add_node("ask", ask)
graph.add_node("after", after)
graph.add_edge(START, "before")
graph.add_edge("before", "ask")
graph.add_edge("ask", "after")
graph.add_edge("after", END)
app = graph.compile(checkpointer=InMemorySaver()) # without a checkpointer it cannot pause
config = {"configurable": {"thread_id": "demo"}}

print("first run:")
result = app.invoke({"log": []}, config)
print("paused with:", result["__interrupt__"][0].value)

print("resume:")
result = app.invoke(Command(resume="yes"), config)
print("final log:", result["log"])