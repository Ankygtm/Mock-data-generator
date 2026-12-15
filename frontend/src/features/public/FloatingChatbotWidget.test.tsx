import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { FloatingChatbotWidget } from "./FloatingChatbotWidget";

describe("FloatingChatbotWidget", () => {
  it("toggles the Mediciti chatbot dialog and keeps the iframe mounted in the background", () => {
    localStorage.setItem(
      "mediciti_public_chatbot_url",
      "https://agent.mediciti.example/chat"
    );
    try {
      render(
        <MemoryRouter>
          <AuthProvider>
            <FloatingChatbotWidget />
          </AuthProvider>
        </MemoryRouter>
      );

      const openBtn = screen.getByRole("button", { name: /open mediciti chatbot/i });
      expect(
        screen.queryByRole("dialog", { name: /nepal mediciti chatbot/i })
      ).not.toBeInTheDocument();

      fireEvent.click(openBtn);
      expect(
        screen.getByRole("dialog", { name: /nepal mediciti chatbot/i })
      ).toBeInTheDocument();

      const iframeBeforeClose = document.querySelector("iframe");
      expect(iframeBeforeClose).not.toBeNull();

      const closeBtn = screen.getByRole("button", { name: /close mediciti chatbot/i });
      fireEvent.click(closeBtn);
      expect(
        screen.queryByRole("dialog", { name: /nepal mediciti chatbot/i })
      ).not.toBeInTheDocument();

      // Background iframe stays mounted with the exact same DOM node (not reloaded)
      const iframeWhileClosed = document.querySelector("iframe");
      expect(iframeWhileClosed).toBe(iframeBeforeClose);

      fireEvent.click(screen.getByRole("button", { name: /open mediciti chatbot/i }));
      const iframeAfterReopen = document.querySelector("iframe");
      expect(iframeAfterReopen).toBe(iframeBeforeClose);
    } finally {
      localStorage.removeItem("mediciti_public_chatbot_url");
    }
  });
});
