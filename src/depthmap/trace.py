"""One record per model call: which step, how long, how many tokens, how it ended. No text."""

import logging
import math
import time
from collections import Counter, defaultdict

from pydantic import BaseModel

from depthmap.models import DEFAULT_CLIENT_ID, ModelCall, StepStats
from depthmap.providers.base import LLMProvider, ProviderError, ProviderRefusal, Reply

logger = logging.getLogger(__name__)

# dollars per million tokens read and written, from the provider's price page in December 2026
PRICES = {"claude-haiku-5-5": (0.10, 0.50)}


class TracedProvider:
    """Passes calls on to a provider and keeps a record of each one."""

    def __init__(self, provider: LLMProvider, answer_id: str, client_id: str = DEFAULT_CLIENT_ID):
        self.name = provider.name
        self.model = provider.model
        self.calls: list[ModelCall] = []
        self._provider = provider
        self._answer_id = answer_id
        self._client_id = client_id

    def complete_json(self, system: str, user: str, schema: type[BaseModel]) -> Reply:
        started = time.perf_counter()
        try:
            reply = self._provider.complete_json(system, user, schema)
        except ProviderError as error:
            outcome = "refused" if isinstance(error, ProviderRefusal) else "failed"
            self._keep(schema, started, error, outcome)
            raise
        self._keep(schema, started, reply, "replied")
        return reply

    def _keep(self, schema, started: float, result: Reply | ProviderError, outcome: str) -> None:
        call = ModelCall(
            answer_id=self._answer_id,
            client_id=self._client_id,
            step=schema.__name__,
            model=self.model,
            seconds=time.perf_counter() - started,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            outcome=outcome,
        )
        self.calls.append(call)
        logger.info(
            "%s call to %s %s in %.2f s, %d tokens in, %d out",
            call.step,
            call.model,
            call.outcome,
            call.seconds,
            call.input_tokens,
            call.output_tokens,
        )


def percentile(values: list[float], percent: int) -> float:
    """The smallest value that at least this share of the values do not exceed."""
    return sorted(values)[math.ceil(len(values) * percent / 100) - 1]


def summarize(calls: list[ModelCall]) -> list[StepStats]:
    groups = defaultdict(list)
    for call in calls:
        groups[call.step, call.model].append(call)
    stats = []
    for (step, model), group in sorted(groups.items()):
        seconds = [call.seconds for call in group]
        tokens_in = sum(call.input_tokens for call in group)
        tokens_out = sum(call.output_tokens for call in group)
        price = PRICES.get(model)
        per_answer = Counter(call.answer_id for call in group)
        stats.append(
            StepStats(
                step=step,
                model=model,
                calls=len(group),
                failed=sum(call.outcome != "replied" for call in group),
                asked_again=sum(count > 1 for count in per_answer.values()),
                median_seconds=percentile(seconds, 50),
                p95_seconds=percentile(seconds, 95),
                input_tokens=tokens_in,
                output_tokens=tokens_out,
                dollars=(tokens_in * price[0] + tokens_out * price[1]) / 1e6 if price else None,
            )
        )
    return stats
