import { describe, it, expect, vi, beforeEach } from "vitest"
import { render, screen } from "@testing-library/react"
import { Nav } from "@/components/nav"

const { pathnameMock } = vi.hoisted(() => ({ pathnameMock: vi.fn(() => "/") }))

vi.mock("next/navigation", () => ({
  usePathname: pathnameMock,
}))

describe("Nav", () => {
  beforeEach(() => {
    localStorage.clear()
    pathnameMock.mockReturnValue("/")
  })

  it("renders the brand and a dashboard link on the landing page", () => {
    render(<Nav />)
    expect(screen.getByRole("link", { name: "PinFlow" }).getAttribute("href")).toBe("/")
    expect(screen.getByRole("link", { name: "Dashboard" }).getAttribute("href")).toBe("/dashboard")
    expect(screen.queryByRole("link", { name: "Upload" })).toBeNull()
  })

  it("renders the section links inside the dashboard", () => {
    pathnameMock.mockReturnValue("/dashboard")
    render(<Nav />)
    expect(screen.getByRole("link", { name: "Upload" }).getAttribute("href")).toBe("/upload")
    expect(screen.getByRole("link", { name: "Queue" }).getAttribute("href")).toBe("/queue")
    expect(screen.getByRole("link", { name: "Calendar" }).getAttribute("href")).toBe("/calendar")
  })

  it("shows the stored user initial in the avatar", () => {
    localStorage.setItem("user_name", "  sam")
    render(<Nav />)
    expect(screen.getByRole("link", { name: "S" }).getAttribute("href")).toBe("/profile")
  })
})
