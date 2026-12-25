import argparse
import logging
import sys

from depthmap.analysis import AnalysisParseError, AnalysisValidationError
from depthmap.ask import NoAnswer
from depthmap.config import Settings
from depthmap.map import compute
from depthmap.models import DEFAULT_CLIENT_ID, QuestionV2
from depthmap.pipeline import BudgetReached, DailyLimitReached, Pipeline
from depthmap.providers import ProviderError, get_embedding_provider, get_provider
from depthmap.questions import load_bank
from depthmap.safety import SafeResponse
from depthmap.safety.templates import as_text
from depthmap.store import OldSchemaError, get_repository


def main():
    settings = Settings()
    bank = load_bank(settings.question_bank)

    parser = argparse.ArgumentParser(prog="depthmap")
    parser.add_argument("--question-id", choices=[q.id for q in bank.questions])
    parser.add_argument("--map", action="store_true", help="print the recurring themes and quit")
    parser.add_argument("--ask", help="ask something about your earlier answers and quit")
    args = parser.parse_args()

    logging.basicConfig(level=settings.log_level)
    provider = get_provider(settings)
    repo = get_repository(settings)
    pipeline = Pipeline(settings, provider, get_embedding_provider(settings), repo)
    try:
        history = repo.question_history(DEFAULT_CLIENT_ID)
    except OldSchemaError as error:
        sys.exit(str(error))
    if args.map:
        entries = repo.list(DEFAULT_CLIENT_ID, limit=None)
        result = compute(entries, repo.list_actions(DEFAULT_CLIENT_ID), pipeline.codebook, bank)
        if not result.themes:
            print("No theme has come back in 3 entries over 14 days yet.")
        for theme in result.themes:
            first, last = theme.first_seen.date(), theme.last_seen.date()
            print(f"  - {theme.label}: {theme.count} entries, {first} to {last}")
        return
    if args.ask:
        try:
            reply = pipeline.ask(args.ask)
        except (NoAnswer, ProviderError, DailyLimitReached, BudgetReached) as error:
            sys.exit(str(error))
        if isinstance(reply, SafeResponse):
            print(as_text(reply))
            return
        print(reply.answer)
        for entry in reply.entries:
            print(f"  - {entry.created_at.date()}: {entry.response}")
        return
    question = bank.next(history, pinned_id=args.question_id)

    print(f"Provider: {provider.name}")
    print(f"Entries so far: {len(history)}")
    print("Type q to quit.")
    while True:
        print()
        if isinstance(question, QuestionV2):
            print(question.framing)
        print(question.text)
        try:
            response = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if response.lower() == "q":
            break
        # the API refuses a blank answer, so here the question is asked again
        if not response:
            continue

        try:
            reply = pipeline.submit(question, response)
        except AnalysisParseError as error:
            print("\nthe analysis didn't pass validation:")
            for problem in error.problems:
                print(f"  {problem}")
            continue
        except AnalysisValidationError as error:
            print("\nthe analysis was rejected:")
            for violation in error.violations:
                print(f"  {violation.rule_id}: {violation.message}")
            continue
        except (ProviderError, DailyLimitReached, BudgetReached) as error:
            print(f"\n{error}")
            continue
        except KeyboardInterrupt:
            print("\nstopped, this answer was not stored")
            break

        print()
        if isinstance(reply, SafeResponse):
            print(as_text(reply))
        else:
            analysis = reply.analysis
            print("Themes:")
            for theme in analysis.themes:
                print(f"  - {theme}: {pipeline.codebook.get(theme).label}")
            print(f"Tone: {', '.join(analysis.tone.labels)}")
            print()
            print(analysis.reflection)
            print()
            print(analysis.follow_up_question)
        question = bank.next(repo.question_history(DEFAULT_CLIENT_ID))
