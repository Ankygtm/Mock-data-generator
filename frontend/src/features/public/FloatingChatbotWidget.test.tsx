import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { FloatingChatbotWidget } from "./FloatingChatbotWidget";

describe("FloatingChatbotWidget", () => {
  it("toggles the Mediciti chatbot dialog from the floating button", () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <FloatingChatbotWidget />
        </AuthProvider>
      </MemoryRouter>
    );

    const openBtn = screen.getByRole("button", { name: /open mediciti chatbot/i });
    expect(screen.queryByRole("dialog", { name: /nepal mediciti chatbot/i })).not.toBeInTheDocument();

    fireEvent.click(openBtn);
    expect(screen.getByRole("dialog", { name: /nepal mediciti chatbot/i })).toBeInTheDocument();

    const closeBtn = screen.getByRole("button", { name: /close mediciti chatbot/i });
    fireEvent.click(closeBtn);
    expect(screen.queryByRole("dialog", { name: /nepal mediciti chatbot/i })).not.toBeInTheDocument();
  });
});
