type Props = {
  // null where the name is not known yet: the therapist reads this while making the invitation
  therapist: string | null;
  // what the therapist wrote, which may not be there yet
  emergency: string;
};

export const invites = (therapist: string | null) =>
  `${therapist ?? "Your therapist"} invites you to answer short questions between sessions`;

// What a client reads under the link, in the same words for the therapist who makes it
export function InvitationText({ therapist, emergency }: Props) {
  const name = therapist ?? "your therapist";
  const atStart = therapist ?? "Your therapist";
  return (
    <>
      <p>Your answers can help you both choose what to talk about. You decide which ones {name} sees.</p>
      <p>
        You can say no, now or later, without giving a reason. {atStart} has confirmed that this does
        not change your care.
      </p>
      <p>An AI model sorts your answers. It does not write back to you. {atStart} is not told when you write.</p>
      {emergency && (
        <p>
          In an emergency between sessions, {name} says: "{emergency}"
        </p>
      )}
      <p>For adults, 18 and over.</p>
    </>
  );
}
