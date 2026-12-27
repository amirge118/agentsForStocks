import { cn } from "@/lib/utils"

function Skeleton({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  // A label needs a role to be read; an unlabelled block is decoration only
  const role = props["aria-label"] ? "status" : undefined
  return <div role={role} className={cn("animate-pulse rounded-control bg-paper-3", className)} {...props} />
}

export { Skeleton }
