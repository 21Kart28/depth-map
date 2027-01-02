import type { ClientPage } from "../api";
import { answers as countOf, day } from "../kinds";
import { Answer } from "../therapist/Answer";
import { Agreed, Rows, Wanted } from "../therapist/Brief";
import { answersOf, markOf } from "../therapist/words";

// How the page before a session begins: the client's line, what was agreed, two of the new answers
// and the themes behind the map above. All of it is the page itself, without links
export function Begins({ page }: { page: ClientPage }) {
  const { brief } = page;
  const [newest, ...others] = answersOf(page, brief.new);
  // the second one has a mark, which the newest does not show
  const second = others.find((answer) => markOf(answer)) ?? others[0];
  const shown = [newest, second].filter(Boolean);
  return (
    <div className="brief begins">
      <div>
        <Wanted page={page} title="h3" />
        <Agreed page={page} title="h3" />
        <section>
          <h3>
            New since {day(brief.since!)}, {shown.length} of {countOf(brief.new.length)}
          </h3>
          <ol className="answers-list">
            {shown.map((answer) => (
              <li key={answer.id}>
                <Answer page={page} answer={answer} isShort />
              </li>
            ))}
          </ol>
        </section>
      </div>
      <div>
        <Rows page={page} />
      </div>
    </div>
  );
}
