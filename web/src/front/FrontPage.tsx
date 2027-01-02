import "./front.css";
import type { ClientPage } from "../api";
import { CrisisButton } from "../shell/Crisis";
import { Begins } from "./Begins";
import { Decides, type Own } from "./Decides";
import { Hero } from "./Hero";

const CODE = "https://github.com/21Kart28/depth-map";

type Props = {
  // a made-up client, her therapist, and two of her answers: one she shared and one she kept
  page: ClientPage;
  therapist: string;
  answers: Own[];
  onDemo: () => void;
};

// The first page for someone without an account. Everything on it is the product itself with a
// made-up client, so nothing here can show more than the app does
export function FrontPage({ page, therapist, answers, onDemo }: Props) {
  const released = page.answers.map((answer) => answer.id);
  return (
    <div className="front">
      <header>
        <p className="brand">
          Depth Map <span>for therapists</span>
        </p>
        <nav aria-label="Site">
          <a href={CODE}>Code</a>
          <a href="#signin">Sign in</a>
          <CrisisButton className="small" />
        </nav>
      </header>
      <main>
        <div className="hero">
          <div className="hero-text">
            <h1 id="title" tabIndex={-1}>
              Understand your clients in their own words.
            </h1>
            <p>
              Clients answer short questions between sessions. Before you meet, you get one page:
              what is new, what came up again, and what they wrote.
            </p>
            <p className="actions">
              <button type="button" className="main" onClick={() => onDemo()}>
                Open the demo
              </button>
            </p>
            <p className="note">Demo with made-up people. No clinician has reviewed it.</p>
          </div>
          <Hero page={page} />
        </div>

        <section className="front-part front-brief">
          <h2>One page before each session</h2>
          <p>
            What your client wants to talk about, what is new, and what came up again.
          </p>
          <Begins page={page} />
          <button type="button" className="text" onClick={() => onDemo()}>
            Read the whole page in the demo
          </button>
        </section>

        <section className="front-part">
          <h2>Your client decides what you see</h2>
          <p>
            They type or speak, and decide again for each answer. They can look at your page before
            you do, and stop sharing at any time.
          </p>
          <Decides name={page.name} therapist={therapist} answers={answers} released={released} />
        </section>

        <div className="front-part front-plain">
          <section>
            <h2>Who reads the answers</h2>
            <p>
              Answers are stored in a database in the US, and the person who runs this site can read
              them. Each answer also goes to Anthropic, whose AI model Claude checks it for signs of
              danger and sorts it into themes.
              Anthropic deletes it{" "}
              <a href="https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data">
                within 30 days
              </a>{" "}
              as a rule, and can keep it for up to 2 years if its safety system flags it. This site
              is not set up for real client records, and inviting real clients is switched off.
            </p>
          </section>
          <section>
            <h2>What it is not</h2>
            <p>
              Depth Map does not diagnose, treat or assess risk. It sorts and counts what a client
              wrote, and the sorting can be wrong. An answer that the danger check flags is not sent
              to you, and you are not told. The check misses some. Nobody watches the answers as
              they come in. No clinician has reviewed it.
            </p>
          </section>
        </div>
      </main>
      <footer>
        <a href={CODE}>Code on GitHub</a>
        <a href={`${CODE}/blob/main/docs/EVALS.md`}>How it was tested</a>
        <a href="/privacy.html">Privacy</a>
      </footer>
    </div>
  );
}
