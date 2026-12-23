import { useEffect, useState } from "react";

export function Waiting() {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(timer);
  }, []);

  return (
    <p role="status">
      {slow
        ? "Still waiting. The server goes to sleep after 15 quiet minutes and can take a minute to start again."
        : "One moment..."}
    </p>
  );
}
