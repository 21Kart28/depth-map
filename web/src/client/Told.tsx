import { CrisisButton } from "../shell/Crisis";

type Props = {
  therapist: string;
  // what the client is about to share for the first time
  first: "themes" | "line" | "answer";
  disabled: boolean;
  onYes: () => void;
  onNo: () => void;
};

const YES = { themes: "Share these themes", line: "Write the line", answer: "Share this answer" };

// what sharing means, once before the first time
export function Told({ therapist, first, disabled, onYes, onNo }: Props) {
  return (
    <div className="told">
      <h3>What {therapist} will see</h3>
      <ul>
        {first === "line" ? (
          <li>
            This line and the day you sent it. You can take it back. {therapist} gets none of your answers with it.
          </li>
        ) : (
          <li>
            The date, the question and the whole of each answer you share, and the themes on it. For
            some answers also a short AI wording of what you wanted, what the other person did and what
            you did, and quotes for and against a change. You can look at the same page first.
          </li>
        )}
        <li>
          You can stop at any time. What {therapist} has already read, or copied into your record,
          stays. It may become part of your record, and a court or insurer may be able to ask for it.
        </li>
        <li>{therapist} may have a legal duty to act on some things, such as a child being hurt.</li>
      </ul>
      <p>
        <strong>If you write that you are in danger, {therapist} may never see it, and nobody is alerted.</strong>{" "}
        Tell them yourself, or use the <CrisisButton className="text">crisis lines</CrisisButton>.
      </p>
      <div className="actions">
        <button type="button" className="outlined" disabled={disabled} onClick={onYes}>
          {YES[first]}
        </button>
        <button type="button" className="outlined" onClick={onNo}>
          Not now
        </button>
      </div>
    </div>
  );
}
