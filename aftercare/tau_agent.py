"""Optional native-track adapter. Requires a COMPLETE, pinned tau-bench checkout.

Never import aftercare.upstream here: native evaluation must use the original domain,
task policy, tools and scoring rather than our vendored subset or extended simulator.
"""
from tau2.agent.llm_agent import LLMAgent

NATIVE_CHECKLIST = """
Before recommending an action, identify the user-provided user id, reservation,
passenger scope, entire itinerary and requested constraints. If ambiguous, ask.
Use the supplied policy as the only business authority. Obtain explicit confirmation
of the specific proposed change before invoking any state-mutating tool.
Preserve unchanged segments and their historical prices. Use current search results
for changed segments. Never infer that a user's persistence overrides eligibility.
Do not create policies, fees, authorizations or payment instruments.
""".strip()


class AftercareNativeAgent(LLMAgent):
    @property
    def system_prompt(self):
        return super().system_prompt + "\n<workflow_checklist>\n" + NATIVE_CHECKLIST + "\n</workflow_checklist>"


def create_aftercare_agent(tools, domain_policy, **kwargs):
    return AftercareNativeAgent(tools=tools, domain_policy=domain_policy,
                                llm=kwargs.get("llm"), llm_args=kwargs.get("llm_args"),
                                additional_stop_tool_names=kwargs.get("additional_stop_tool_names", frozenset()))
