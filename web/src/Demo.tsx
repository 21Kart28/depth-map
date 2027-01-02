import { useEffect, useState } from "react";
import { type DemoPeople, newDemo } from "./api";
import { Sharing } from "./Sharing";
import { ThemeButton } from "./ThemeButton";
import { Therapist } from "./Therapist";

// kept for this tab only, and apart from the visitor's own session, which the demo never reads
const KEY = "depthmap-demo";

// What a reload finds. Anything but a therapist and patients with a token each counts as nothing:
// a page for a person without a token would ask with the visitor's own session
function kept(): DemoPeople | null {
  try {
    const people = JSON.parse(sessionStorage.getItem(KEY)!);
    const tokens = [people.therapist, ...people.patients].map((person) => person.token);
    return tokens.every((token) => token && typeof token === "string") ? people : null;
  } catch {
    return null;
  }
}

// a made-up therapist and made-up patients, and the visitor looks at the page of one at a time
export function Demo() {
  const [people, setPeople] = useState(kept);
  // whose page is shown. Until the visitor picks, the therapist's
  const [picked, setPicked] = useState<string>();
  const [error, setError] = useState("");
  const therapist = people?.therapist;
  const token = picked ?? therapist?.token;
  const patient = people?.patients.find((person) => person.token === token);

  // also when the server no longer takes the tokens: they last a day
  async function start() {
    sessionStorage.removeItem(KEY);
    setPeople(null);
    setPicked(undefined);
    setError("");
    try {
      const made = await newDemo();
      sessionStorage.setItem(KEY, JSON.stringify(made));
      setPeople(made);
    } catch (failure) {
      setError((failure as Error).message);
    }
  }

  useEffect(() => {
    if (!people) start();
  }, []);

  return (
    <main className="demo">
      <div className="made-up">
        <p>These people are made up</p>
        <div className="chips" role="group" aria-label="Whose page to see">
          {therapist && (
            <button
              type="button"
              className="chip"
              aria-pressed={token === therapist.token}
              onClick={() => setPicked(therapist.token)}
            >
              {therapist.name}, therapist
            </button>
          )}
          {people?.patients.map((person) => (
            <button
              key={person.token}
              type="button"
              className="chip"
              aria-pressed={token === person.token}
              onClick={() => setPicked(person.token)}
            >
              {person.name}, patient
            </button>
          ))}
        </div>
      </div>
      <header>
        <h1>Depth Map</h1>
        <ThemeButton />
      </header>
      <section className="band">
        <p className="lead">
          {patient && `This is the page of ${patient.name}, a made-up patient. `}
          {therapist && !patient && `This is the page of ${therapist.name}, a made-up therapist. `}
          The therapist, the patients and every answer here are made up. A patient picks the themes
          the therapist can see, and can take them back. To try an invite, make one on a patient's
          page and type the code in on the therapist's page. What you change here is deleted after
          a day. <a href="#">Back to the journal</a>
        </p>
        {/* always on the page, or a screen reader would not read out what appears in it */}
        <p role="status">{!people && !error && "Making the made-up people..."}</p>
        {error && (
          <>
            <p role="alert">{error}</p>
            <button type="button" className="outlined" onClick={start}>
              Try again
            </button>
          </>
        )}
      </section>
      {/* the key makes it a new page for each person, with nothing of the one before */}
      {therapist && !patient && <Therapist key={token} token={token} onLost={start} />}
      {patient && (
        <section className="band">
          <Sharing key={token} token={token} on onLost={start} />
        </section>
      )}
    </main>
  );
}
