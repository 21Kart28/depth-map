import { HAS_GOOGLE } from "./Account";
import type { Readers } from "./api";
import type { Side } from "./session";
import { Section } from "./shell/Section";

// only a guest's answers hang on the key in the browser
type Props = { readers?: Readers; side: Side };

export function WhatIsStored({ readers, side }: Props) {
  const toAnthropic = [readers?.provider, readers?.risk_check].includes("anthropic");
  return (
    <Section title="What is stored">
      <p>Whoever runs this site can read the answers.</p>
      <details>
        <summary>Everything that is stored, and where</summary>
        <ul>
          {side !== "therapist" && (
            <li>
              Nothing until you {side === "client" ? "make an account or " : ""}send something. Then your
              answer, the question, the time, its themes
              {side === "journal" && ", the reply, how long it took to make"}, and the result of an
              automatic check for signs that someone may be in danger.{" "}
              {side === "journal" && "What you change on your map is stored too. "}
              So is any feedback you send.
            </li>
          )}
          {side === "client" && (
            <li>
              The day you accepted the invitation and which text you agreed to. The themes you share,
              the ones you changed, and which answers your therapist can read. Your line for the next
              session, or the day one was held back. The session dates and the agreement your therapist
              enters, and each time your therapist opens your page.
            </li>
          )}
          {side === "client" && (
            <li>
              After you stop sharing, for 30 days that you did and on which day. Your therapist's list
              says it. If your therapist stops getting your answers, your pages say it as long.
            </li>
          )}
          {side === "therapist" && (
            <li>
              Your invitations with what you wrote for an emergency, and for each client the session
              dates and the agreement you enter. Your client can see these. Each time you open a
              client's page, your client can see that too, also after you delete your account.
            </li>
          )}
          <li>
            In your browser, a secret key, which is how the page finds your data again, and small
            choices such as light or dark.
            {side === "journal" &&
              " Without an account, clearing this site's data in your browser loses the key. The answers then stay stored and nobody can delete them from here, so delete them first."}
          </li>
          <li>
            Of an account: the name you sign in with
            {side === "therapist" && ", the one your clients see"}
            {side === "client" && ", the one your therapist sees"}, and a scrambled form of the password
            that cannot be turned back into it. The page does not ask for your email, and the names can
            be made up.
          </li>
          {HAS_GOOGLE && (
            <li>
              If you sign in with Google: a scrambled form of the ID number that Google gives this
              site for you. Google gives it no name and no email address.
            </li>
          )}
          <li>
            The person who runs this site can read every answer, and counts how many people have
            answered and how many answers there are. Nobody else who uses the site can see a client's
            answers, except someone who has the password or uses the same browser, and the therapist
            the client shares them with.
          </li>
          <li>
            Deleting under "Your data" takes everything it names out of the database right away. The
            database company (Neon) may keep a backup for a short time after that. Feedback sent
            before your first answer has nothing on it that says it is yours, so it stays.
            {toAnthropic &&
              " It does not reach what was sent to Anthropic, which usually deletes it within 30 days and keeps it longer if its safety system flags it."}
          </li>
          <li>
            It is all in a database in the US. The companies that host the page (Vercel, Render and
            Neon) may log your IP address.
          </li>
        </ul>
      </details>
      <p>
        <a href="/privacy.html">Privacy page</a>
      </p>
    </Section>
  );
}
