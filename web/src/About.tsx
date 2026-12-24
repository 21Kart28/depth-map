export function About() {
  return (
    <section aria-label="What is stored" className="about">
      <h2>What is stored</h2>
      <ul>
        <li>
          Your answer, the question, the time, the reply, and the result of an automatic check
          for signs that someone may be in danger. They go into a database in the US, and
          so does any feedback you send.
        </li>
        <li>
          A random ID in your browser, which is how the page finds your entries again. There is
          no login, so anyone who has that ID can read them.
        </li>
        <li>
          The page does not ask for your name or email. The companies that host it (Vercel,
          Render and Neon) may log your IP address.
        </li>
        <li>
          The person who runs this site can read every answer, and counts how many browsers have
          answered and how many answers there are.
        </li>
        <li>
          There is no delete button yet. Clearing this site's data in your browser removes the
          ID, but the answers stay in the database.
        </li>
      </ul>
    </section>
  );
}
