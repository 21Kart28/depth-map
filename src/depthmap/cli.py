import argparse
import logging
import sys

from depthmap.analysis import AnalysisParseError, AnalysisValidationError
from depthmap.config import Settings
from depthmap.models import DEFAULT_CLIENT_ID, QuestionV2
from depthmap.pipeline import Pipeline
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
    args = parser.parse_args()

    logging.basicConfig(level=settings.log_level)
    provider = get_provider(settings)
    repo = get_repository(settings)
    pipeline = Pipeline(settings, provider, get_embedding_provider(settings), repo)
    try:
        history = repo.question_history(DEFAULT_CLIENT_ID)
    except OldSchemaError as error:
        sys.exit(str(error))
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
        except ProviderError as error:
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
