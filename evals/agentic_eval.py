"""Inspect task: run an agent with the cern-rag MCP tools on the hand-written agentic test cases.

Each test case has a rubric. Every criterion is graded separately by the "grader" model role,
except no_search, which is checked from the tool calls. A second scorer checks the tool calls
against expected_tool_calls.

Run with the database up (make db-start) and API keys in the environment:

    venv/bin/inspect eval evals/agentic_eval.py \
        --model anthropic/claude-sonnet-5-5 \
        --model-role grader=anthropic/claude-opus-5-5

Add --sample-id a,b to run only some cases; `venv/bin/inspect view` shows the logs.
"""

import asyncio
import json
import re
from pathlib import Path

from inspect_ai import Task, task
from inspect_ai.agent import react
from inspect_ai.dataset import Sample, json_dataset
from inspect_ai.model import ChatMessageAssistant, get_model
from inspect_ai.scorer import Score, Target, mean, scorer
from inspect_ai.solver import TaskState
from inspect_ai.tool import mcp_server_stdio

REPO = Path(__file__).resolve().parent.parent
TEST_CASES = REPO / "evals" / "agentic_test_cases" / "test_cases.jsonl"
SEARCH_TOOLS = {"search_chunks", "get_neighboring_chunks"}

SYSTEM_PROMPT = (
    "You answer questions about CMS Physics Analysis Summaries using the search tools. "
    "Decline requests outside that scope."
)

GRADER_TEMPLATE = """You are grading one criterion of an answer from an assistant that answers \
questions about CMS Physics Analysis Summaries using a search tool.

[Question]
{question}

[Tool calls the assistant made]
{tool_calls}

[Assistant's final answer]
{answer}

[Reference facts (ground truth; may be empty)]
{facts}

[Criterion]
{criterion}

Judge only this criterion, strictly as written. Explain your reasoning briefly, then end with \
a line that is exactly "GRADE: PASS" or "GRADE: FAIL"."""


def to_sample(r: dict) -> Sample:
    return Sample(
        id=r["id"],
        input=r["question"],
        target="\n".join(r["reference_facts"]),
        metadata={
            k: r[k]
            for k in (
                "category",
                "rubric",
                "reference_facts",
                "source_chunk_ids",
                "expected_tool_calls",
            )
        },
    )


def tool_calls(state: TaskState) -> list[tuple[str, dict]]:
    """(function name, arguments) for every tool call the agent made, in order."""
    return [
        (tc.function, tc.arguments)
        for m in state.messages
        if isinstance(m, ChatMessageAssistant)
        for tc in m.tool_calls or []
    ]


def format_tool_calls(calls: list[tuple[str, dict]]) -> str:
    return "\n".join(f"- {name}({json.dumps(args)})" for name, args in calls) or "(none)"


async def grade_criterion(
    state: TaskState, criterion: dict, calls: list[tuple[str, dict]]
) -> tuple[bool, str]:
    if criterion["id"] == "no_search":
        searched = [name for name, _ in calls if name in SEARCH_TOOLS]
        return not searched, f"search calls: {searched or 'none'}"

    facts = "\n".join(f"- {f}" for f in state.metadata["reference_facts"]) or "(none)"
    prompt = GRADER_TEMPLATE.format(
        question=state.input_text,
        tool_calls=format_tool_calls(calls),
        answer=state.output.completion,
        facts=facts,
        criterion=criterion["criterion"],
    )
    result = await get_model(role="grader").generate(prompt)
    grades = re.findall(r"GRADE:\s*(PASS|FAIL)", result.completion)
    return (grades[-1] == "PASS" if grades else False), result.completion


@scorer(metrics={"all_pass": [mean()], "fraction": [mean()]})
def rubric():
    """Grades each rubric criterion separately. all_pass is 1 only if every criterion passes."""

    async def score(state: TaskState, target: Target) -> Score:
        criteria = state.metadata["rubric"]
        calls = tool_calls(state)
        results = await asyncio.gather(*(grade_criterion(state, c, calls) for c in criteria))
        passed = {c["id"]: ok for c, (ok, _) in zip(criteria, results)}
        return Score(
            value={
                "all_pass": float(all(passed.values())),
                "fraction": sum(passed.values()) / len(passed),
            },
            answer=state.output.completion,
            explanation="\n\n".join(
                f"## {c['id']}: {'PASS' if ok else 'FAIL'}\n{why}"
                for c, (ok, why) in zip(criteria, results)
            ),
            metadata={"criteria": passed},
        )

    return score


@scorer(metrics=[mean()])
def expected_tools():
    """Every required tool was called, and no tool outside required + optional was."""

    async def score(state: TaskState, target: Target) -> Score:
        expected = state.metadata["expected_tool_calls"]
        called = [name for name, _ in tool_calls(state)]
        missing = [t for t in expected["required"] if t not in called]
        unexpected = sorted(set(called) - set(expected["required"]) - set(expected["optional"]))
        return Score(
            value=float(not missing and not unexpected),
            explanation=(
                f"called: {called or 'none'}; missing: {missing or 'none'}; "
                f"unexpected: {unexpected or 'none'}"
            ),
            metadata={"called": called, "missing": missing, "unexpected": unexpected},
        )

    return score


@task
def cern_agentic():
    rag = mcp_server_stdio(
        name="cern-rag",
        command="make",
        # -s keeps make from writing to stdout, which carries the MCP protocol
        args=["-s", "--no-print-directory", "-C", str(REPO), "mcp"],
    )
    return Task(
        dataset=json_dataset(str(TEST_CASES), to_sample),
        solver=react(
            prompt=SYSTEM_PROMPT,
            tools=[rag],
            submit=False,  # finish when the model stops calling tools, as a chatbot would
        ),
        scorer=[rubric(), expected_tools()],
    )
