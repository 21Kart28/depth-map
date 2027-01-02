import { render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeServer } from "../fakeServer";

vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "");
const { GoogleButton, GoogleSettings, useGoogleReturn } = await import(".");

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
  history.replaceState(null, "", "/");
});

function Page() {
  const { state } = useGoogleReturn();
  return (
    <>
      <i>{state}</i>
      <GoogleButton />
      <GoogleSettings onLost={() => {}} />
    </>
  );
}

test("without a client id nothing shows and nothing is asked", () => {
  const server = fakeServer();
  server.remember({ token: "karts", username: "kart" });
  history.replaceState(null, "", "/?code=c&state=s");
  const { container } = render(<Page />);
  expect(container.textContent).toBe("none");
  expect(screen.queryByRole("button")).toBeNull();
  expect(server.log()).toEqual([]);
});
