import { useEffect, useState } from "react";
import type { ClientPage } from "../api";
import { ClientPageView, type Tab } from "../therapist/ClientPageView";
import type { Client } from "./useClient";

// the therapist's page of this client, before or after the therapist has opened it
export function Preview({ client, base }: { client: Client; base: string }) {
  const { share, getPreview } = client;
  const [page, setPage] = useState<ClientPage | null>(null);
  const [tab, setTab] = useState<Tab>("brief");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!share) return;
    getPreview(share.id).then(setPage, (failure: Error) => setError(failure.message));
  }, [share?.id]);

  const back = (
    <p>
      <a href={`#${base}sharing`}>Back to sharing</a>
    </p>
  );
  if (!share) return back;
  return (
    <div className="own-preview">
      {back}
      <p className="note">
        This is the page {share.therapist} gets, word for word. Next to the plain name of a theme
        stands the one used in practice. You may want to look at the map with {share.therapist} first.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {!page && !error && <p role="status">One moment...</p>}
      {page && <ClientPageView page={page} tab={tab} onTab={setTab} readOnly />}
    </div>
  );
}
