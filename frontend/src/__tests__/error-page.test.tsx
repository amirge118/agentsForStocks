import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import ErrorPage from "@/app/error"

it("says in Hebrew that the page crashed, keeps the error's text to itself and offers a way out", async () => {
  const retry = jest.fn()
  render(<ErrorPage error={new Error("Cannot read properties of undefined")} retry={retry} />)

  const alert = screen.getByRole("alert")
  expect(alert).toHaveTextContent("משהו השתבש בהצגת הדף.")
  expect(alert).not.toHaveTextContent("Cannot read")
  expect(screen.getByRole("link", { name: "לדף הבית" })).toHaveAttribute("href", "/")

  await userEvent.click(screen.getByRole("button", { name: "ניסיון חוזר" }))
  expect(retry).toHaveBeenCalledTimes(1)
})
