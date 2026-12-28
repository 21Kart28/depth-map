import type { Readers } from "./api";

export function About({ readers }: { readers?: Readers }) {
  return (
    <section aria-label="What is stored" className="about">
      <h2>What is stored</h2>
      <p>Whoever runs this site can read the answers.</p>
      <details>
        <summary>Everything that is stored, and where</summary>
        <ul>
          <li>
            Nothing until you send something. Then your answer, the question, the time, the reply,
            how long it took to make, and the result of an automatic check for signs that someone
            may be in danger. What you change on your Map and any feedback you send are stored too.
            It is all in a database in the US.
          </li>
          <li>
            A secret key in your browser, which is how the page finds your answers again. Without an
            account, clearing this site's data in your browser loses the key. The answers then stay
            stored and nobody can delete them from here, so delete them first.
          </li>
          <li>
            If you make an account: its name, and a scrambled form of the password that cannot be
            turned back into it. The page does not ask for your email, and the name can be made up.
          </li>
          <li>
            The person who runs this site can read every answer, and counts how many people have
            answered and how many answers there are. Nobody else who uses the site can see yours,
            unless they have your password or use this browser.
          </li>
          <li>
            Deleting under "Your data" takes everything it names out of the database right away. The
            database company (Neon) may keep a backup for a short time after that. Feedback sent
            before your first answer has nothing on it that says it is yours, so it stays.
            {[readers?.provider, readers?.risk_check].includes("anthropic") &&
              " It does not reach what was sent to Anthropic, which has its own rules for how long it keeps text."}
          </li>
          <li>
            The companies that host the page (Vercel, Render and Neon) may log your IP address.
          </li>
        </ul>
      </details>
    </section>
  );
}
