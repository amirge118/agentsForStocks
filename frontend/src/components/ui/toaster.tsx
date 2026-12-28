"use client"

import {
  Toast,
  ToastClose,
  ToastDescription,
  ToastProvider,
  ToastTitle,
  ToastViewport,
} from "@/components/ui/toast"
import { useToast } from "@/lib/hooks/use-toast"
import { he } from "@/lib/i18n/he"

export function Toaster() {
  const { toasts } = useToast()
  return (
    // The page is right to left: a toast is swiped away to the left
    <ToastProvider label={he.app.notification} swipeDirection="left">
      {toasts.map(({ id, title, description, ...props }) => (
        <Toast key={id} {...props}>
          <div className="grid gap-1">
            {title && <ToastTitle>{title}</ToastTitle>}
            {description && <ToastDescription>{description}</ToastDescription>}
          </div>
          <ToastClose />
        </Toast>
      ))}
      <ToastViewport label={he.app.notifications} />
    </ToastProvider>
  )
}
